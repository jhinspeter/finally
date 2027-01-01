import { formatSignedPercent, toneClass } from "@/lib/format";
import type { TickerState } from "@/lib/prices";
import { FlashPrice } from "./FlashPrice";
import { LineChart } from "./LineChart";
import { EmptyState, Panel } from "./Panel";

export function PriceChart({ ticker, state }: { ticker: string | null; state?: TickerState }) {
  const change = state?.update.session_change_percent ?? 0;
  return (
    <Panel
      title={ticker ?? "Price chart"}
      area="chart"
      testId="main-chart"
      ticker={ticker ?? undefined}
      aside={
        state && (
          <div className="flex items-baseline gap-2">
            <span className="text-[15px] font-semibold">
              <FlashPrice state={state} />
            </span>
            <span className={toneClass(change)}>{formatSignedPercent(change)}</span>
          </div>
        )
      }
    >
      {ticker && state ? (
        <div className="min-h-0 flex-1 p-1">
          <LineChart
            key={ticker}
            logo
            points={state.history}
            label={`${ticker} price since the page was opened`}
          />
        </div>
      ) : (
        <EmptyState>
          {ticker
            ? `Waiting for the first ${ticker} price.`
            : "Select a ticker in the watchlist to chart its price."}
        </EmptyState>
      )}
    </Panel>
  );
}
