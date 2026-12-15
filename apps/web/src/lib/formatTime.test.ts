import { describe, expect, it } from "vitest";
import { formatTime } from "./formatTime";

describe("formatTime", () => {
  it("returns an empty string for invalid dates", () => {
    expect(formatTime("not-a-date")).toBe("");
  });

  it("formats today's time without a date", () => {
    const now = new Date();
    const result = formatTime(now.toISOString());
    expect(result).toMatch(/^\d{2}:\d{2}$/);
  });

  it("formats older dates with date and time", () => {
    const result = formatTime("2020-01-02T03:04:00.000Z");
    expect(result).toMatch(/\d{2}\/\d{2}\/\d{4}/);
  });
});
