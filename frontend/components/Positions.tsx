import {
  formatMoney,
  formatQuantity,
  formatSignedMoney,
  formatSignedPercent,
  toneClass,
} from "@/lib/format";
import type { Position } from "@/lib/types";
import { EmptyState, Panel } from "./Panel";

interface PositionsProps {
  positions: Position[] | undefined;
  onSelect: (ticker: string) => void;
}

export function Positions({ positions, onSelect }: PositionsProps) {
  return (
    <Panel title="Positions" area="positions" testId="positions-table">
      {positions?.length === 0 ? (
        <EmptyState>No open positions. Buy shares above, or ask FinAlly to do it.</EmptyState>
      ) : (
        <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full">
            <thead className="sticky top-0 bg-panel whitespace-nowrap text-muted">
              <tr className="h-7 border-b border-line text-right *:px-2 *:font-normal *:first:pl-3 *:last:pr-3">
                <th className="text-left">Ticker</th>
                <th>Quantity</th>
                <th>Avg cost</th>
                <th>Price</th>
                <th>P&amp;L</th>
                <th>% change</th>
              </tr>
            </thead>
            <tbody>
              {positions?.map((position) => (
                <tr
                  key={position.ticker}
                  data-testid={`position-row-${position.ticker}`}
                  onClick={() => onSelect(position.ticker)}
                  className="h-8 cursor-pointer border-b border-line/60 text-right *:px-2 *:first:pl-3 *:last:pr-3 hover:bg-raised/60"
                >
                  <td className="text-left">
                    <button type="button" className="font-semibold">
                      {position.ticker}
                    </button>
                  </td>
                  <td data-testid={`position-quantity-${position.ticker}`}>
                    {formatQuantity(position.quantity)}
                  </td>
                  <td>{formatMoney(position.avg_cost)}</td>
                  <td>{formatMoney(position.current_price)}</td>
                  <td className={toneClass(position.unrealized_pnl)}>
                    {formatSignedMoney(position.unrealized_pnl)}
                  </td>
                  <td className={toneClass(position.unrealized_pnl_percent)}>
                    {formatSignedPercent(position.unrealized_pnl_percent)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
