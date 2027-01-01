// Shapes of the backend API (planning/PLAN.md, Sections 6 and 9).

export type Direction = "up" | "down" | "flat";
export type Side = "buy" | "sell";

export interface PriceUpdate {
  ticker: string;
  price: number;
  previous_price: number;
  open_price: number;
  timestamp: number;
  change: number;
  change_percent: number;
  session_change_percent: number;
  direction: Direction;
}

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
}

export interface Portfolio {
  cash_balance: number;
  positions_value: number;
  total_value: number;
  unrealized_pnl: number;
  positions: Position[];
}

export interface Snapshot {
  total_value: number;
  recorded_at: string;
}

export interface Trade {
  id: number;
  ticker: string;
  side: Side;
  quantity: number;
  price: number;
  executed_at: string;
}

export interface WatchlistEntry {
  ticker: string;
  added_at: string;
}

interface ActionResult {
  ticker: string;
  status: "executed" | "failed";
  error?: string | null;
}

export interface TradeAction extends ActionResult {
  side: string; // "buy" or "sell", or anything if the action failed
  quantity: number;
  price?: number | null;
}

export interface WatchlistAction extends ActionResult {
  action: string; // "add" or "remove", or anything if the action failed
}

export interface ChatActions {
  trades?: TradeAction[];
  watchlist_changes?: WatchlistAction[];
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  actions: ChatActions | null;
  created_at: string;
}
