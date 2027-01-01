import { describe, expect, it } from "vitest";
import { errorDetail } from "./api";
import {
  formatMoney,
  formatQuantity,
  formatSignedMoney,
  formatSignedPercent,
  toneClass,
} from "./format";

describe("formatting", () => {
  it("formats money", () => {
    expect(formatMoney(10000)).toBe("$10,000.00");
    expect(formatMoney(-0.001)).toBe("$0.00");
    expect(formatSignedMoney(12.5)).toBe("+$12.50");
    expect(formatSignedMoney(-12.5)).toBe("-$12.50");
    expect(formatSignedMoney(0.001)).toBe("$0.00");
  });

  it("formats percentages and quantities", () => {
    expect(formatSignedPercent(0.9211)).toBe("+0.92%");
    expect(formatSignedPercent(-0.001)).toBe("0.00%");
    expect(formatQuantity(10)).toBe("10");
    expect(formatQuantity(0.25)).toBe("0.25");
  });

  it("colors by the displayed value", () => {
    expect(toneClass(0.001)).toBe("text-muted");
    expect(toneClass(-1)).toBe("text-down");
  });
});

describe("errorDetail", () => {
  it("reads business and validation errors", () => {
    expect(errorDetail({ detail: "Insufficient cash" })).toBe("Insufficient cash");
    expect(errorDetail({ detail: [{ msg: "Field required" }, { msg: "Too long" }] })).toBe(
      "Field required; Too long",
    );
    expect(errorDetail(null)).toBeNull();
    expect(errorDetail({})).toBeNull();
  });
});
