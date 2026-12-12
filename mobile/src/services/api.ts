import type {
  CallerLookup, DisputeCreate, DisputeResponse, LoginResponse,
  ReportCreate, ReportList, ReportResponse, User,
} from "../types/api";
import { clearAuthToken, getAuthToken } from "../storage/platformStorage";

export const TOKEN_KEY = "talkshield.auth.access_token";

const configuredUrl =
  process.env.EXPO_PUBLIC_API_URL?.replace(/\/$/, "") ??
  "http://10.0.2.2:8000";

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

const unauthorizedHandlers = new Set<() => void>();

export function onUnauthorized(handler: () => void): () => void {
  unauthorizedHandlers.add(handler);
  return () => unauthorizedHandlers.delete(handler);
}

async function notifyUnauthorized(): Promise<void> {
  await clearAuthToken(TOKEN_KEY);
  unauthorizedHandlers.forEach((handler) => handler());
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await getAuthToken(TOKEN_KEY);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 12_000);

  try {
    const response = await fetch(`${configuredUrl}${path}`, {
      ...options,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers ?? {}),
      },
      signal: controller.signal,
    });
    const text = await response.text();
    let body: unknown = null;
    if (text) {
      try { body = JSON.parse(text); } catch { body = null; }
    }
    if (!response.ok) {
      const detail =
        body && typeof body === "object" && "detail" in body
          ? (body as { detail?: unknown }).detail
          : null;
      const message =
        typeof detail === "string"
          ? detail
          : response.status === 401
            ? "Please sign in again."
            : "The server could not complete the request.";
      if (response.status === 401) await notifyUnauthorized();
      throw new ApiError(message, response.status);
    }
    return body as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The request timed out.", 0);
    }
    throw new ApiError("Unable to reach TalkShield. Check your connection.", 0);
  } finally {
    clearTimeout(timeout);
  }
}

export const api = {
  register: (email: string, password: string) =>
    request<User>("/api/v1/auth/register", {
      method: "POST", body: JSON.stringify({ email, password }),
    }),
  login: (email: string, password: string) =>
    request<LoginResponse>("/api/v1/auth/login", {
      method: "POST", body: JSON.stringify({ email, password }),
    }),
  profile: () => request<User>("/api/v1/auth/me"),
  lookup: (phoneNumber: string, region?: string) => {
    const params = new URLSearchParams({ phone_number: phoneNumber });
    if (region) params.set("region", region);
    return request<CallerLookup>(`/api/v1/callers/lookup?${params.toString()}`);
  },
  submitReport: (payload: ReportCreate) =>
    request<ReportResponse>("/api/v1/reports", {
      method: "POST", body: JSON.stringify(payload),
    }),
  reportHistory: (limit = 20, offset = 0) =>
    request<ReportList>(`/api/v1/reports/me?limit=${limit}&offset=${offset}`),
  submitDispute: (payload: DisputeCreate) =>
    request<DisputeResponse>("/api/v1/disputes", {
      method: "POST", body: JSON.stringify(payload),
    }),
  readiness: () =>
    request<{ status: string; checks: { database: string } }>(
      "/api/v1/health/ready",
    ),
};
