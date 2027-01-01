"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { type FailureCode, type Stage, useSearchClient } from "@/api/client";
import type { Criteria } from "@/api/types";
import { countLabel } from "@/lib/format";

interface Run {
  action: "search" | "rerank";
  stage: Stage | null;
  failure: FailureCode | null;
  /** Read out once, when new results arrive. */
  news: string;
}

/** One search or re-rank at a time. What is on screen stays until the new result is ready. */
export function useRun(id: string) {
  const client = useSearchClient();
  const queries = useQueryClient();
  const busy = useRef(false);
  const [run, setRun] = useState<Run>({ action: "search", stage: null, failure: null, news: "" });

  async function start(criteria: Criteria, action: Run["action"]) {
    if (busy.current) return;
    busy.current = true;
    setRun({ action, stage: action === "search" ? "prepare" : "rank", failure: null, news: "" });
    let end: Partial<Run> = { failure: "source_unavailable" }; // unless the run says otherwise
    try {
      for await (const event of client.run(id, criteria)) {
        if (event.type === "stage") setRun((now) => ({ ...now, stage: event.stage }));
        else if (event.type === "failed") end = { failure: event.code };
        else {
          queries.setQueryData(["search", id], event.view);
          end = { news: countLabel(event.view.homes?.length ?? 0, event.view.criteria.listing_type) };
        }
      }
    } catch (error) {
      console.error(error);
    } finally {
      busy.current = false;
      setRun((now) => ({ ...now, stage: null, ...end }));
    }
  }

  return { ...run, start };
}
