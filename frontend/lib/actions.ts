import { formatMoney, formatQuantity } from "./format";
import type { TradeAction, WatchlistAction } from "./types";

// A failed action can hold whatever the LLM sent: an unknown side or action, a ticker of "?"
// or a quantity of 0. Such values are left out of the text; the error is always shown.

const isKnown = (ticker: string) => ticker !== "" && ticker !== "?";

export function describeTrade(trade: TradeAction): string {
  const { side, quantity, ticker, status, price, error } = trade;
  const shares = `${formatQuantity(quantity)} ${ticker}`;
  if (status === "failed") {
    const valid = (side === "buy" || side === "sell") && quantity > 0 && isKnown(ticker);
    return `Couldn't ${valid ? `${side} ${shares}` : "place a trade"}: ${error ?? "unknown error"}`;
  }
  const verb = side === "buy" ? "Bought" : "Sold";
  return `${verb} ${shares}${price == null ? "" : ` at ${formatMoney(price)}`}`;
}

export function describeWatchlistChange(change: WatchlistAction): string {
  const { action, ticker, status, error } = change;
  if (status === "failed") {
    const valid = (action === "add" || action === "remove") && isKnown(ticker);
    return `Couldn't ${valid ? `${action} ${ticker}` : "change the watchlist"}: ${error ?? "unknown error"}`;
  }
  return action === "add"
    ? `Added ${ticker} to the watchlist`
    : `Removed ${ticker} from the watchlist`;
}
