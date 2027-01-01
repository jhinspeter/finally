"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatMoney, formatQuantity } from "@/lib/format";
import type { Prices } from "@/lib/prices";
import type { Side } from "@/lib/types";
import { BUTTON, INPUT } from "./styles";

interface TradeBarProps {
  ticker: string;
  prices: Prices;
  onTickerChange: (ticker: string) => void;
  onTraded: () => Promise<void>;
}

export function TradeBar({ ticker, prices, onTickerChange, onTraded }: TradeBarProps) {
  const [quantity, setQuantity] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);

  // The ticker also changes from outside, when one is selected. An error about the previous
  // ticker no longer applies. The confirmation stays: it names its ticker, and selling a
  // whole position can itself change the selection.
  const [previousTicker, setPreviousTicker] = useState(ticker);
  if (ticker !== previousTicker) {
    setPreviousTicker(ticker);
    setError(null);
  }

  const symbol = ticker.trim().toUpperCase();
  const price = prices[symbol]?.update.price;
  const estimate = price && Number(quantity) > 0 ? price * Number(quantity) : null;

  async function submit(side: Side) {
    setError(null);
    setConfirmation(null);
    if (!symbol) return setError("Enter a ticker.");
    if (!quantity) return setError("Enter a quantity.");

    setPending(true);
    try {
      const { trade } = await api.trade(symbol, Number(quantity), side);
      const verb = trade.side === "buy" ? "Bought" : "Sold";
      setConfirmation(
        `${verb} ${formatQuantity(trade.quantity)} ${trade.ticker} at ${formatMoney(trade.price)}.`,
      );
      setQuantity("");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setPending(false);
    }
    // Even a failed trade can change the watchlist (the ticker is added first).
    await onTraded();
  }

  return (
    <section
      aria-label="Trade"
      style={{ gridArea: "trade" }}
      className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 rounded-sm border border-line bg-panel px-3 py-2"
    >
      <fieldset disabled={pending} className="contents">
        <label className="flex items-center gap-2 text-muted">
          Ticker
          <input
            data-testid="trade-ticker"
            autoComplete="off"
            spellCheck={false}
            value={ticker}
            onChange={(event) => onTickerChange(event.target.value)}
            className={`${INPUT} w-20 font-semibold uppercase`}
          />
        </label>
        <label className="flex items-center gap-2 text-muted">
          Shares
          <input
            data-testid="trade-quantity"
            type="number"
            min="0.01"
            step="0.01"
            placeholder="0.00"
            value={quantity}
            onChange={(event) => {
              setError(null);
              setQuantity(event.target.value);
            }}
            className={`${INPUT} w-24`}
          />
        </label>
        <div className="flex gap-2">
          <button
            type="button"
            data-testid="trade-buy"
            onClick={() => void submit("buy")}
            className={BUTTON}
          >
            Buy
          </button>
          <button
            type="button"
            data-testid="trade-sell"
            onClick={() => void submit("sell")}
            className="h-8 rounded-xs border border-submit-hover px-4 font-semibold hover:bg-submit/40 disabled:opacity-50"
          >
            Sell
          </button>
        </div>
      </fieldset>
      <div className="min-w-0 flex-1 basis-40" aria-live="polite">
        {error ? (
          <p data-testid="trade-error" className="text-down">
            {error}
          </p>
        ) : estimate ? (
          <p className="text-muted">About {formatMoney(estimate)} at the current price</p>
        ) : (
          <p className="text-muted">{confirmation ?? "Market order, filled instantly"}</p>
        )}
      </div>
    </section>
  );
}
