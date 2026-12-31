"""FinAlly Market Data Simulator Demo.

Run with:  uv run --extra dev market_data_demo.py [--duration 60] [--event-probability 0.0005]

Displays a live-updating terminal dashboard of simulated stock prices
using the GBM simulator and Rich library.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections import deque

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from app.market.cache import PriceCache
from app.market.seed_prices import SEED_PRICES
from app.market.simulator import DEFAULT_EVENT_PROBABILITY, SimulatorDataSource

# Sparkline characters, low to high
SPARK_CHARS = "▁▂▃▄▅▆▇█"

# Ordered ticker list matching the default watchlist
TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]

DEFAULT_DURATION = 60.0  # seconds
HISTORY_LENGTH = 40  # sparkline points kept per ticker


# Color and arrow for the latest tick
DIRECTION_STYLES = {
    "up": ("green", "▲"),
    "down": ("red", "▼"),
    "flat": ("bright_black", "─"),
}


def change_color(change: float) -> str:
    """Color for a gain, a loss or no change."""
    if change > 0:
        return "green"
    if change < 0:
        return "red"
    return "bright_black"


def sparkline(values: list[float]) -> str:
    """Render a sequence of values as a unicode sparkline."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    spread = hi - lo
    if spread == 0:
        return SPARK_CHARS[3] * len(values)
    n = len(SPARK_CHARS) - 1
    return "".join(SPARK_CHARS[int((v - lo) / spread * n)] for v in values)


def format_price(price: float) -> str:
    """Format a price with comma separator."""
    if price >= 1000:
        return f"{price:,.2f}"
    return f"{price:.2f}"


def build_table(cache: PriceCache, history: dict[str, deque], spark_width: int) -> Table:
    """Build the price table. The sparkline shows the latest `spark_width` prices."""
    table = Table(
        box=None,
        expand=True,
        header_style="bold bright_white",
        padding=(0, 1),
    )
    table.add_column("Ticker", style="bold bright_white", width=6)
    table.add_column("Price", justify="right", width=9)
    table.add_column("Tick", justify="right", width=7)
    table.add_column("", width=1)  # arrow
    table.add_column("Chg %", justify="right", width=7)  # since session open
    table.add_column("Sparkline", no_wrap=True, ratio=1)

    for ticker in TICKERS:
        update = cache.get(ticker)
        if update is None:
            table.add_row(ticker, "---", "---", "", "---", "")
            continue

        color, arrow = DIRECTION_STYLES[update.direction]
        session = update.session_change_percent
        table.add_row(
            ticker,
            f"[{color}]${format_price(update.price)}[/]",
            f"[{color}]{update.change:+.2f}[/]",
            f"[{color}]{arrow}[/]",
            f"[{change_color(session)}]{session:+.2f}%[/]",
            f"[bright_cyan]{sparkline(list(history[ticker])[-spark_width:])}[/]",
        )

    return table


def build_event_log(events: deque) -> Panel:
    """Build the event log panel."""
    if events:
        text = Text("\n").join(Text.from_markup(evt) for evt in events)
    else:
        text = Text("Watching for sudden moves (>1% in one tick)...", style="bright_black italic")
    return Panel(
        text,
        title="[bold bright_yellow]Recent Events[/]",
        border_style="bright_black",
    )


def build_dashboard(
    cache: PriceCache,
    history: dict[str, deque],
    events: deque,
    start_time: float,
    duration: float,
    width: int,
) -> Layout:
    """Build the full dashboard layout."""
    elapsed = time.time() - start_time
    remaining = max(0, duration - elapsed)

    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body", size=len(TICKERS) + 3),  # rows + heading + borders
        Layout(name="footer", minimum_size=3),
    )

    # Header
    header_text = Text.assemble(
        ("  FinAlly ", "bold bright_yellow"),
        ("Market Simulator", "bold bright_white"),
        ("  |  ", "bright_black"),
        (f"{elapsed:.0f}s elapsed", "bright_cyan"),
        ("  |  ", "bright_black"),
        (f"{remaining:.0f}s left", "bright_cyan"),
        ("  |  ", "bright_black"),
        ("Ctrl+C to exit", "bright_black italic"),
    )
    layout["header"].update(Panel(header_text, border_style="bright_yellow"))

    # Body: price table
    layout["body"].update(
        Panel(
            build_table(cache, history, spark_width=max(1, width - 47)),
            title="[bold bright_white]Live Prices[/]",
            border_style="bright_black",
        )
    )

    # Footer: event log
    layout["footer"].update(build_event_log(events))

    return layout


def print_summary(cache: PriceCache) -> None:
    """Print final summary comparing to seed prices."""
    console = Console()
    console.print()
    console.print("[bold bright_yellow]  FinAlly[/] [bold]Session Summary[/]")
    console.print()

    table = Table(border_style="bright_black", header_style="bold bright_white", expand=False)
    table.add_column("Ticker", style="bold bright_white", width=8)
    table.add_column("Seed Price", justify="right", width=12)
    table.add_column("Final Price", justify="right", width=12)
    table.add_column("Session Change", justify="right", width=14)

    for ticker in TICKERS:
        seed = SEED_PRICES.get(ticker, 0)
        update = cache.get(ticker)
        if update is None:
            continue
        final = update.price
        session_change = ((final - seed) / seed) * 100 if seed else 0

        color = change_color(session_change)
        table.add_row(
            ticker,
            f"${format_price(seed)}",
            f"[{color}]${format_price(final)}[/]",
            f"[{color}]{session_change:+.2f}%[/]",
        )

    console.print(table)
    console.print()


async def run(duration: float, event_probability: float) -> None:
    """Main demo loop."""
    cache = PriceCache()
    source = SimulatorDataSource(cache, event_probability=event_probability)

    # Per-ticker price history for sparklines
    history: dict[str, deque] = {t: deque(maxlen=HISTORY_LENGTH) for t in TICKERS}

    # Recent event log
    events: deque = deque(maxlen=12)

    console = Console()

    await source.start(TICKERS)
    start_time = time.time()

    # Seed initial history points
    for ticker in TICKERS:
        update = cache.get(ticker)
        if update:
            history[ticker].append(update.price)

    try:
        with Live(
            build_dashboard(cache, history, events, start_time, duration, console.width),
            console=console,
            refresh_per_second=4,
            screen=True,
        ) as live:
            last_version = cache.version
            while time.time() - start_time < duration:
                await asyncio.sleep(0.25)

                # Check for updates
                if cache.version == last_version:
                    continue
                last_version = cache.version

                # Record history & detect events
                for ticker in TICKERS:
                    update = cache.get(ticker)
                    if update is None:
                        continue
                    history[ticker].append(update.price)

                    # Log notable moves
                    if abs(update.change_percent) > 1.0:
                        color, arrow = DIRECTION_STYLES[update.direction]
                        timestamp = time.strftime("%H:%M:%S")
                        events.appendleft(
                            f"[bright_black]{timestamp}[/]  "
                            f"[bold {color}]{arrow} {ticker}[/]  "
                            f"[{color}]{update.change_percent:+.2f}%[/]  "
                            f"${format_price(update.price)}"
                        )

                live.update(
                    build_dashboard(cache, history, events, start_time, duration, console.width)
                )

    except asyncio.CancelledError:
        pass  # Ctrl+C: asyncio.run() cancels this task; still print the summary
    finally:
        await source.stop()

    print_summary(cache)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live terminal demo of the market simulator.")
    parser.add_argument(
        "--duration",
        type=float,
        default=DEFAULT_DURATION,
        help="seconds to run (default: %(default)s)",
    )
    parser.add_argument(
        "--event-probability",
        type=float,
        default=DEFAULT_EVENT_PROBABILITY,
        help="chance of a sudden 2-5%% move, per ticker per tick (default: %(default)s); "
        "raise it, e.g. to 0.02, to see more of them",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(run(args.duration, args.event_probability))
