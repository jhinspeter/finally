import { expect, test } from "@playwright/test";
import { clearPosition, openApp } from "./helpers";

test("mocked AI chat executes a trade and shows it inline", async ({ page, request }) => {
  await clearPosition(request, "AAPL");
  await openApp(page);

  // Wait for the stored history, so that the counts below are stable.
  const history = await (await request.get("/api/chat")).json();
  const repliesBefore = history.filter((m: { role: string }) => m.role === "assistant").length;
  const replies = page.getByTestId("chat-message-assistant");
  await expect(replies).toHaveCount(repliesBefore);

  await page.getByTestId("chat-input").fill("Please buy some Apple");
  await page.getByTestId("chat-send").click();

  await expect(page.getByTestId("chat-message-user").last()).toContainText("Please buy some Apple");
  await expect(replies).toHaveCount(repliesBefore + 1);
  const reply = replies.last();
  await expect(reply).toContainText("Mock: buying 1 share of AAPL.");

  const action = page.getByTestId("chat-action").last();
  await expect(action).toHaveAttribute("data-status", "executed");
  await expect(action).toContainText("AAPL");

  await expect(page.getByTestId("position-quantity-AAPL")).toHaveText(/^1(\.0+)?$/);
});
