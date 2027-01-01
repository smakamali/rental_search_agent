"use client";

import { APILoadingStatus, APIProvider, Map as GoogleBaseMap, useApiLoadingStatus, useMap } from "@vis.gl/react-google-maps";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { MAP_MARGIN } from "@/lib/pins";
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
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "poi.park", elementType: "geometry", stylers: [{ visibility: "on" }, { color: "#e6ece4" }] },
];

export function GoogleMap({ apiKey, onFail, ...props }: MapProps & { covered: Covered; apiKey: string; onFail: () => void }) {
  return (
    <APIProvider apiKey={apiKey} onError={onFail}>
      <FailureWatch onFail={onFail} />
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
      </GoogleBaseMap>
    </APIProvider>
  );
}

function FailureWatch({ onFail }: { onFail: () => void }) {
  const status = useApiLoadingStatus();
  const failed = status === APILoadingStatus.FAILED || status === APILoadingStatus.AUTH_FAILURE;
  useEffect(() => {
    if (failed) onFail();
  }, [failed, onFail]);
  return null;
}

function Pins({ homes, covered, selectedId, ...pins }: MapProps & { covered: Covered }) {
  const map = useMap();
  const [pane, setPane] = useState<HTMLElement | null>(null);
  const [points, setPoints] = useState<Map<string, Point>>(new Map());
  const moved = useRef(false);

  useEffect(() => {
    if (!map) return;
    const overlay = new google.maps.OverlayView();
    overlay.onAdd = () => {
      const layer = document.createElement("div");
      overlay.getPanes()!.overlayMouseTarget.append(layer);
      google.maps.OverlayView.preventMapHitsAndGesturesFrom(layer);
      setPane(layer);
    };
    overlay.draw = () => {
      const projection = overlay.getProjection();
      const next = new Map<string, Point>();
      for (const { id, latitude, longitude } of homes) {
        if (latitude === null || longitude === null) continue;
        const point = projection.fromLatLngToDivPixel(new google.maps.LatLng(latitude, longitude));
        if (point) next.set(id, { x: point.x, y: point.y });
      }
      setPoints(next);
    };
    overlay.onRemove = () => setPane((layer) => (layer?.remove(), null));
    overlay.setMap(map);
    return () => overlay.setMap(null);
  }, [map, homes]);

  // Show every home, until the user moves the map themself.
  useEffect(() => {
    if (!map) return;
    const bounds = new google.maps.LatLngBounds();
    for (const { latitude, longitude } of homes) if (latitude !== null && longitude !== null) bounds.extend({ lat: latitude, lng: longitude });
    const show = () => {
      if (bounds.isEmpty() || moved.current) return;
      map.fitBounds(bounds, { ...MAP_MARGIN, left: MAP_MARGIN.left + covered.left, top: MAP_MARGIN.top + covered.top });
    };
    moved.current = false;
    show();
    const drag = map.addListener("dragstart", () => (moved.current = true));
    const observer = new ResizeObserver(show);
    observer.observe(map.getDiv());
    return () => {
      drag.remove();
      observer.disconnect();
    };
  }, [map, homes, covered]);

  useEffect(() => {
    const home = homes.find(({ id }) => id === selectedId);
    if (!map || !home || home.latitude === null || home.longitude === null) return;
    const at = { lat: home.latitude, lng: home.longitude };
    if (map.getBounds()?.contains(at) === false) map.panTo(at);
  }, [map, homes, selectedId]);

  return pane && createPortal(<PinLayer homes={homes} points={points} selectedId={selectedId} {...pins} />, pane);
}
