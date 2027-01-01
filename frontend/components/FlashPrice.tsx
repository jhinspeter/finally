import type { TickerState } from "@/lib/prices";
import { formatMoney } from "@/lib/format";

/** A live price with a background that flashes on each change and then fades. */
export function FlashPrice({ state, testId }: { state?: TickerState; testId?: string }) {
  const flash = state?.flash;
  return (
    <span className="relative inline-block rounded-xs px-1">
      {flash && (
        // The key remounts the element, so consecutive changes restart the animation.
        <span
          key={flash.id}
          aria-hidden
          className={`absolute inset-0 rounded-xs ${
            flash.direction === "up" ? "animate-flash-up" : "animate-flash-down"
          }`}
        />
      )}
      <span data-testid={testId} className="relative">
        {state ? formatMoney(state.update.price) : "–"}
      </span>
    </span>
  );
}
