"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { type Failure, RequestFailed, useSearchClient } from "@/api/client";
import type { Home, Route, Trip } from "@/api/types";
import { Button } from "@/components/ui/button";

const BY: Record<string, string> = { transit: "by transit", drive: "by car", walk: "on foot" };
const TEN_MINUTES = 600_000;

const tripText = (trip: Trip | null) => {
  const time = trip?.duration_min == null ? null : `${Math.round(trip.duration_min)} min`;
  const distance = trip?.distance_km == null ? null : `${trip.distance_km.toFixed(1)} km`;
  return [time, distance].filter(Boolean).join(", ") || "Not available";
};

function steps(route: Route): string {
  const named = route.parts
    .filter((part) => part.minutes > 0)
    .map(({ mode, minutes, line }) => `${minutes} min ${mode === "transit" ? (line ?? "by transit") : mode}`);
  return `Leaving now: ${named.join(", ") || "less than a minute"}.`;
}

function trouble(error: Error): string {
  const { code, scope }: Partial<Failure> = error instanceof RequestFailed ? error.failure : {};
  if (code === "limit_reached" && scope === "app") return "The app has reached today's limit for everyone. Try again tomorrow.";
  if (code === "limit_reached") return "You have looked at as many routes as today allows. Trip times still show.";
  if (code === "paused") return "Routes are paused for now.";
  return "We could not get this route.";
}

interface TripsProps {
  home: Home;
  searchId: string;
  /** Someone has stayed with this home, so the first route is worth getting. */
  wanted: boolean;
  /** The route to draw. */
  onRoute: (route: Route | null) => void;
}

/** Use a key for each home, as what was pressed belongs to one. */
export function Trips({ home, searchId, wanted, onRoute }: TripsProps) {
  const client = useSearchClient();
  const trips = Object.entries(home.proximity ?? {});
  const [asked, setAsked] = useState<string | null>(null);
  const shown = asked ?? trips.find(([, trip]) => trip?.duration_min != null)?.[0] ?? null;
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["route", searchId, home.id, shown],
    queryFn: () => client.route(searchId, home.id, shown!),
    enabled: shown !== null && (wanted || asked !== null),
    retry: false,
    staleTime: TEN_MINUTES, // it says when to leave
    gcTime: TEN_MINUTES,
  });
  useEffect(() => {
    onRoute(data ?? null);
    return () => onRoute(null);
  }, [data, onRoute]);

  if (!trips.length) return null;
  return (
    <section>
      <h3 className="text-lead">Trip times</h3>
      <ul>
        {trips.map(([key, trip]) => {
          const [place, mode] = key.split("|");
          const name = `${place} ${BY[mode] ?? ""}`.trim();
          const open = key === shown;
          const canShow = trip?.duration_min != null && (!open || (error !== null && !isFetching));
          return (
            <li key={key} className="border-b py-1.5 last:border-b-0">
              <div className="flex flex-wrap justify-between gap-x-4">
                <span className="text-soft">{name}</span>
                <span className="font-medium">{tripText(trip)}</span>
              </div>
              {open && (
                <p role="status" className="text-small text-soft">
                  {data ? steps(data) : isFetching ? "Getting the route" : error ? trouble(error) : ""}
                </p>
              )}
              {canShow && (
                <Button look="quiet" aria-label={`Show route to ${name}`} className="-ml-3 px-3 text-small" onClick={() => (open ? void refetch() : setAsked(key))}>
                  Show route
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
