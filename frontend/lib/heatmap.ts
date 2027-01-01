import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import type { Position } from "./types";

export interface Tile {
  position: Position;
  x: number;
  y: number;
  width: number;
  height: number;
}

/** P&L % at which a tile reaches full color. */
export const FULL_COLOR_PERCENT = 2;

interface Node {
  position?: Position;
  children?: Node[];
}

export function layoutTiles(positions: Position[], width: number, height: number): Tile[] {
  if (width <= 0 || height <= 0 || positions.length === 0) return [];
  const root = hierarchy<Node>({ children: positions.map((position) => ({ position })) })
    .sum((node) => node.position?.market_value ?? 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  return treemap<Node>()
    .tile(treemapSquarify)
    .size([width, height])
    .paddingInner(2)(root)
    .leaves()
    .map((leaf) => ({
      position: leaf.data.position!,
      x: leaf.x0,
      y: leaf.y0,
      width: leaf.x1 - leaf.x0,
      height: leaf.y1 - leaf.y0,
    }));
}

/**
 * Diverging color: gray at 0%, green for a gain and red for a loss. Small moves start at a
 * visible tint, since most simulated positions are within a few tenths of a percent.
 */
export function tileColor(pnlPercent: number): string {
  const size = Math.abs(pnlPercent);
  const strength = size < 0.005 ? 0 : 35 + 65 * Math.min(size / FULL_COLOR_PERCENT, 1);
  const pole = pnlPercent >= 0 ? "var(--color-heat-up)" : "var(--color-heat-down)";
  return `color-mix(in oklab, ${pole} ${strength.toFixed(0)}%, var(--color-heat-flat))`;
}
