"""Privacy-preserving phone number validation, E.164 normalization, and HMAC-SHA256 hashing."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat

from app.core.config import Settings


class InvalidPhoneNumberError(ValueError):
    """Raised when a supplied phone number cannot be parsed or validated."""


class PhoneSecurityConfigError(RuntimeError):
    """Raised when HMAC key configuration required for phone hashing is missing."""


@dataclass(frozen=True, slots=True)
class PhoneFingerprint:
    """Keyed HMAC-SHA256 representation of a validated phone number."""

    fingerprint: str
    key_version: str


class PhoneNumberProcessor:
    """Validates, normalizes (E.164), and generates HMAC-SHA256 identifiers for phone numbers."""

    def __init__(self, settings: Settings) -> None:
        self._active_version = settings.phone_hmac_key_version
        self._default_region = settings.default_phone_region

        self._secrets_by_version: dict[str, bytes] = {}
        if settings.phone_hmac_secret is not None:
            self._secrets_by_version[self._active_version] = (
                settings.phone_hmac_secret.get_secret_value().encode("utf-8")
            )
        for version, secret in settings.phone_hmac_previous_secrets.items():
            self._secrets_by_version[version] = secret.get_secret_value().encode("utf-8")

    @property
    def active_key_version(self) -> str:
        """Return the active HMAC key version identifier."""
        return self._active_version

    @property
    def configured_key_versions(self) -> tuple[str, ...]:
        """Return configured key versions ordered with active key first."""
        ordered: list[str] = []
        if self._active_version in self._secrets_by_version:
            ordered.append(self._active_version)
        for version in self._secrets_by_version:
            if version != self._active_version:
                ordered.append(version)
        return tuple(ordered)

    def normalize_to_e164(
        self,
        raw_phone_number: str,
        *,
        region: str | None = None,
    ) -> str:
        """Validate and normalize an international or regional phone number to E.164 format.

        Note: Never log the input or output of this function.
        """
        candidate = raw_phone_number.strip()
        if not candidate or len(candidate) > 32:
            raise InvalidPhoneNumberError("Phone number format is invalid.")

        effective_region: str | None
        if candidate.startswith("+"):
            effective_region = None
        else:
            resolved_region = region if region is not None else self._default_region
            if resolved_region is not None:
                cleaned_region = resolved_region.strip().upper()
                if len(cleaned_region) != 2 or not cleaned_region.isalpha():
                    raise InvalidPhoneNumberError("Phone region code is invalid.")
                effective_region = cleaned_region
            else:
                raise InvalidPhoneNumberError(
                    "Phone number must be in international E.164 format (starting with '+') "
                    "when no region is specified."
                )

        try:
            parsed = phonenumbers.parse(candidate, effective_region)
        except NumberParseException as exc:
            raise InvalidPhoneNumberError("Phone number could not be parsed.") from exc

        if (
            parsed.extension is not None
            or not phonenumbers.is_possible_number(parsed)
            or not phonenumbers.is_valid_number(parsed)
        ):
            raise InvalidPhoneNumberError("Phone number is not a valid telephone number.")

        return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)

    def compute_hmac(
        self,
        normalized_e164: str,
        *,
        key_version: str | None = None,
    ) -> PhoneFingerprint:
        """Compute keyed HMAC-SHA256 digest for an already-normalized E.164 phone number."""
        target_version = key_version or self._active_version
        secret_bytes = self._secrets_by_version.get(target_version)
        if secret_bytes is None:
            raise PhoneSecurityConfigError(
                "PHONE_HMAC_SECRET is not configured for the requested key version."
            )

        digest = hmac.new(
            secret_bytes,
            normalized_e164.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return PhoneFingerprint(fingerprint=digest, key_version=target_version)

    def fingerprint_number(
        self,
        raw_phone_number: str,
        *,
        region: str | None = None,
        key_version: str | None = None,
    ) -> PhoneFingerprint:
        """Validate, normalize to E.164, and compute the HMAC-SHA256 fingerprint."""
        normalized = self.normalize_to_e164(raw_phone_number, region=region)
        return self.compute_hmac(normalized, key_version=key_version)

    def all_fingerprints_for_lookup(
        self,
        raw_phone_number: str,
        *,
        region: str | None = None,
    ) -> list[PhoneFingerprint]:
        """Compute fingerprints across active and previous key versions for rotation-safe lookup."""
        if self._active_version not in self._secrets_by_version:
            raise PhoneSecurityConfigError("PHONE_HMAC_SECRET is not configured.")
        normalized = self.normalize_to_e164(raw_phone_number, region=region)
        return [
            self.compute_hmac(normalized, key_version=version)
            for version in self.configured_key_versions
        ]

    def verify_fingerprint(
        self,
        raw_phone_number: str,
        expected_fingerprint: str,
        *,
        region: str | None = None,
        key_version: str | None = None,
    ) -> bool:
        """Constant-time verification of a phone number against an expected HMAC digest."""
        computed = self.fingerprint_number(
            raw_phone_number,
            region=region,
            key_version=key_version,
        )
        return hmac.compare_digest(computed.fingerprint, expected_fingerprint.lower())
