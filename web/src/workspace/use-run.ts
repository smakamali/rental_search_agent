"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { type Action, type Failure, type RunEvent, type Stage, useSearchClient } from "@/api/client";
import type { Criteria, SearchView } from "@/api/types";
import { ME } from "@/app/queries";
import { countLabel } from "@/lib/format";

interface Run {
  action: Action;
  /** null when nothing is running. */
  stage: Stage | null;
  runId: string | null;
  reconnecting: boolean;
  stopping: boolean;
  failure: Failure | null;
  /** Read out once, when new results arrive. */
  news: string;
}

const IDLE = { stage: null, runId: null, reconnecting: false, stopping: false, failure: null, news: "" };
const firstStage = (action: Action): Stage => (action === "search" ? "prepare" : "rank");

/**
 * One search or re-rank at a time. What is on screen stays until the new result is ready.
 * `current` is false while `view` is a remembered copy that is being read again.
 */
export function useRun(view: SearchView, current: boolean) {
  const client = useSearchClient();
  const queries = useQueryClient();
  const going = useRef<AbortController | null>(null);
  const [run, setRun] = useState<Run>({
    ...IDLE,
    action: view.active_run?.action ?? "search",
    stage: current && view.active_run ? firstStage(view.active_run.action) : null,
  });

  const watch = useCallback(
    async (action: Action, open: (signal: AbortSignal) => AsyncIterable<RunEvent>) => {
      if (going.current) return;
      const leave = (going.current = new AbortController());
      setRun({ ...IDLE, action, stage: firstStage(action) });
      let end: Partial<Run> = { failure: { code: "internal", runId: null } }; // unless the run says otherwise
      try {
        for await (const event of open(leave.signal)) {
          if (leave.signal.aborted) return;
          if (event.type === "started") setRun((now) => ({ ...now, runId: event.runId, reconnecting: false }));
          else if (event.type === "stage") setRun((now) => ({ ...now, stage: event.stage, reconnecting: false }));
          else if (event.type === "reconnecting") setRun((now) => ({ ...now, reconnecting: true }));
          else {
            if (event.type === "failed" && event.failure.code === "signed_out") void queries.invalidateQueries({ queryKey: ME });
            if (event.view) queries.setQueryData(["search", event.view.id], event.view);
            end = event.type === "failed" ? { failure: event.failure } : { news: countLabel(event.view.homes?.length ?? 0, event.view.criteria.listing_type) };
          }
        }
      } catch (error) {
        console.error(error);
      }
      if (leave.signal.aborted) return;
      going.current = null;
      setRun({ ...IDLE, action, ...end });
    },
    [queries],
  );

  const start = useCallback(
    (criteria: Criteria, action: Action) => watch(action, (signal) => client.run(view, criteria, action, signal)),
    [client, view, watch],
  );

  // Next keeps a page that is out of sight, without its effects. Leaving stops following, never the run.
  const tried = useRef(false);
  useEffect(
    () => () => {
      going.current?.abort();
      going.current = null;
      tried.current = false;
      setRun((now) => ({ ...IDLE, action: now.action }));
    },
    [],
  );

  const activeId = view.active_run?.id;
  useEffect(() => {
    if (!current) return;
    if (view.active_run) void watch(view.active_run.action, (signal) => client.follow(view, signal));
    else if (view.needs === "trips" && view.can_rerank && !tried.current) {
      // Trip times are removed after a day. Working them out again fetches no listings.
      tried.current = true;
      void start(view.criteria, "rerank");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a run or a need that is new
  }, [current, activeId, view.needs]);

  // The run went on without us, so its homes may be there once the connection is back.
  const lost = run.failure?.code === "connection_lost";
  useEffect(() => {
    if (!lost) return;
    const look = async () => {
      if (document.visibilityState === "hidden") return;
      try {
        await queries.refetchQueries({ queryKey: ["search", view.id] }, { throwOnError: true });
      } catch {
        return; // still no connection
      }
      setRun((now) => (now.failure?.code === "connection_lost" ? { ...now, failure: null } : now));
    };
    window.addEventListener("online", look);
    document.addEventListener("visibilitychange", look);
    return () => {
      window.removeEventListener("online", look);
      document.removeEventListener("visibilitychange", look);
    };
  }, [lost, queries, view.id]);

  const { runId, stopping } = run;
  const stop = async () => {
    setRun((now) => ({ ...now, stopping: true }));
    try {
      await client.cancel(runId!);
    } catch (error) {
      console.error(error);
      setRun((now) => ({ ...now, stopping: false }));
    }
  };

  return { ...run, start, stop: runId && !stopping ? stop : null };
}
