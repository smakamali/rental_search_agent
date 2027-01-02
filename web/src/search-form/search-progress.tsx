import type { Action, Stage } from "@/api/client";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/cn";

const STAGES: { stage: Stage; name: string }[] = [
  { stage: "prepare", name: "Preparing" },
  { stage: "search", name: "Searching listings" },
  { stage: "commute", name: "Working out trips" },
  { stage: "limits", name: "Applying trip limits" },
  { stage: "rank", name: "Ranking" },
];

interface SearchProgressProps {
  stage: Stage;
  action: Action;
  reconnecting: boolean;
  /** Whether homes from before are on screen. */
  earlier: boolean;
  stopping: boolean;
  /** null when there is nothing to stop. */
  onStop: (() => void) | null;
}

export function SearchProgress({ stage, action, reconnecting, earlier, stopping, onStop }: SearchProgressProps) {
  const at = STAGES.findIndex((s) => s.stage === stage);
  const searching = action === "search";
  const now = reconnecting ? "Reconnecting" : STAGES[at].name;
  return (
    <div className="rounded-control bg-hover px-3 py-2">
      <div className="flex items-center justify-between gap-4">
        <p>
          <span className="font-semibold">{now}</span>
          {earlier && <span className="text-soft"> These are your earlier results.</span>}
        </p>
        {searching && onStop && (
          <Button look="plain" onClick={onStop}>
            Stop
          </Button>
        )}
      </div>
      {stopping && (
        <p role="status" className="text-soft">
          Stopping. If the search has already started, it still counts.
        </p>
      )}
      <div
        role="progressbar"
        aria-label={searching ? "Searching" : "Updating the ranking"}
        aria-valuetext={now}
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
