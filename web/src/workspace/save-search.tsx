"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookmarkIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { useSearchClient } from "@/api/client";
import type { SearchView } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { summarize } from "@/lib/draft";

const LONGEST = 80;

/** Gives a search a name and a place at the top of the list, or takes either away. */
export function SaveSearch({ search }: { search: SearchView }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button look="plain">
          <BookmarkIcon aria-hidden className={search.saved ? "fill-current" : undefined} />
          {search.saved ? (
            "Saved"
          ) : (
            <span>
              Save<span className="max-laptop:hidden"> search</span>
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" aria-label={search.saved ? "Saved search" : "Save search"} className="w-88 max-w-[calc(100vw-1.5rem)]">
        <SaveForm search={search} onDone={() => setOpen(false)} />
      </PopoverContent>
    </Popover>
  );
}

function SaveForm({ search, onDone }: { search: SearchView; onDone: () => void }) {
  const { id, saved } = search;
  const client = useSearchClient();
  const queries = useQueryClient();
  const router = useRouter();
  const field = useId();
  const [name, setName] = useState(() => search.title ?? (search.criteria.cities.length ? summarize(search.criteria).slice(0, LONGEST) : "New search"));
  const [sure, setSure] = useState(false);

  const change = useMutation({
    mutationFn: (change: { title?: string; saved?: boolean }) => client.update(id, change),
    onSuccess: (_, change) => {
      queries.setQueryData<SearchView | null>(["search", id], (view) => view && { ...view, ...change });
      onDone();
    },
  });
  const remove = useMutation({
    mutationFn: () => client.remove(id),
    onSuccess: () => {
      router.replace("/search");
      queries.removeQueries({ queryKey: ["search", id] });
      queries.removeQueries({ queryKey: ["searches"] });
    },
  });
  const busy = change.isPending || remove.isPending;
  const failed = (change.isError || remove.isError) && (
    <p role="alert" className="text-unmet">
      That did not work. Try again.
    </p>
  );

  if (sure) {
    return (
      <div className="grid gap-3">
        <p>Delete this search, its homes and its conversation? This cannot be undone.</p>
        <div className="flex gap-2">
          <Button disabled={busy} onClick={() => remove.mutate()}>
            Delete
          </Button>
          <Button look="plain" autoFocus disabled={busy} onClick={() => setSure(false)}>
            Keep it
          </Button>
        </div>
        {failed}
      </div>
    );
  }
  return (
    <form
      className="grid gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !busy) change.mutate({ title: name.trim(), saved: true });
      }}
    >
      <div>
        <label htmlFor={field} className="font-semibold">
          Name
        </label>
        <input
          id={field}
          value={name}
          maxLength={LONGEST}
          autoComplete="off"
          onChange={(event) => setName(event.target.value)}
          className="mt-1 min-h-11 w-full rounded-control border border-control px-3"
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!name.trim() || busy}>
          {saved ? "Rename" : "Save"}
        </Button>
        {saved && (
          <Button look="plain" disabled={busy} onClick={() => change.mutate({ saved: false })}>
            Remove from saved
          </Button>
        )}
      </div>
      {failed}
      <div className="border-t pt-3">
        <Button look="quiet" className="-ml-3 px-3 text-unmet" disabled={busy} onClick={() => setSure(true)}>
          Delete search
        </Button>
      </div>
    </form>
  );
}
