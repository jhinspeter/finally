import { useEffect, useState } from "react";
import { applyPriceEvent, type Prices } from "@/lib/prices";

export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

const REOPEN_DELAY_MS = 3000;

/** Opens the page's single SSE connection. Call it once, at the top of the app. */
export function usePriceStream(): { prices: Prices; status: ConnectionStatus } {
  const [prices, setPrices] = useState<Prices>({});
  const [status, setStatus] = useState<ConnectionStatus>("reconnecting");

  useEffect(() => {
    let source: EventSource;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const open = () => {
      source = new EventSource("/api/stream/prices");
      source.onopen = () => setStatus("connected");
      source.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setPrices((current) => applyPriceEvent(current, data));
      };
      source.onerror = () => {
        if (source.readyState !== EventSource.CLOSED) {
          setStatus("reconnecting");
          return;
        }
        // The browser retries dropped connections, but gives up for good on an HTTP error.
        setStatus("disconnected");
        timer = setTimeout(open, REOPEN_DELAY_MS);
      };
    };

    open();
    return () => {
      clearTimeout(timer);
      source.close();
    };
  }, []);

  return { prices, status };
}
