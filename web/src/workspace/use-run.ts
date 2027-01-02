"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { type Action, type ChatMessage, type Failure, type RunEvent, type RunKind, type Stage, useSearchClient } from "@/api/client";
import type { Criteria, SearchView } from "@/api/types";
import { ME } from "@/app/queries";
import { countLabel } from "@/lib/format";

/** What the assistant is saying and doing now. */
export interface Reply {
  sent: string;
  text: string;
  steps: { seq: number; label: string; state: "doing" | "done" | "failed" }[];
}

interface Run {
  action: RunKind;
  running: boolean;
  /** Only for a search or a ranking under way. */
  stage: Stage | null;
  /** Only while the assistant works. */
  reply: Reply | null;
  runId: string | null;
  reconnecting: boolean;
  stopping: boolean;
  failure: Failure | null;
  /** Read out once, when new results arrive. */
  news: string;
}

const IDLE = { running: false, stage: null, reply: null, runId: null, reconnecting: false, stopping: false, failure: null, news: "" };
/** How a run looks before anything is known about it. */
const begun = (action: RunKind, sent = ""): Partial<Run> => ({
  running: true,
  ...(action === "chat" ? { reply: { sent, text: "", steps: [] } } : { stage: action === "search" ? "prepare" : "rank" }),
});
/** What someone sent, in words. */
const inWords = (message: ChatMessage) => ("text" in message ? message.text : message.selected.join(", "));

function talk(reply: Reply, event: RunEvent): Reply {
  if (event.type === "text") return { ...reply, text: reply.text + event.text };
  if (event.type === "textReset") return { ...reply, text: "" };
  if (event.type === "step") return { ...reply, steps: [...reply.steps, { seq: event.seq, label: event.label, state: "doing" }] };
  if (event.type === "stepDone") {
    return { ...reply, steps: reply.steps.map((step) => (step.seq === event.seq ? { ...step, state: event.ok ? "done" : "failed" } : step)) };
  }
  return reply;
}

/**
 * One search, re-rank or turn of the assistant at a time. What is on screen stays until the new result is ready.
 * `current` is false while `view` is a remembered copy that is being read again.
 */
export function useRun(view: SearchView, current: boolean) {
  const client = useSearchClient();
  const queries = useQueryClient();
  const going = useRef<AbortController | null>(null);
  const [run, setRun] = useState<Run>({
    ...IDLE,
    action: view.active_run?.action ?? "search",
    ...(current && view.active_run && begun(view.active_run.action, view.active_run.message ?? "")),
  });

  const watch = useCallback(
    /** Gives how it ended, or undefined when it was not followed to the end. */
    async (action: RunKind, open: (signal: AbortSignal) => AsyncIterable<RunEvent>, sent?: string) => {
      if (going.current) return;
      const leave = (going.current = new AbortController());
      setRun({ ...IDLE, action, ...begun(action, sent) });
      let last: RunEvent | undefined;
      let end: Partial<Run> = { failure: { code: "internal", runId: null } }; // unless the run says otherwise
      try {
        for await (const event of open(leave.signal)) {
          if (leave.signal.aborted) return;
          last = event;
          if (event.type === "started") setRun((now) => ({ ...now, runId: event.runId, reconnecting: false }));
          else if (event.type === "stage") setRun((now) => ({ ...now, stage: event.stage, reconnecting: false }));
          else if (event.type === "reconnecting") setRun((now) => ({ ...now, reconnecting: true }));
          else if (event.type !== "finished" && event.type !== "failed") {
            setRun((now) => ({ ...now, reconnecting: false, reply: now.reply && talk(now.reply, event) }));
          } else {
            if (event.type === "failed" && event.failure.code === "signed_out") void queries.invalidateQueries({ queryKey: ME });
            if (event.view) queries.setQueryData(["search", event.view.id], event.view);
            if (event.type === "failed") end = { failure: event.failure };
            else if (action === "chat") end = { news: "The assistant has answered." };
            else end = { news: countLabel(event.view.homes?.length ?? 0, event.view.criteria.listing_type) };
          }
        }
      } catch (error) {
        console.error(error);
      }
      if (leave.signal.aborted) return;
      going.current = null;
      setRun({ ...IDLE, action, ...end });
      return last;
    },
    [queries],
  );

  const start = useCallback(
    (criteria: Criteria, action: Action, fresh = false) => watch(action, (signal) => client.run(view, criteria, action, signal, fresh)),
    [client, view, watch],
  );

  /** Gives back the message when it did not become part of the conversation, and null otherwise. */
  const send = useCallback(
    async (message: ChatMessage): Promise<string | null> => {
      if (going.current) return inWords(message);
      const end = await watch("chat", (signal) => client.send(view, message, signal), inWords(message));
      if (end?.type !== "failed") return null;
      return end.failure.runId === null ? inWords(message) : (end.view?.unsent ?? null);
    },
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
    if (view.active_run) void watch(view.active_run.action, (signal) => client.follow(view, signal), view.active_run.message ?? "");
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

  return { ...run, start, send, stop: runId && !stopping ? stop : null };
}
