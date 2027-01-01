import { expect, test } from "@playwright/test";
import { openApp, removeFromWatchlist } from "./helpers";

const TICKER = "ORCL";

test("add and remove a watchlist ticker", async ({ page, request }) => {
  await removeFromWatchlist(request, TICKER);
  await openApp(page);
  const row = page.getByTestId(`watchlist-row-${TICKER}`);
  await expect(page.getByTestId("watchlist-row-AAPL")).toBeVisible();
  await expect(row).toHaveCount(0);

  await page.getByTestId("watchlist-add-input").fill(TICKER);
  await page.getByTestId("watchlist-add-button").click();
  await expect(row).toBeVisible();
  await expect(page.getByTestId(`watchlist-price-${TICKER}`)).toContainText(/\d+\.\d{2}/);

  await row.hover();
  await page.getByTestId(`watchlist-remove-${TICKER}`).click();
  await expect(row).toHaveCount(0);

  await page.reload();
  await expect(page.getByTestId("watchlist-row-AAPL")).toBeVisible();
  await expect(row).toHaveCount(0);
});
