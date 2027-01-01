import type { PriceUpdate } from "./types";

/** One chart point. `time` is in whole Unix seconds, as Lightweight Charts requires. */
export interface Point {
  time: number;
  value: number;
}

export interface Flash {
  id: number;
  direction: "up" | "down";
}

export interface TickerState {
  update: PriceUpdate;
  history: Point[];
  /** The latest price change. A new `id` restarts the flash animation. */
  flash: Flash | null;
}

export type Prices = Record<string, TickerState>;

/** One hour at one point per second. */
export const MAX_POINTS = 3600;

/**
 * Adds a tick, keeping times strictly increasing: ticks within the same second (or from a
 * clock that went backwards) replace the last point.
 */
export function appendPoint(history: Point[], timestamp: number, value: number): Point[] {
  const last = history.at(-1);
  const time = Math.floor(timestamp);
  if (!last || time > last.time) return [...history, { time, value }].slice(-MAX_POINTS);
  if (last.value === value) return history;
  return [...history.slice(0, -1), { time: last.time, value }];
}

function nextFlash(previous: TickerState | undefined, price: number): Flash | null {
  if (!previous || price === previous.update.price) return previous?.flash ?? null;
  return {
    id: (previous.flash?.id ?? 0) + 1,
    direction: price > previous.update.price ? "up" : "down",
  };
}

/** Applies one SSE event. It holds every tracked ticker, so missing ones are dropped. */
export function applyPriceEvent(prices: Prices, event: Record<string, PriceUpdate>): Prices {
  return Object.fromEntries(
    Object.entries(event).map(([ticker, update]) => {
      const previous = prices[ticker];
      return [
        ticker,
        {
          update,
          history: appendPoint(previous?.history ?? [], update.timestamp, update.price),
          flash: nextFlash(previous, update.price),
        },
      ];
    }),
  );
}
