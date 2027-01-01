"use client";

import { useRef } from "react";
import { useSize } from "@/hooks/useSize";
import { formatMoney, formatSignedMoney, formatSignedPercent } from "@/lib/format";
import { FULL_COLOR_PERCENT, layoutTiles, tileColor } from "@/lib/heatmap";
import type { Position } from "@/lib/types";
import { EmptyState, Panel } from "./Panel";

function Legend() {
  const gradient = [-FULL_COLOR_PERCENT, -0.01, 0.01, FULL_COLOR_PERCENT].map(tileColor).join(", ");
  return (
    <div className="flex shrink-0 items-center gap-1.5 text-[11px] text-muted">
      −{FULL_COLOR_PERCENT}%
      <span
        aria-hidden
        className="h-2 w-12 rounded-xs"
        style={{ background: `linear-gradient(to right, ${gradient})` }}
      />
      +{FULL_COLOR_PERCENT}%
    </div>
  );
}

interface HeatmapProps {
  positions: Position[] | undefined;
  onSelect: (ticker: string) => void;
}

export function Heatmap({ positions = [], onSelect }: HeatmapProps) {
  const container = useRef<HTMLDivElement>(null);
  const { width, height } = useSize(container);

  return (
    <Panel title="Heatmap" area="heatmap" testId="heatmap" aside={<Legend />}>
      <div className="flex min-h-0 flex-1 p-1">
        <div ref={container} className="relative flex min-w-0 flex-1 overflow-hidden">
          {positions.length === 0 && (
            <EmptyState>
              Positions appear here, sized by weight and colored by profit or loss.
            </EmptyState>
          )}
          {layoutTiles(positions, width, height).map(({ position, x, y, ...tile }) => {
            const { ticker, market_value, unrealized_pnl, unrealized_pnl_percent } = position;
            const percent = formatSignedPercent(unrealized_pnl_percent);
            const details = `${ticker}: ${formatMoney(market_value)}, P&L ${formatSignedMoney(unrealized_pnl)} (${percent})`;
            return (
              <button
                key={ticker}
                type="button"
                title={details}
                aria-label={details}
                onClick={() => onSelect(ticker)}
                className="absolute flex flex-col items-center justify-center rounded-xs leading-tight text-white hover:brightness-115 focus-visible:-outline-offset-2"
                style={{
                  left: x,
                  top: y,
                  ...tile,
                  background: tileColor(unrealized_pnl_percent),
                }}
              >
                {tile.width >= 44 && tile.height >= 20 && (
                  <span className="font-semibold">{ticker}</span>
                )}
                {tile.width >= 52 && tile.height >= 38 && <span>{percent}</span>}
              </button>
            );
          })}
        </div>
      </div>
    </Panel>
  );
}
