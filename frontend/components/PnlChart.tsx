import { useMemo } from "react";
import { snapshotPoints } from "@/lib/portfolio";
import type { Snapshot } from "@/lib/types";
import { LineChart } from "./LineChart";
import { EmptyState, Panel } from "./Panel";

export function PnlChart({ snapshots }: { snapshots: Snapshot[] | null }) {
  const points = useMemo(() => snapshotPoints(snapshots ?? []), [snapshots]);
  return (
    <Panel title="Portfolio value, last hour" area="pnl" testId="pnl-chart">
      {points.length > 1 ? (
        <div className="min-h-0 flex-1 p-1">
          <LineChart points={points} label="Total portfolio value over the last hour" />
        </div>
      ) : (
        <EmptyState>
          Your portfolio value is recorded every 30 seconds. The chart starts at the second record.
        </EmptyState>
      )}
    </Panel>
  );
}
