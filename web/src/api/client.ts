"use client";

import { createContext, useContext } from "react";
import type { Criteria, Home, Region } from "./types";

export interface SearchView {
  id: string;
  title: string;
  /** What the homes shown were searched with. */
  criteria: Criteria;
  /** Criteria that need new listings when they change. The rest only change the ranking. */
  fetch_fields: (keyof Criteria)[];
  /** null before the first search, [] when nothing matched. */
  homes: Home[] | null;
  warnings: string[];
}

export type Stage = "prepare" | "search" | "commute" | "limits" | "rank";
export type FailureCode = "source_unavailable" | "limit_reached";

export type RunEvent =
  | { type: "stage"; stage: Stage }
  | { type: "finished"; view: SearchView }
  | { type: "failed"; code: FailureCode; run_id: string };

/** Everything the screens know about where homes come from. */
export interface SearchClient {
  list(): Promise<{ id: string; title: string }[]>;
  get(id: string): Promise<SearchView | null>;
  run(id: string, criteria: Criteria): AsyncIterable<RunEvent>;
  regions(): Promise<Region[]>;
}

export const SearchClientContext = createContext<SearchClient | null>(null);

export function useSearchClient(): SearchClient {
  const client = useContext(SearchClientContext);
  if (!client) throw new Error("No search client was provided");
  return client;
}
