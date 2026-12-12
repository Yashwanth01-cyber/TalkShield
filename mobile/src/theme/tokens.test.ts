import { palette, radius, spacing, typography } from "./tokens";

describe("TalkShield theme tokens", () => {
  it("provides complete light and dark palettes", () => {
    expect(Object.keys(palette.light)).toEqual(Object.keys(palette.dark));
    expect(palette.dark.background).toBe("#0B1020");
    expect(palette.light.background).toBe("#F5F7FB");
  });

  it("provides shared spacing, radius, and typography scales", () => {
    expect(spacing.lg).toBeGreaterThan(spacing.sm);
    expect(radius.pill).toBeGreaterThan(radius.lg);
    expect(typography.body.fontSize).toBeGreaterThan(0);
  });
});
