"use client";

import { type FormEvent, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { formatSignedPercent, toneClass } from "@/lib/format";
import type { Prices, TickerState } from "@/lib/prices";
import type { WatchlistEntry } from "@/lib/types";
import { FlashPrice } from "./FlashPrice";
import { LineChart } from "./LineChart";
import { EmptyState, Panel } from "./Panel";
import { BUTTON, INPUT } from "./styles";

interface RowProps {
  ticker: string;
  state?: TickerState;
  selected: boolean;
  onSelect: (ticker: string) => void;
  onRemove: (ticker: string) => void;
}

function WatchlistRow({ ticker, state, selected, onSelect, onRemove }: RowProps) {
  const change = state?.update.session_change_percent ?? 0;
  return (
    <tr
      data-testid={`watchlist-row-${ticker}`}
      onClick={() => onSelect(ticker)}
      className={`group cursor-pointer border-b border-line/60 ${
        selected ? "bg-raised shadow-[inset_2px_0_var(--color-accent)]" : "hover:bg-raised/60"
      }`}
    >
      <td className="h-9 pl-3">
        <button type="button" aria-pressed={selected} className="font-semibold">
          {ticker}
        </button>
      </td>
      <td className="px-1">
        {/* The chart ignores the mouse, so that the row gets the clicks. */}
        <div className="pointer-events-none h-7">
          {state && (
            <LineChart
              sparkline
              points={state.history}
              color={change < 0 ? "down" : "up"}
              label={`${ticker} price since the page was opened`}
            />
          )}
        </div>
      </td>
      <td className="text-right">
        <FlashPrice state={state} testId={`watchlist-price-${ticker}`} />
      </td>
      <td className={`pl-1 text-right ${toneClass(change)}`}>
        {state ? formatSignedPercent(change) : "–"}
      </td>
      <td className="pr-1 text-center">
        <button
          type="button"
          data-testid={`watchlist-remove-${ticker}`}
          aria-label={`Remove ${ticker} from the watchlist`}
          title={`Remove ${ticker}`}
          onClick={(event) => {
            event.stopPropagation();
            onRemove(ticker);
          }}
          className="size-6 rounded-xs text-muted hover:bg-line hover:text-ink"
        >
          ×
        </button>
      </td>
    </tr>
  );
}

interface WatchlistProps {
  entries: WatchlistEntry[] | null;
  prices: Prices;
  selected: string | null;
  onSelect: (ticker: string) => void;
  onChange: () => Promise<void>;
}

export function Watchlist({ entries, prices, selected, onSelect, onChange }: WatchlistProps) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    }
    await onChange();
  }

  function add(event: FormEvent) {
    event.preventDefault();
    const ticker = input.trim().toUpperCase();
    if (!ticker) return;
    void run(async () => {
      await api.addTicker(ticker);
      setInput("");
    });
  }

  return (
    <Panel title="Watchlist" area="watch" testId="watchlist">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full table-fixed">
          <thead className="sticky top-0 z-10 bg-panel text-muted">
            <tr className="h-7 border-b border-line text-right *:font-normal">
              <th className="w-15 pl-3 text-left">Ticker</th>
              <th className="px-1 text-left">Trend</th>
              <th className="w-18 pr-1">Price</th>
              <th className="w-16">Chg %</th>
              <th className="w-7">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {entries?.map(({ ticker }) => (
              <WatchlistRow
                key={ticker}
                ticker={ticker}
                state={prices[ticker]}
                selected={ticker === selected}
                onSelect={onSelect}
                onRemove={(t) => void run(() => api.removeTicker(t))}
              />
            ))}
          </tbody>
        </table>
        {entries?.length === 0 && (
          <EmptyState>Your watchlist is empty. Add a ticker below to follow its price.</EmptyState>
        )}
      </div>
      {error && (
        <p
          role="alert"
          data-testid="watchlist-error"
          className="border-t border-line px-3 py-1.5 text-down"
        >
          {error}
        </p>
      )}
      <form onSubmit={add} className="flex shrink-0 gap-2 border-t border-line p-2">
        <input
          data-testid="watchlist-add-input"
          aria-label="Ticker to add"
          placeholder="Add ticker, e.g. PYPL"
          autoComplete="off"
          spellCheck={false}
          value={input}
          onChange={(event) => {
            setError(null);
            setInput(event.target.value);
          }}
          className={`${INPUT} min-w-0 flex-1 uppercase placeholder:normal-case`}
        />
        <button type="submit" data-testid="watchlist-add-button" className={BUTTON}>
          Add
        </button>
      </form>
    </Panel>
  );
}
