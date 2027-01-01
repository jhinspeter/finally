import type { ReactNode } from "react";
import type { ConnectionStatus } from "@/hooks/usePriceStream";
import { formatMoney, formatSignedMoney, toneClass } from "@/lib/format";
import type { Portfolio } from "@/lib/types";

const STATUS = {
  connected: { label: "Live", dot: "bg-up" },
  reconnecting: { label: "Connecting", dot: "bg-accent" },
  disconnected: { label: "Disconnected", dot: "bg-down" },
};

function Figure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline gap-2">
      <dt className="text-muted">{label}</dt>
      {children}
    </div>
  );
}

interface HeaderProps {
  portfolio: Portfolio | null;
  status: ConnectionStatus;
}

export function Header({ portfolio, status }: HeaderProps) {
  const { label, dot } = STATUS[status];
  return (
    <header className="flex min-h-13 shrink-0 flex-wrap items-center gap-x-8 gap-y-1 border-b border-line bg-panel px-4 py-1.5">
      <h1 className="text-lg font-bold tracking-tight" style={{ fontStretch: "110%" }}>
        Fin<span className="text-accent">Ally</span>
      </h1>
      <dl className="flex flex-wrap items-baseline gap-x-7 gap-y-1">
        <Figure label="Total value">
          <dd
            data-testid="total-value"
            className="text-2xl leading-none font-semibold"
            style={{ fontStretch: "100%" }}
          >
            {portfolio ? formatMoney(portfolio.total_value) : "–"}
          </dd>
        </Figure>
        <Figure label="Cash">
          <dd data-testid="cash-balance" className="text-[15px] font-medium">
            {portfolio ? formatMoney(portfolio.cash_balance) : "–"}
          </dd>
        </Figure>
        <Figure label="Unrealized P&L">
          <dd className={`text-[15px] font-medium ${toneClass(portfolio?.unrealized_pnl ?? 0)}`}>
            {portfolio ? formatSignedMoney(portfolio.unrealized_pnl) : "–"}
          </dd>
        </Figure>
      </dl>
      <div
        data-testid="connection-status"
        data-status={status}
        role="status"
        className="ml-auto flex items-center gap-2 text-muted"
      >
        <span aria-hidden className={`size-2 rounded-full ${dot}`} />
        {label}
      </div>
    </header>
  );
}
