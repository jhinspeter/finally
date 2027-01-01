const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const quantity = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const clock = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

/** Rounds to cents and turns -0 into 0, so a tiny loss never reads "-$0.00". */
const cents = (value: number) => Math.round(value * 100) / 100 + 0;

const plus = (value: number) => (value > 0 ? "+" : "");

export const formatMoney = (value: number) => usd.format(cents(value));

export const formatSignedMoney = (value: number) => plus(cents(value)) + formatMoney(value);

export const formatSignedPercent = (value: number) =>
  `${plus(cents(value))}${cents(value).toFixed(2)}%`;

export const formatQuantity = (value: number) => quantity.format(value);

/** Local time of day for a Unix timestamp in seconds. */
export const formatTime = (seconds: number) => clock.format(seconds * 1000);

/** Text color class for a gain, a loss or no change, as displayed (to the cent). */
export function toneClass(value: number): string {
  const rounded = cents(value);
  if (rounded > 0) return "text-up";
  if (rounded < 0) return "text-down";
  return "text-muted";
}
