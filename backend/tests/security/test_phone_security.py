"""Security and validation tests for phone number normalization and HMAC-SHA256 hashing."""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.phone_service import (
    InvalidPhoneNumberError,
    PhoneNumberProcessor,
    PhoneSecurityConfigError,
)


def _test_settings(
    *,
    secret: str = "test-hmac-secret-key-with-sufficient-entropy-32chars",
    key_version: str = "v1",
    previous_secrets: dict[str, str] | None = None,
    default_region: str | None = None,
) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        phone_hmac_secret=secret,
        phone_hmac_key_version=key_version,
        phone_hmac_previous_secrets=previous_secrets or {},
        default_phone_region=default_region,
    )


def test_e164_normalization_international_numbers() -> None:
    """International E.164 numbers across regions normalize consistently without assuming India."""
    processor = PhoneNumberProcessor(_test_settings())

    assert processor.normalize_to_e164("+1 (415) 555-0100") == "+14155550100"
    assert processor.normalize_to_e164("+44 20 7946 0958") == "+442079460958"
    assert processor.normalize_to_e164("+61 2 9192 0995") == "+61291920995"
    assert processor.normalize_to_e164("+91 98000 00000") == "+919800000000"


def test_national_number_requires_explicit_or_configured_region() -> None:
    """National-format numbers fail unless a region is explicitly provided or configured."""
    processor_no_region = PhoneNumberProcessor(_test_settings(default_region=None))
    with pytest.raises(InvalidPhoneNumberError):
        processor_no_region.normalize_to_e164("(415) 555-0100")

    # Explicitly passed region works without hardcoding India
    assert (
        processor_no_region.normalize_to_e164("(415) 555-0100", region="US")
        == "+14155550100"
    )

    processor_us = PhoneNumberProcessor(_test_settings(default_region="US"))
    assert processor_us.normalize_to_e164("415-555-0100") == "+14155550100"


@pytest.mark.parametrize(
    "bad_number",
    ["", "   ", "abc", "+123", "+199999999999999999999999999999999", "00000", "+14155550100;ext=123"],
)
def test_invalid_phone_numbers_rejected(bad_number: str) -> None:
    """Malformed or impossible phone numbers raise InvalidPhoneNumberError."""
    processor = PhoneNumberProcessor(_test_settings(default_region="US"))
    with pytest.raises(InvalidPhoneNumberError):
        processor.normalize_to_e164(bad_number)


def test_hmac_consistency_and_not_plain_sha256() -> None:
    """Formatted equivalents produce identical HMAC-SHA256 digests distinct from plain SHA-256."""
    processor = PhoneNumberProcessor(_test_settings())

    fp1 = processor.fingerprint_number("+1 (415) 555-0100")
    fp2 = processor.fingerprint_number("+14155550100")

    assert fp1 == fp2
    assert fp1.key_version == "v1"
    assert len(fp1.fingerprint) == 64

    plain_sha256 = hashlib.sha256(b"+14155550100").hexdigest()
    assert fp1.fingerprint != plain_sha256
    assert processor.verify_fingerprint("+1 415 555 0100", fp1.fingerprint) is True
    assert processor.verify_fingerprint("+1 415 555 0101", fp1.fingerprint) is False


def test_different_numbers_and_different_keys_produce_distinct_fingerprints() -> None:
    """Different phone numbers and different secrets must produce distinct digests."""
    proc_a = PhoneNumberProcessor(
        _test_settings(secret="key-alpha-0123456789abcdef0123456789abcdef")
    )
    proc_b = PhoneNumberProcessor(
        _test_settings(secret="key-beta--0123456789abcdef0123456789abcdef")
    )

    fp_num1 = proc_a.fingerprint_number("+14155550100")
    fp_num2 = proc_a.fingerprint_number("+14155550101")
    fp_other_key = proc_b.fingerprint_number("+14155550100")

    assert fp_num1.fingerprint != fp_num2.fingerprint
    assert fp_num1.fingerprint != fp_other_key.fingerprint


def test_key_rotation_lookup_includes_active_and_previous_versions() -> None:
    """Lookup generates fingerprints across active and previous key versions."""
    processor = PhoneNumberProcessor(
        _test_settings(
            secret="new-active-secret-key-0123456789abcdef0123",
            key_version="v2",
            previous_secrets={"v1": "old-previous-secret-key-0123456789abcdef"},
        )
    )

    candidates = processor.all_fingerprints_for_lookup("+44 20 7946 0958")
    assert [c.key_version for c in candidates] == ["v2", "v1"]
    assert candidates[0].fingerprint != candidates[1].fingerprint


def test_missing_or_weak_production_hmac_secrets_fail_safely() -> None:
    """Production rejects missing or weak HMAC secrets, and unconfigured processor raises."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            debug=False,
            database_url="sqlite:///:memory:",
            phone_hmac_secret=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            debug=False,
            database_url="sqlite:///:memory:",
            phone_hmac_secret="short-secret",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="development",
            phone_hmac_secret="CHANGE_ME_GENERATE_HIGH_ENTROPY_32_PLUS_CHAR_SECRET",
        )

    unconfigured = PhoneNumberProcessor(
        Settings(_env_file=None, environment="test", phone_hmac_secret=None)
    )
    with pytest.raises(PhoneSecurityConfigError):
        unconfigured.fingerprint_number("+14155550100")
