import { expect, type APIRequestContext, type Page } from "@playwright/test";

export async function openApp(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
}

/** Parses a displayed amount such as "$10,000.00" or "420.10". */
export function parseAmount(text: string): number {
  const match = text.match(/[\d,]+\.\d{2}/);
  if (!match) throw new Error(`No amount in "${text}"`);
  return Number(match[0].replaceAll(",", ""));
}

export async function readMoney(page: Page, testId: string): Promise<number> {
  return parseAmount(await page.getByTestId(testId).innerText());
}

/** Sells the whole position, if there is one, so a test starts without it. */
export async function clearPosition(request: APIRequestContext, ticker: string) {
  const portfolio = await (await request.get("/api/portfolio")).json();
  const position = portfolio.positions.find((p: { ticker: string }) => p.ticker === ticker);
  if (!position) return;
  const response = await request.post("/api/portfolio/trade", {
    data: { ticker, quantity: position.quantity, side: "sell" },
  });
  expect(response.ok()).toBe(true);
}

export async function removeFromWatchlist(request: APIRequestContext, ticker: string) {
  const response = await request.delete(`/api/watchlist/${ticker}`);
  expect([204, 404]).toContain(response.status());
}
