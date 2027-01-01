import type { ChatMessage, Portfolio, Side, Snapshot, Trade, WatchlistEntry } from "./types";

/** Reads FastAPI's `detail`: a string for business errors, a list for validation errors (422). */
export function errorDetail(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item?.msg).filter((msg) => typeof msg === "string");
    return messages.join("; ") || null;
  }
  return null;
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Can't reach the server. Check that it is running and try again.");
  }
  if (!response.ok) {
    const detail = errorDetail(await response.json().catch(() => null));
    throw new Error(detail ?? `The server returned an error (${response.status}).`);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong.";

export const api = {
  portfolio: () => request<Portfolio>("/portfolio"),
  history: () => request<Snapshot[]>("/portfolio/history"),
  trade: (ticker: string, quantity: number, side: Side) =>
    request<{ trade: Trade; portfolio: Portfolio }>("/portfolio/trade", "POST", {
      ticker,
      quantity,
      side,
    }),
  watchlist: () => request<WatchlistEntry[]>("/watchlist"),
  addTicker: (ticker: string) => request<WatchlistEntry>("/watchlist", "POST", { ticker }),
  removeTicker: (ticker: string) =>
    request<void>(`/watchlist/${encodeURIComponent(ticker)}`, "DELETE"),
  chatHistory: () => request<ChatMessage[]>("/chat"),
  sendChat: (message: string) => request<ChatMessage>("/chat", "POST", { message }),
};
