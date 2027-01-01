import { expect, test } from "@playwright/test";
import { openApp } from "./helpers";

// The only spec that relies on the seeded database, so its file name sorts first.
const DEFAULT_TICKERS = [
  "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX",
];

test("fresh start shows the default watchlist, $10,000 and streaming prices", async ({ page }) => {
  await openApp(page);

  await expect(page.getByTestId("cash-balance")).toContainText("$10,000.00");
  await expect(page.getByTestId("total-value")).toContainText("$10,000.00");

  await expect(page.locator('[data-testid^="watchlist-row-"]')).toHaveCount(DEFAULT_TICKERS.length);
  for (const ticker of DEFAULT_TICKERS) {
    await expect(page.getByTestId(`watchlist-row-${ticker}`)).toBeVisible();
    await expect(page.getByTestId(`watchlist-price-${ticker}`)).toContainText(/\d+\.\d{2}/);
  }

  const price = page.getByTestId("watchlist-price-AAPL");
  const firstPrice = await price.innerText();
  await expect(price).not.toHaveText(firstPrice, { timeout: 15_000 });
});
