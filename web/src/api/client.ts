"use client";

import { createContext, useContext } from "react";
import type { Criteria, Region, SearchSummary, SearchView } from "./types";

export type { SearchSummary, SearchView };

export type Action = "search" | "rerank";
export type Stage = "prepare" | "search" | "commute" | "limits" | "rank";
export type FailureCode =
  | "source_unavailable"
  | "limit_reached"
  | "busy"
  | "stale"
  | "paused"
  | "cancelled"
  | "not_started"
  | "worker_lost"
  | "connection_lost"
  | "signed_out"
  | "internal";

export interface Failure {
  code: FailureCode;
  /** null when no run was started. */
  runId: string | null;
  /** For a limit: whose it is, what this would use and what is left today. */
  scope?: "user" | "app";
  needed?: number;
  left?: number;
}

export type RunEvent =
  | { type: "started"; runId: string }
  | { type: "stage"; stage: Stage }
  | { type: "reconnecting" }
  | { type: "finished"; view: SearchView }
  /** Homes may have been saved all the same. The view is null when it could not be read. */
  | { type: "failed"; failure: Failure; view: SearchView | null };

/** Everything the screens know about where homes come from. */
export interface SearchClient {
  list(): Promise<SearchSummary[]>;
  create(): Promise<string>;
  get(id: string): Promise<SearchView | null>;
  /** Ends early, and says nothing more, when `signal` is aborted. The run itself goes on. */
  run(view: SearchView, criteria: Criteria, action: Action, signal?: AbortSignal): AsyncIterable<RunEvent>;
  /** The run in `view.active_run`. */
  follow(view: SearchView, signal?: AbortSignal): AsyncIterable<RunEvent>;
  cancel(runId: string): Promise<void>;
  regions(): Promise<Region[]>;
}

/** Made-up homes in place of the service, chosen when the app is built. */
export const SAMPLES = process.env.NEXT_PUBLIC_DATA === "sample";

export const SearchClientContext = createContext<SearchClient | null>(null);

export function useSearchClient(): SearchClient {
  const client = useContext(SearchClientContext);
  if (!client) throw new Error("No search client was provided");
  return client;
}
