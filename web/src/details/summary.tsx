"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckIcon, LoaderCircleIcon, MinusIcon } from "lucide-react";
import { useId } from "react";
import { type Failure, RequestFailed, useSearchClient } from "@/api/client";
import { Button } from "@/components/ui/button";

/** What to say, and whether asking again can help. */
function trouble(error: Error): { text: string; again: boolean } {
  const { code, scope }: Partial<Failure> = error instanceof RequestFailed ? error.failure : {};
  if (code === "limit_reached" && scope === "app") return { text: "The app has reached today's limit for everyone. Try again tomorrow.", again: false };
  if (code === "limit_reached") return { text: "You have used today's summaries. You can read new ones tomorrow.", again: false };
  if (code === "paused") return { text: "Summaries are paused for now.", again: false };
  if (code === "connection_lost") return { text: "We lost the connection while the summary was written.", again: true };
  return { text: "The summary could not be written.", again: true };
}

const LISTS = [
  { key: "matches", name: "Fits what you asked for", Icon: CheckIcon, color: "text-met" },
  { key: "gaps", name: "Falls short or is not clear", Icon: MinusIcon, color: "text-soft" },
] as const;

/** `version` is the search's: what fits depends on what was asked for. The service keeps a summary that still holds. */
export function AiSummary({ searchId, version, homeId, wanted }: { searchId: string; version: number; homeId: string; wanted: boolean }) {
  const client = useSearchClient();
  const id = useId();
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["summary", searchId, homeId, version],
    queryFn: ({ signal }) => client.summary(searchId, homeId, signal),
    enabled: wanted,
    retry: false, // each try can cost one of the day's summaries
  });
  const failed = error && !isFetching ? trouble(error) : null;
  return (
    <section aria-labelledby={id}>
      <h3 id={id} className="text-lead">
        Summary written by AI
      </h3>
      <div role="status">
        {!data && !failed && (
          <p className="mt-1 flex items-center gap-2 text-soft">
            <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />
            Reading the listing
          </p>
        )}
        {failed && <p className="mt-1 text-soft">{failed.text}</p>}
      </div>
      {failed?.again && (
        <Button look="plain" className="mt-2" onClick={() => void refetch()}>
          Try again
        </Button>
      )}
      {data && (
        <>
          <p className="mt-1 max-w-prose break-words whitespace-pre-line">{data.text}</p>
          {LISTS.map(
            ({ key, name, Icon, color }) =>
              data[key].length > 0 && (
                <ul key={key} aria-label={name} className="mt-2 grid gap-1">
                  {data[key].map((text, i) => (
                    <li key={i} className="flex gap-2">
                      <Icon aria-hidden className={`mt-1 size-4 shrink-0 ${color}`} />
                      <span className="min-w-0 break-words">{text}</span>
                    </li>
                  ))}
                </ul>
              ),
          )}
        </>
      )}
    </section>
  );
}
