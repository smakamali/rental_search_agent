"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchClient } from "@/api/client";
import type { Criteria, SearchView } from "@/api/types";
import { Button } from "@/components/ui/button";
import { draftProblems, sameCriteria } from "@/lib/draft";

/** Keeps what the form says for the next new search. Nothing to see without an account. */
export function SaveDefaults({ criteria, view }: { criteria: Criteria; view: SearchView }) {
  const { account } = useSearchClient();
  const queries = useQueryClient();
  const save = useMutation({
    mutationFn: (criteria: Criteria) => account!.saveDefaults(criteria),
    onSuccess: (_, defaults) => {
      queries.setQueryData<SearchView | null>(
        ["search", view.id],
        (now) => now && { ...now, defaults, budgets: { ...now.budgets, [defaults.listing_type]: defaults.budget_max } },
      );
      void queries.invalidateQueries({ queryKey: ["account"] });
    },
  });
  if (!account) return null;
  const same = view.defaults !== null && sameCriteria(criteria, view.defaults);
  return (
    <div className="border-t pt-3">
      {same ? (
        <p role="status" className="py-2 text-soft">
          New searches start with this.
        </p>
      ) : (
        <Button
          look="quiet"
          className="-ml-3 px-3"
          disabled={save.isPending || draftProblems(criteria, { complete: false }).length > 0}
          onClick={() => save.mutate(criteria)}
        >
          Save as my defaults
        </Button>
      )}
      {save.isError && (
        <p role="alert" className="text-unmet">
          That did not work. Try again.
        </p>
      )}
    </div>
  );
}
