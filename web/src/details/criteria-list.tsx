import type { ChecklistItem, Home } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { checklist, criterionCell } from "@/lib/criteria";

const LIMIT_WORDS: Record<string, string> = { "≤": "up to", "≥": "at least" };

function withLimit(item: ChecklistItem) {
  const cell = criterionCell(item);
  const word = LIMIT_WORDS[item.comparator ?? ""];
  return word && item.required ? { ...cell, text: `${cell.text}, ${word} ${item.required}` } : cell;
}

/** Each thing the user asked for, what the listing says, and the limit it was held to. */
export function CriteriaList({ home }: { home: Home }) {
  const items = checklist(home);
  if (!items.length) return null;
  const met = items.filter((item) => item.status === "met").length;
  return (
    <section>
      <h3 className="text-lead">
        Meets {met} of {items.length} things you asked for
      </h3>
      <dl className="mt-1">
        {items.map((item) => (
          <div key={item.id} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b py-1.5 last:border-b-0">
            <dt className="text-soft">{item.name}</dt>
            <dd>
              <CriterionText cell={withLimit(item)} />
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
