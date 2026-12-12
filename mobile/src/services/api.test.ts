import * as SecureStore from "expo-secure-store";

import { api } from "./api";

describe("mobile API client", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("adds no Authorization header when no token is stored", async () => {
    const fetchMock = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "healthy", service: "TalkShield API" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await api.lookup("+14155550100");

    expect(SecureStore.getItemAsync).toHaveBeenCalled();
    const [, options] = fetchMock.mock.calls[0];
    expect(options?.headers).not.toHaveProperty("Authorization");
  });

  it("uses caller lookup as a query parameter and never places the number in a JSON body", async () => {
    const fetchMock = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({
        found: false,
        risk_level: "unknown",
        reputation_score: null,
        classification: "unrated",
        recommendation: "no_warning",
        algorithm_version: "rule_v1",
        total_reports: 0,
        signals: [],
      }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await api.lookup("+14155550100");

    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/api/v1/callers/lookup?");
    expect(String(url)).toContain("phone_number=");
    expect(options?.body).toBeUndefined();
  });

  it("clears the SecureStore token after an unauthorized response", async () => {
    jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Authentication credentials were not provided." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(api.profile()).rejects.toMatchObject({ status: 401 });
    expect(SecureStore.deleteItemAsync).toHaveBeenCalled();
  });
});
