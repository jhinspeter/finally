import { describe, expect, it } from "vitest";
import { appendPoint, applyPriceEvent, MAX_POINTS } from "./prices";
import type { PriceUpdate } from "./types";

const update = (ticker: string, price: number, timestamp: number): PriceUpdate => ({
  ticker,
  price,
  timestamp,
  previous_price: price,
  open_price: 100,
  change: 0,
  change_percent: 0,
  session_change_percent: price - 100,
  direction: "flat",
});

describe("appendPoint", () => {
  it("replaces the last point within the same second", () => {
    const history = appendPoint(appendPoint([], 10.1, 1), 10.6, 2);
    expect(history).toEqual([{ time: 10, value: 2 }]);
    expect(appendPoint(history, 11.1, 3)).toEqual([
      { time: 10, value: 2 },
      { time: 11, value: 3 },
    ]);
  });

  it("keeps times increasing when the clock goes backwards", () => {
    expect(appendPoint([{ time: 10, value: 1 }], 5, 2)).toEqual([{ time: 10, value: 2 }]);
  });

  it("drops the oldest points beyond the limit", () => {
    const full = Array.from({ length: MAX_POINTS }, (_, time) => ({ time, value: 1 }));
    const history = appendPoint(full, MAX_POINTS, 2);
    expect(history).toHaveLength(MAX_POINTS);
    expect(history[0].time).toBe(1);
  });
});

describe("applyPriceEvent", () => {
  it("flashes only on a change, with a new id each time", () => {
    const first = applyPriceEvent({}, { A: update("A", 100, 1) });
    expect(first.A.flash).toBeNull();
    const up = applyPriceEvent(first, { A: update("A", 101, 2) });
    expect(up.A.flash).toEqual({ id: 1, direction: "up" });
    const same = applyPriceEvent(up, { A: update("A", 101, 3) });
    expect(same.A.flash).toBe(up.A.flash);
    const upAgain = applyPriceEvent(same, { A: update("A", 102, 4) });
    expect(upAgain.A.flash).toEqual({ id: 2, direction: "up" });
    const down = applyPriceEvent(upAgain, { A: update("A", 99, 5) });
    expect(down.A.flash).toEqual({ id: 3, direction: "down" });
  });

  it("adds new tickers and drops missing ones", () => {
    const first = applyPriceEvent({}, { A: update("A", 100, 1) });
    const second = applyPriceEvent(first, { B: update("B", 50, 2) });
    expect(Object.keys(second)).toEqual(["B"]);
    expect(applyPriceEvent(second, {})).toEqual({});
  });
});
