import { cn } from "@/lib/cn";
import type { Stage } from "@/api/client";

const STAGES: { stage: Stage; name: string }[] = [
  { stage: "prepare", name: "Preparing" },
  { stage: "search", name: "Searching listings" },
  { stage: "commute", name: "Working out trips" },
  { stage: "limits", name: "Applying trip limits" },
  { stage: "rank", name: "Ranking" },
];

export function SearchProgress({ stage, action, earlier }: { stage: Stage; action: "search" | "rerank"; earlier: boolean }) {
  const at = STAGES.findIndex((s) => s.stage === stage);
  const searching = action === "search";
  return (
    <div className="rounded-control bg-hover px-3 py-2">
      <p>
        <span className="font-semibold">{STAGES[at].name}</span>
        {earlier && <span className="text-soft"> These are your earlier results.</span>}
      </p>
      <div
        role="progressbar"
        aria-label={searching ? "Searching" : "Updating the ranking"}
        aria-valuetext={STAGES[at].name}
        {...(searching && { "aria-valuemin": 0, "aria-valuemax": STAGES.length, "aria-valuenow": at + 1 })}
        className="mt-1.5 flex gap-1"
      >
        {(searching ? STAGES : STAGES.slice(-1)).map((s, i) => (
          <span key={s.stage} className={cn("h-1.5 flex-1 rounded-full", !searching || i <= at ? "bg-accent" : "bg-white")} />
        ))}
      </div>
    </div>
  );
}
