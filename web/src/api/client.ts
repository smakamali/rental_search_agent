"use client";

import { createContext, useContext } from "react";
import type { SortKey } from "@/lib/sort";
import type { Criteria, Region, Route, SearchSummary, SearchView, Summary } from "./types";

export type { SearchSummary, SearchView };

export type Action = "search" | "rerank";
/** What can be under way for a search. */
export type RunKind = Action | "chat";
/** For the assistant: words, or what was chosen from its question. */
export type ChatMessage = { text: string; questionId?: string } | { selected: string[]; questionId: string };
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
  | "assistant_unavailable"
  | "route_unavailable"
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

/** A request that did not work, for what is asked outside a run. */
export class RequestFailed extends Error {
  constructor(readonly failure: Failure) {
    super(failure.code);
  }
}

export type RunEvent =
  | { type: "started"; runId: string }
  | { type: "stage"; stage: Stage }
  /** The assistant begins something, and is done with it. */
  | { type: "step"; seq: number; label: string }
  | { type: "stepDone"; seq: number; ok: boolean }
  /** More of its answer, or the start of it anew. */
  | { type: "text"; text: string }
  | { type: "textReset" }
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
  /** `fresh` gets new listings even when the criteria are the same. */
  run(view: SearchView, criteria: Criteria, action: Action, signal?: AbortSignal, fresh?: boolean): AsyncIterable<RunEvent>;
  send(view: SearchView, message: ChatMessage, signal?: AbortSignal): AsyncIterable<RunEvent>;
  /** The run in `view.active_run`. */
  follow(view: SearchView, signal?: AbortSignal): AsyncIterable<RunEvent>;
  cancel(runId: string): Promise<void>;
  regions(): Promise<Region[]>;
  /** Written by the model the first time. Throws RequestFailed, as does `route`. */
  summary(searchId: string, listingId: string, signal?: AbortSignal): Promise<Summary>;
  /** `trip` is a key of `Home.proximity`. */
  route(searchId: string, listingId: string, trip: string): Promise<Route>;
  update(id: string, change: { title?: string; saved?: boolean }): Promise<void>;
  remove(id: string): Promise<void>;
  /** null where there is nothing to download. */
  exportUrl(id: string, format: "csv" | "xlsx", sort: SortKey): string | null;
  /** null where there are no accounts. */
  account: {
    saveDefaults(criteria: Criteria): Promise<void>;
    rememberLook(look: { view?: "map" | "scorecard"; pin_label?: "rank" | "price" | "match" }): Promise<void>;
  } | null;
}

export const SearchClientContext = createContext<SearchClient | null>(null);

export function useSearchClient(): SearchClient {
  const client = useContext(SearchClientContext);
  if (!client) throw new Error("No search client was provided");
  return client;
}
