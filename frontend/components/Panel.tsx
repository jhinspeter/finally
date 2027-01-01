import type { ReactNode } from "react";

interface PanelProps {
  title: ReactNode;
  aside?: ReactNode;
  area: string;
  testId: string;
  ticker?: string;
  children: ReactNode;
}

/** A titled region of the workspace grid. The content area fills the remaining height. */
export function Panel({ title, aside, area, testId, ticker, children }: PanelProps) {
  return (
    <section
      data-testid={testId}
      data-ticker={ticker}
      style={{ gridArea: area }}
      className="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-sm border border-line bg-panel"
    >
      <header className="flex h-8 shrink-0 items-center justify-between gap-3 border-b border-line px-3">
        <h2 className="truncate font-semibold">{title}</h2>
        {aside}
      </header>
      <div className="flex min-h-0 flex-1 flex-col">{children}</div>
    </section>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="m-auto max-w-[36ch] p-4 text-center text-balance text-muted">{children}</p>;
}
