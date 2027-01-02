"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { MAP_MARGIN } from "@/lib/pins";
import type { Covered, MapProps } from "./home-map";
import { type Point, PinLayer } from "./pin-layer";

/**
 * Pins in the right places on a plain background, for sample homes, tests and when Google's map
 * is not available.
 *
 * Real results must use GoogleMap: their trip times come from Google, whose terms do not allow
 * them beside another map.
 */
export function SimpleMap({ homes, covered, ...pins }: MapProps & { covered: Covered }) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(box.current!);
    return () => observer.disconnect();
  }, []);

  const points = useMemo(() => fit(homes, size, covered), [homes, size, covered]);
  const area = useMemo(() => ({ left: covered.left, top: covered.top, right: size.width, bottom: size.height }), [size, covered]);
  return (
    <div ref={box} className="absolute inset-0 overflow-hidden bg-land">
      {size.width > 0 && <PinLayer homes={homes} points={points} area={area} {...pins} />}
    </div>
  );
}

function fit(homes: MapProps["homes"], size: { width: number; height: number }, covered: Covered): Map<string, Point> {
  const at = homes.flatMap(({ id, latitude, longitude }) =>
    latitude === null || longitude === null ? [] : [{ id, x: longitude * Math.cos((latitude * Math.PI) / 180), y: -latitude }],
  );
  if (!at.length) return new Map();
  const range = (values: number[]) => [Math.min(...values), Math.max(...values)];
  const [x0, x1] = range(at.map((p) => p.x));
  const [y0, y1] = range(at.map((p) => p.y));
  const left = MAP_MARGIN.left + covered.left;
  const top = MAP_MARGIN.top + covered.top;
  const width = Math.max(1, size.width - left - MAP_MARGIN.right);
  const height = Math.max(1, size.height - top - MAP_MARGIN.bottom);
  // A single home, or several at one address, has no extent to fit.
  const scale = Math.min(width / (x1 - x0 || 0.01), height / (y1 - y0 || 0.01));
  return new Map(
    at.map((p) => [
      p.id,
      {
        x: (p.x - (x0 + x1) / 2) * scale + left + width / 2,
        y: (p.y - (y0 + y1) / 2) * scale + top + height / 2,
      },
    ]),
  );
}
