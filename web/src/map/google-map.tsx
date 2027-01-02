"use client";

import { APIProvider, Map as GoogleBaseMap, useMap } from "@vis.gl/react-google-maps";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { MAP_MARGIN } from "@/lib/pins";
import { decode } from "@/lib/polyline";
import type { Covered, MapProps } from "./home-map";
import { type Point, PinLayer } from "./pin-layer";

// Graphite, as an embedded style. Do not add a map ID: Google advises against using both, and
// its own markers would need one. That is why the pins are drawn through an overlay.
const STYLES: google.maps.MapTypeStyle[] = [
  { elementType: "labels.icon", stylers: [{ visibility: "off" }] },
  { elementType: "labels.text.fill", stylers: [{ color: "#5d6268" }] },
  { elementType: "labels.text.stroke", stylers: [{ color: "#ffffff" }] },
  { featureType: "landscape", elementType: "geometry", stylers: [{ color: "#f8f8f8" }] },
  { featureType: "water", elementType: "geometry", stylers: [{ color: "#dfe5ea" }] },
  { featureType: "road", elementType: "geometry", stylers: [{ color: "#e3e4e6" }] },
  { featureType: "transit.line", elementType: "geometry", stylers: [{ color: "#b3b7bc" }] },
  { featureType: "transit.station.airport", elementType: "geometry", stylers: [{ color: "#eceef0" }] },
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "poi.park", elementType: "geometry", stylers: [{ visibility: "on" }, { color: "#e6ece4" }] },
];

/** Keys that move Google's map. */
const MOVES = new Set(["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End"]);

declare global {
  interface Window {
    /** Google calls this when it turns the key down, which it does only after its script has loaded. */
    gm_authFailure?: () => void;
  }
}

export function GoogleMap({ apiKey, onFail, route, ...props }: MapProps & { covered: Covered; apiKey: string; onFail: () => void }) {
  useEffect(() => {
    window.gm_authFailure = onFail; // left in place, as the answer can come after the map has gone
  }, [onFail]);
  return (
    <APIProvider apiKey={apiKey} onError={onFail}>
      <GoogleBaseMap
        className="absolute inset-0"
        defaultCenter={{ lat: 49.25, lng: -123.06 }}
        defaultZoom={11}
        styles={STYLES}
        reuseMaps // each new map is a charge, and the two views would each make one
        disableDefaultUI
        zoomControl
        clickableIcons={false}
        gestureHandling="greedy"
      >
        <Pins {...props} />
        <RouteLine route={route} />
      </GoogleBaseMap>
    </APIProvider>
  );
}

const BLUE = "#1f55d6";

/** Solid where something takes you, dotted where you walk. */
function RouteLine({ route }: { route: MapProps["route"] }) {
  const map = useMap();
  useEffect(() => {
    if (!map || !route) return;
    const dot = { path: 0 /* a circle */, scale: 2.5, fillColor: BLUE, fillOpacity: 1, strokeOpacity: 0 };
    const lines = route.parts.flatMap(({ mode, path }) =>
      path.map(
        (line) =>
          new google.maps.Polyline({
            map,
            path: decode(line),
            clickable: false,
            strokeColor: BLUE,
            strokeWeight: 5,
            ...(mode === "walk" ? { strokeOpacity: 0, icons: [{ icon: dot, offset: "0", repeat: "10px" }] } : { strokeOpacity: 0.85 }),
          }),
      ),
    );
    return () => lines.forEach((line) => line.setMap(null));
  }, [map, route]);
  return null;
}

interface Place {
  id: string;
  lat: number;
  lng: number;
}

const locate = (homes: MapProps["homes"]): Place[] =>
  homes
    .flatMap(({ id, latitude: lat, longitude: lng }) => (lat === null || lng === null ? [] : [{ id, lat, lng }]))
    .sort((a, b) => a.id.localeCompare(b.id));

const samePlaces = (a: Place[], b: Place[]) =>
  a.length === b.length && a.every((place, i) => place.id === b[i].id && place.lat === b[i].lat && place.lng === b[i].lng);

/** Around every home, and about a kilometre across at the least, or one home would fill the map with a single street. */
function around(places: Place[]): google.maps.LatLngBounds {
  const bounds = new google.maps.LatLngBounds();
  const middle = (values: number[]) => (Math.min(...values) + Math.max(...values)) / 2;
  const [lat, lng] = [middle(places.map((p) => p.lat)), middle(places.map((p) => p.lng))];
  bounds.extend({ lat: lat - 0.005, lng: lng - 0.005 });
  bounds.extend({ lat: lat + 0.005, lng: lng + 0.005 });
  for (const place of places) bounds.extend({ lat: place.lat, lng: place.lng });
  return bounds;
}

function Pins({ homes, covered, selectedId, ...pins }: MapProps & { covered: Covered }) {
  const map = useMap();
  const [pane, setPane] = useState<HTMLElement | null>(null);
  const [points, setPoints] = useState<Map<string, Point>>(new Map());
  // Kept while the same homes are only sorted or ranked again, so that the map stays as it is.
  const [places, setPlaces] = useState(() => locate(homes));
  const latest = locate(homes);
  if (!samePlaces(places, latest)) setPlaces(latest);

  useEffect(() => {
    if (!map) return;
    const layer = document.createElement("div");
    const overlay = new google.maps.OverlayView();
    overlay.onAdd = () => {
      overlay.getPanes()!.overlayMouseTarget.append(layer);
      google.maps.OverlayView.preventMapHitsAndGesturesFrom(layer);
      setPane(layer);
    };
    overlay.draw = () => {
      const projection = overlay.getProjection();
      const next = new Map<string, Point>();
      for (const { id, lat, lng } of places) {
        const point = projection.fromLatLngToDivPixel(new google.maps.LatLng(lat, lng));
        if (point) next.set(id, { x: point.x, y: point.y });
      }
      setPoints(next);
    };
    overlay.onRemove = () => layer.remove();
    overlay.setMap(map);
    return () => overlay.setMap(null);
  }, [map, places]);

  // Show every home, until the user moves the map themself.
  const moved = useRef(false);
  const ours = useRef(false); // the map is being moved from here
  useEffect(() => {
    moved.current = false;
  }, [map, places]);
  useEffect(() => {
    if (!map) return;
    const show = () => {
      if (!places.length || moved.current) return;
      ours.current = true;
      map.fitBounds(around(places), { ...MAP_MARGIN, left: MAP_MARGIN.left + covered.left, top: MAP_MARGIN.top + covered.top });
    };
    show();
    const listeners = [
      map.addListener("dragstart", () => (moved.current = true)),
      map.addListener("zoom_changed", () => (moved.current ||= !ours.current)),
      map.addListener("idle", () => (ours.current = false)),
    ];
    const div = map.getDiv();
    const onKey = ({ key }: KeyboardEvent) => (moved.current ||= MOVES.has(key));
    div.addEventListener("keydown", onKey);
    const observer = new ResizeObserver(show);
    observer.observe(div);
    return () => {
      for (const listener of listeners) listener.remove();
      div.removeEventListener("keydown", onKey);
      observer.disconnect();
    };
  }, [map, places, covered]);

  useEffect(() => {
    const at = places.find(({ id }) => id === selectedId);
    if (map && at && map.getBounds()?.contains(at) === false) map.panTo(at);
  }, [map, places, selectedId]);

  return pane && createPortal(<PinLayer homes={homes} points={points} selectedId={selectedId} {...pins} />, pane);
}
