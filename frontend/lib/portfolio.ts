import type { Point, Prices } from "./prices";
import type { Portfolio, Position, Snapshot } from "./types";

/** Revalues a position at the live price, or at the portfolio's price if none is streaming. */
function revalue(position: Position, prices: Prices): Position {
  const price = prices[position.ticker]?.update.price ?? position.current_price;
  const { quantity, avg_cost } = position;
  return {
    ...position,
    current_price: price,
    market_value: quantity * price,
    unrealized_pnl: (price - avg_cost) * quantity,
    unrealized_pnl_percent: avg_cost > 0 ? (price / avg_cost - 1) * 100 : 0,
  };
}

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

/** The portfolio with every price-dependent figure recomputed from the live prices. */
export function livePortfolio(portfolio: Portfolio, prices: Prices): Portfolio {
  const positions = portfolio.positions.map((position) => revalue(position, prices));
  const positionsValue = sum(positions.map((p) => p.market_value));
  return {
    cash_balance: portfolio.cash_balance,
    positions_value: positionsValue,
    total_value: portfolio.cash_balance + positionsValue,
    unrealized_pnl: sum(positions.map((p) => p.unrealized_pnl)),
    positions,
  };
}

/** Snapshots as chart points. Of several in the same second, the last one wins. */
export function snapshotPoints(snapshots: Snapshot[]): Point[] {
  const points: Point[] = [];
  for (const { recorded_at, total_value } of snapshots) {
    const time = Math.floor(Date.parse(recorded_at) / 1000);
    const last = points.at(-1);
    if (!last || time > last.time) points.push({ time, value: total_value });
    else last.value = total_value;
  }
  return points;
}
