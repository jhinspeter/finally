"use client";

import {
  AreaSeries,
  ColorType,
  createChart,
  type DeepPartial,
  type ChartOptions,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import { formatMoney, formatTime } from "@/lib/format";
import type { Point } from "@/lib/prices";

// Canvas cannot read CSS variables; these match the tokens in globals.css.
const COLORS = {
  primary: "#209dd7",
  up: "#1fb592",
  down: "#ec5563",
  muted: "#93a1b1",
  line: "#273240",
  grid: "#1d2733",
};

const BASE_OPTIONS: DeepPartial<ChartOptions> = {
  autoSize: true,
  handleScroll: false,
  handleScale: false,
  layout: {
    background: { type: ColorType.Solid, color: "transparent" },
    textColor: COLORS.muted,
    fontFamily: '"Archivo Variable", system-ui, sans-serif',
    fontSize: 11,
    attributionLogo: false,
  },
  grid: { vertLines: { visible: false }, horzLines: { color: COLORS.grid } },
  rightPriceScale: { borderVisible: false },
  timeScale: {
    borderColor: COLORS.line,
    timeVisible: true,
    secondsVisible: true,
    minBarSpacing: 0.01,
    tickMarkFormatter: (time: UTCTimestamp) => formatTime(time),
  },
  crosshair: {
    vertLine: { labelBackgroundColor: COLORS.line },
    horzLine: { labelBackgroundColor: COLORS.line },
  },
  localization: {
    priceFormatter: formatMoney,
    timeFormatter: (time: UTCTimestamp) => formatTime(time),
  },
};

const SPARKLINE_OPTIONS: DeepPartial<ChartOptions> = {
  ...BASE_OPTIONS,
  grid: { vertLines: { visible: false }, horzLines: { visible: false } },
  rightPriceScale: { visible: false, scaleMargins: { top: 0.1, bottom: 0.1 } },
  timeScale: { visible: false, minBarSpacing: 0.01 },
  crosshair: { vertLine: { visible: false }, horzLine: { visible: false } },
};

interface LineChartProps {
  points: Point[];
  label: string;
  color?: "primary" | "up" | "down";
  sparkline?: boolean;
  /** The library asks for one TradingView logo per page; the main chart shows it. */
  logo?: boolean;
}

/** True if `next` is `previous` with its last point replaced, or with one point added. */
function isIncrement(previous: Point[], next: Point[]): boolean {
  const added = next.length - previous.length;
  const beforeLast = next.length - 2;
  return (
    (added === 0 || added === 1) &&
    beforeLast >= 0 &&
    previous[0] === next[0] &&
    previous[beforeLast] === next[beforeLast]
  );
}

/** A Lightweight Charts area line that always shows all of its points. */
export function LineChart({ points, label, color = "primary", sparkline, logo }: LineChartProps) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi>(null);
  const series = useRef<ISeriesApi<"Area">>(null);
  const drawn = useRef<Point[]>([]);

  useEffect(() => {
    const instance = createChart(container.current!, sparkline ? SPARKLINE_OPTIONS : BASE_OPTIONS);
    chart.current = instance;
    series.current = instance.addSeries(AreaSeries, {
      lineWidth: sparkline ? 1 : 2,
      priceLineVisible: !sparkline,
      lastValueVisible: !sparkline,
      crosshairMarkerVisible: !sparkline,
    });
    if (logo) instance.applyOptions({ layout: { attributionLogo: true } });
    drawn.current = [];
    return () => instance.remove();
  }, [sparkline, logo]);

  useEffect(() => {
    const line = COLORS[color];
    series.current!.applyOptions({
      lineColor: line,
      topColor: `${line}33`,
      bottomColor: `${line}00`,
    });
  }, [color, sparkline, logo]);

  useEffect(() => {
    const data = points as { time: UTCTimestamp; value: number }[];
    if (isIncrement(drawn.current, points)) series.current!.update(data.at(-1)!);
    else series.current!.setData(data);
    drawn.current = points;
    chart.current!.timeScale().fitContent();
  }, [points, sparkline, logo]);

  return <div ref={container} role="img" aria-label={label} className="h-full w-full" />;
}
