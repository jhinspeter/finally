import { expect, test } from "@playwright/test";
import { clearPosition, openApp, parseAmount, readMoney } from "./helpers";

const TICKER = "MSFT";
const QUANTITY = 5;

test("buy shares, then sell them all", async ({ page, request }) => {
  await clearPosition(request, TICKER);
  const { cash_balance: startCash } = await (await request.get("/api/portfolio")).json();
  await openApp(page);

  const position = page.getByTestId(`position-row-${TICKER}`);
  await expect.poll(() => readMoney(page, "cash-balance")).toBeCloseTo(startCash, 2);
  await expect(position).toHaveCount(0);

  const priceCell = page.getByTestId(`watchlist-price-${TICKER}`);
  await expect(priceCell).toContainText(/\d+\.\d{2}/);
  const price = parseAmount(await priceCell.innerText());

  await page.getByTestId("trade-ticker").fill(TICKER);
  await page.getByTestId("trade-quantity").fill(String(QUANTITY));
  await page.getByTestId("trade-buy").click();

  await expect(position).toBeVisible();
  await expect(page.getByTestId(`position-quantity-${TICKER}`)).toHaveText(/^5(\.0+)?$/);
  await expect.poll(() => readMoney(page, "cash-balance")).toBeLessThan(startCash);

  // The price moves between reading and trading, by up to a 5% simulator event or so.
  const cashAfterBuy = await readMoney(page, "cash-balance");
  const cost = startCash - cashAfterBuy;
  expect(cost).toBeGreaterThan(price * QUANTITY * 0.9);
  expect(cost).toBeLessThan(price * QUANTITY * 1.1);

  await page.getByTestId("trade-ticker").fill(TICKER);
  await page.getByTestId("trade-quantity").fill(String(QUANTITY));
  await page.getByTestId("trade-sell").click();

  await expect(position).toHaveCount(0);
  await expect.poll(() => readMoney(page, "cash-balance")).toBeGreaterThan(cashAfterBuy);
});
