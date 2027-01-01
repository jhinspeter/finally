import { describe, expect, it } from "vitest";
import { layoutTiles, tileColor } from "./heatmap";
import { livePortfolio, snapshotPoints } from "./portfolio";
import { applyPriceEvent } from "./prices";
import type { Portfolio, Position, PriceUpdate } from "./types";

const position = (ticker: string, quantity: number, avg_cost: number, price: number): Position => ({
  ticker,
  quantity,
  avg_cost,
  current_price: price,
  market_value: quantity * price,
  unrealized_pnl: 0,
  unrealized_pnl_percent: 0,
});

const portfolio: Portfolio = {
  cash_balance: 1000,
  positions_value: 0,
  total_value: 0,
  unrealized_pnl: 0,
  positions: [position("A", 10, 100, 100), position("B", 2, 50, 40)],
};

describe("livePortfolio", () => {
  it("uses the live price, and the portfolio price when there is none", () => {
    const prices = applyPriceEvent({}, { A: { price: 110, timestamp: 1 } as PriceUpdate });
    const live = livePortfolio(portfolio, prices);
    expect(live.positions_value).toBeCloseTo(1180);
    expect(live.total_value).toBeCloseTo(2180);
    expect(live.unrealized_pnl).toBeCloseTo(80);
    expect(live.positions[0].unrealized_pnl_percent).toBeCloseTo(10);
    expect(live.positions[1].unrealized_pnl_percent).toBeCloseTo(-20);
  });

  it("equals the cash when there are no positions", () => {
    expect(livePortfolio({ ...portfolio, positions: [] }, {}).total_value).toBe(1000);
  });
});

describe("snapshotPoints", () => {
  it("keeps the last of several snapshots in the same second", () => {
    const points = snapshotPoints([
      { recorded_at: "2026-12-23T14:00:00Z", total_value: 1 },
      { recorded_at: "2026-12-23T14:00:00Z", total_value: 2 },
      { recorded_at: "2026-12-23T14:00:30Z", total_value: 3 },
    ]);
    expect(points.map((p) => p.value)).toEqual([2, 3]);
    expect(points[1].time - points[0].time).toBe(30);
  });
});

describe("heatmap", () => {
  it("sizes tiles by market value", () => {
    const tiles = layoutTiles([position("A", 1, 1, 100), position("B", 1, 1, 300)], 400, 100);
    expect(tiles.map((t) => t.position.ticker)).toEqual(["B", "A"]);
    expect(tiles[0].width / tiles[1].width).toBeCloseTo(3, 1);
  });

  it("has no tiles without space or positions", () => {
    expect(layoutTiles([], 100, 100)).toEqual([]);
    expect(layoutTiles(portfolio.positions, 0, 0)).toEqual([]);
  });

  it("is neutral at zero and saturates at the limit", () => {
    expect(tileColor(0)).toContain(" 0%");
    expect(tileColor(-50)).toContain("heat-down) 100%");
  });
});
