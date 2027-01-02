import { act, render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";

/** Google's map, as far as ours leans on it. The real one needs a key and a charge. */
const fake = vi.hoisted(() => {
  const handlers: Record<string, (() => void)[]> = {};
  const div = { value: null as HTMLElement | null };
  const map = {
    fitBounds: vi.fn(),
    panTo: vi.fn(),
    getBounds: () => ({ contains: () => true }),
    getDiv: () => div.value!,
    addListener: (name: string, run: () => void) => {
      (handlers[name] ??= []).push(run);
      return { remove: () => (handlers[name] = handlers[name].filter((h) => h !== run)) };
    },
  };
  return { map, div, overlays: [] as unknown[], emit: (name: string) => handlers[name]?.forEach((run) => run()) };
});
vi.mock("@vis.gl/react-google-maps", () => ({
  APIProvider: ({ children }: { children: React.ReactNode }) => children,
  Map: ({ children }: { children: React.ReactNode }) => children,
  useMap: () => fake.map,
}));

class OverlayView {
  static preventMapHitsAndGesturesFrom() {}
  onAdd = () => {};
  draw = () => {};
  onRemove = () => {};
  constructor() {
    fake.overlays.push(this);
  }
  setMap(map: unknown) {
    if (!map) return this.onRemove();
    this.onAdd();
    this.draw();
  }
  getPanes = () => ({ overlayMouseTarget: fake.div.value! });
  getProjection = () => ({ fromLatLngToDivPixel: ({ lat, lng }: { lat: number; lng: number }) => ({ x: (lng + 123) * 5000, y: (49 - lat) * 5000 }) });
}
class LatLng {
  constructor(public lat: number, public lng: number) {}
}
class LatLngBounds {
  points: { lat: number; lng: number }[] = [];
  extend(point: { lat: number; lng: number }) {
    this.points.push(point);
  }
  isEmpty = () => !this.points.length;
}

class Polyline {
  static all: Polyline[] = [];
  map: unknown;
  constructor(public options: { map: unknown; path: unknown[] }) {
    this.map = options.map;
    Polyline.all.push(this);
  }
  setMap(map: unknown) {
    this.map = map;
  }
}

const { GoogleMap } = await import("./google-map");
const homes = (rentJson as unknown as Home[]).slice(0, 4);
const props = { apiKey: "test", label: "rank", selectedId: null, hotId: null, onSelect: () => {}, onFail: () => {}, covered: { left: 0, top: 0 } } as const;

beforeEach(() => {
  vi.stubGlobal("google", { maps: { OverlayView, LatLng, LatLngBounds, Polyline } });
  fake.div.value = document.body.appendChild(document.createElement("div"));
  fake.map.fitBounds.mockClear();
  fake.overlays.length = 0;
});

test("a key that Google rejects is reported", () => {
  const onFail = vi.fn();
  render(<GoogleMap {...props} homes={homes} onFail={onFail} />);
  act(() => window.gm_authFailure!());
  expect(onFail).toHaveBeenCalledOnce();
});

test("new room around the map refits it, until the user has moved it", () => {
  const { rerender } = render(<GoogleMap {...props} homes={homes} />);
  act(() => fake.emit("idle"));
  fake.map.fitBounds.mockClear();
  rerender(<GoogleMap {...props} homes={homes} covered={{ left: 390, top: 0 }} />);
  expect(fake.map.fitBounds).toHaveBeenCalledOnce();
  act(() => fake.emit("idle"));
  act(() => fake.emit("zoom_changed"));
  rerender(<GoogleMap {...props} homes={homes} covered={{ left: 0, top: 0 }} />);
  expect(fake.map.fitBounds).toHaveBeenCalledOnce();
});

test("the same homes ranked again keep the view, the pins and the focus; other homes refit it", () => {
  const { rerender } = render(<GoogleMap {...props} homes={homes} />);
  act(() => fake.emit("idle"));
  act(() => fake.emit("dragstart"));
  fake.map.fitBounds.mockClear();
  const pin = screen.getByRole("button", { name: /^Number 2,/ });
  act(() => pin.focus());
  rerender(<GoogleMap {...props} homes={homes.toReversed()} />);
  expect(fake.map.fitBounds).not.toHaveBeenCalled();
  expect(fake.overlays).toHaveLength(1);
  expect(pin).toHaveFocus();
  rerender(<GoogleMap {...props} homes={homes.slice(0, 2)} />);
  expect(fake.map.fitBounds).toHaveBeenCalledOnce();
  expect(screen.getAllByRole("button")).toHaveLength(2);
});

test("a single home is not zoomed right into", () => {
  render(<GoogleMap {...props} homes={homes.slice(0, 1)} />);
  const { points } = fake.map.fitBounds.mock.calls[0][0] as LatLngBounds;
  const lats = points.map((p) => p.lat);
  expect(Math.max(...lats) - Math.min(...lats)).toBeGreaterThan(0.004);
});

test("moving the map from the keyboard counts as moving it", () => {
  const { rerender } = render(<GoogleMap {...props} homes={homes} />);
  act(() => fake.emit("idle"));
  fake.map.fitBounds.mockClear();
  fake.div.value!.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
  rerender(<GoogleMap {...props} homes={homes} covered={{ left: 390, top: 0 }} />);
  expect(fake.map.fitBounds).not.toHaveBeenCalled();
});

test("leaving takes the pins away", () => {
  const { unmount } = render(<GoogleMap {...props} homes={homes} />);
  unmount();
  expect(fake.div.value!.childElementCount).toBe(0);
});

test("a route is drawn, and taken away with the home it belongs to", () => {
  Polyline.all.length = 0;
  const part = (mode: "walk" | "transit" | "wait", path: string[]) => ({ mode, path, minutes: 1, line: null, from_stop: null, to_stop: null });
  const route = { minutes: 3, parts: [part("walk", ["_p~iF~ps|U_ulLnnqC"]), part("wait", []), part("transit", ["_p~iF~ps|U_ulLnnqC"])] };
  const { rerender } = render(<GoogleMap {...props} homes={homes} route={route} />);
  expect(Polyline.all.map((line) => line.map)).toEqual([fake.map, fake.map]);
  expect(Polyline.all[0].options.path).toHaveLength(2);
  rerender(<GoogleMap {...props} homes={homes} route={null} />);
  expect(Polyline.all.map((line) => line.map)).toEqual([null, null]);
});
