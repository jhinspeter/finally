"use client";

import { useCallback, useEffect, useState } from "react";
import { usePriceStream } from "@/hooks/usePriceStream";
import { useResource } from "@/hooks/useResource";
import { api } from "@/lib/api";
import { livePortfolio } from "@/lib/portfolio";
import { ChatPanel } from "./ChatPanel";
import { Header } from "./Header";
import { Heatmap } from "./Heatmap";
import { PnlChart } from "./PnlChart";
import { Positions } from "./Positions";
import { PriceChart } from "./PriceChart";
import { TradeBar } from "./TradeBar";
import { Watchlist } from "./Watchlist";

const HISTORY_REFRESH_MS = 30_000;

export function Workstation() {
  const { prices, status } = usePriceStream();
  const [storedPortfolio, refreshPortfolio] = useResource(api.portfolio);
  const [history, refreshHistory] = useResource(api.history);
  const [watchlist, refreshWatchlist] = useResource(api.watchlist);
  const [selected, setSelected] = useState<string | null>(null);
  // Null until the user types a ticker; the trade bar then follows the selected one.
  const [typedTicker, setTypedTicker] = useState<string | null>(null);

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshPortfolio(), refreshHistory(), refreshWatchlist()]);
  }, [refreshPortfolio, refreshHistory, refreshWatchlist]);

  // Load at once, without waiting for the price stream.
  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Load again on each (re)connect, since the data may have changed meanwhile.
  const connected = status === "connected";
  useEffect(() => {
    if (connected) void refreshAll();
  }, [connected, refreshAll]);

  useEffect(() => {
    const timer = setInterval(refreshHistory, HISTORY_REFRESH_MS);
    return () => clearInterval(timer);
  }, [refreshHistory]);

  const portfolio = storedPortfolio && livePortfolio(storedPortfolio, prices);

  // A selected ticker that is no longer watched or held gives way to the first available one.
  const available = [...(watchlist ?? []), ...(portfolio?.positions ?? [])].map((t) => t.ticker);
  const active = selected && available.includes(selected) ? selected : (available[0] ?? null);

  const select = useCallback((ticker: string) => {
    setSelected(ticker);
    setTypedTicker(null);
  }, []);

  return (
    <div className="flex min-h-dvh flex-col min-[1200px]:h-dvh min-[1200px]:min-h-[640px]">
      <Header portfolio={portfolio} status={status} />
      <main className="workspace">
        <Watchlist
          entries={watchlist}
          prices={prices}
          selected={active}
          onSelect={select}
          onChange={refreshWatchlist}
        />
        <PriceChart ticker={active} state={active ? prices[active] : undefined} />
        <TradeBar
          ticker={typedTicker ?? active ?? ""}
          prices={prices}
          onTickerChange={setTypedTicker}
          onTraded={refreshAll}
        />
        <Positions positions={portfolio?.positions} onSelect={select} />
        <Heatmap positions={portfolio?.positions} onSelect={select} />
        <PnlChart snapshots={history} />
        <ChatPanel onReply={refreshAll} />
      </main>
    </div>
  );
}
