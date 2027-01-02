"use client";

import { cn } from "@/lib/cn";
import { PencilIcon } from "lucide-react";
import { useRef, useState } from "react";
import type { SearchView } from "@/api/client";
import type { Criteria } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { Segmented } from "@/components/ui/segmented";
import { bedroomsLabel, changeType, citiesLabel, type Draft, draftProblems, editDraft, plannedAction, type Problem, summarize } from "@/lib/draft";
import { priceWord } from "@/lib/format";
import { CityPicker } from "./city-picker";
import { Disclosure } from "./disclosure";
import { moreCount, MoreFields } from "./more-fields";
import { NumberField } from "./number-field";
import { SaveDefaults } from "./save-defaults";

const BEDROOMS = [0, 1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: bedroomsLabel(n) }));

interface SearchFormProps {
  draft: Draft;
  onDraft: (draft: Draft) => void;
  view: SearchView;
  running: boolean;
  onRun: (criteria: Criteria, action: "search" | "rerank") => void;
}

/** A bar across a laptop, and a full screen opened from one line on a phone. */
export function SearchForm({ laptop, ...form }: SearchFormProps & { laptop: boolean }) {
  const [open, setOpen] = useState(false);
  if (laptop) return <Fields {...form} />;
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger className="flex min-h-11 w-full items-center gap-3 rounded-control border border-control bg-white px-3 text-left hover:bg-hover">
        <span className="min-w-0 flex-1 truncate font-medium">
          <span className="sr-only">Change search: </span>
          {summarize(form.draft.criteria)}
        </span>
        <PencilIcon className="size-4 shrink-0" aria-hidden />
      </SheetTrigger>
      <SheetContent title="Search">
        <Fields
          {...form}
          stacked
          onRun={(...run) => {
            setOpen(false);
            form.onRun(...run);
          }}
        />
      </SheetContent>
    </Sheet>
  );
}

function Fields({ draft, onDraft, view, running, onRun, stacked = false }: SearchFormProps & { stacked?: boolean }) {
  const { criteria } = draft;
  const [problems, setProblems] = useState<Problem[]>([]);
  const where = useRef<HTMLButtonElement>(null);
  const leastBedrooms = useRef<HTMLButtonElement>(null);
  const mostBedrooms = useRef<HTMLButtonElement>(null);
  const budget = useRef<HTMLInputElement>(null);
  const leastSize = useRef<HTMLInputElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const edit = (change: Partial<Omit<Criteria, "listing_type">>) => onDraft(editDraft(draft, change));

  const action = plannedAction(criteria, view);
  const count = criteria.cities.length;
  const words = action === "rerank" ? "Update ranking" : count ? `Search ${count} ${count === 1 ? "city" : "cities"}` : "Search";
  // Once told, the messages go as each problem is put right.
  const left = draftProblems(criteria).filter(({ field }) => problems.some((problem) => problem.field === field));

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (action === "none" || running) return;
    const found = draftProblems(criteria);
    setProblems(found);
    if (!found.length) return onRun(criteria, action);
    const field = { cities: where, budget_max: budget, min_bedrooms: leastBedrooms, max_bedrooms: mostBedrooms, min_sqft: leastSize }[found[0].field];
    (field.current ?? more.current)?.focus(); // More may be closed
  }

  return (
    <form
      aria-label="Search"
      onSubmit={submit}
      className={stacked ? "flex min-h-0 flex-1 flex-col" : "flex flex-wrap items-center gap-2 px-6 pb-3"}
    >
      <div className={stacked ? "scroll-quiet grid min-h-0 flex-1 content-start gap-4 overflow-y-auto p-4" : "contents"}>
        <Segmented
          label="Rent or buy"
          value={criteria.listing_type}
          onChange={(type) => onDraft(changeType(draft, type))}
          options={[
            { value: "for_rent", label: "Rent" },
            { value: "for_sale", label: "Buy" },
          ]}
        />
        <Disclosure label="Where" summary={count ? citiesLabel(criteria.cities) : "Choose cities"} inline={stacked} ref={where} className="w-110">
          <CityPicker cities={criteria.cities} onChange={(cities) => edit({ cities })} />
        </Disclosure>
        <NumberField
          key={criteria.listing_type}
          ref={budget}
          label={`${priceWord(criteria.listing_type)} up to`}
          unit="$"
          wide={stacked}
          value={criteria.budget_max}
          onChange={(budget_max) => edit({ budget_max })}
        />
        <Select
          ref={leastBedrooms}
          label="Bedrooms"
          placeholder="Bedrooms"
          value={criteria.min_bedrooms === null ? "" : String(criteria.min_bedrooms)}
          onChange={(value) => edit({ min_bedrooms: Number(value) })}
          options={BEDROOMS}
        />
        <Disclosure label="More" summary={moreCount(criteria) ? `${moreCount(criteria)} set` : undefined} inline={stacked} ref={more} className="w-160">
          <MoreFields criteria={criteria} onEdit={edit} maxBedroomsRef={mostBedrooms} minSizeRef={leastSize} />
          <div className="mt-4">
            <SaveDefaults criteria={criteria} view={view} />
          </div>
        </Disclosure>
      </div>
      <div className={cn(stacked ? "grid gap-2 border-t p-4 empty:hidden" : "contents")}>
        {left.length > 0 && (
          <p role="alert" className={cn("text-unmet", !stacked && "order-last w-full")}>
            {left.map((problem) => problem.message).join(" ")}
          </p>
        )}
        {action !== "none" && (
          <Button type="submit" disabled={running}>
            {words}
          </Button>
        )}
      </div>
    </form>
  );
}
