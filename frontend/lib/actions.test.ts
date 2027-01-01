import { describe, expect, it } from "vitest";
import { describeTrade, describeWatchlistChange } from "./actions";

const failed = { status: "failed", error: "Invalid action" } as const;

describe("describeTrade", () => {
  it("describes executed and failed trades", () => {
    const trade = { ticker: "AAPL", side: "buy", quantity: 10 };
    expect(describeTrade({ ...trade, status: "executed", price: 191.75 })).toBe(
      "Bought 10 AAPL at $191.75",
    );
    expect(describeTrade({ ...trade, ...failed })).toBe("Couldn't buy 10 AAPL: Invalid action");
  });

  it.each([
    { ticker: "?", side: "buy", quantity: 1 },
    { ticker: "AAPL", side: "short", quantity: 1 },
    { ticker: "AAPL", side: "buy", quantity: 0 },
  ])("leaves out placeholder values: %o", (trade) => {
    expect(describeTrade({ ...trade, ...failed })).toBe("Couldn't place a trade: Invalid action");
  });
});

describe("describeWatchlistChange", () => {
  it("describes valid and malformed changes", () => {
    expect(describeWatchlistChange({ ticker: "PYPL", action: "add", status: "executed" })).toBe(
      "Added PYPL to the watchlist",
    );
    expect(describeWatchlistChange({ ticker: "ZZZ", action: "remove", ...failed })).toBe(
      "Couldn't remove ZZZ: Invalid action",
    );
    expect(describeWatchlistChange({ ticker: "?", action: "?", ...failed })).toBe(
      "Couldn't change the watchlist: Invalid action",
    );
  });
});
