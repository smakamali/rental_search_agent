import { cn } from "@/lib/cn";
import type { Home } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { reasons } from "@/lib/criteria";
import { addressParts, factsLine, money } from "@/lib/format";

export const CARD_WIDTH = 390;

/** Cut into the map's lower-left corner. */
export function SelectedCard({ home, hidden, children }: { home: Home; hidden: boolean; children: React.ReactNode }) {
  const { street, locality } = addressParts(home);
  return (
    <section
      aria-label="Selected home"
      style={{ width: CARD_WIDTH }}
      className={cn(
        "scroll-quiet absolute -bottom-px -left-px z-30 hidden grid-cols-[minmax(0,1fr)] gap-1.5 rounded-tr-panel border-t border-r bg-white pt-4 pr-6 pb-1 max-h-full overflow-y-auto",
        !hidden && "laptop:grid",
      )}
    >
      <h2 className="text-title text-balance">
        {home.rank}. {street}
      </h2>
      <p className="text-soft">{[locality, factsLine(home)].filter(Boolean).join(". ")}</p>
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {reasons(home).map((reason) => (
          <li key={reason.text}>
            <CriterionText cell={reason} />
          </li>
        ))}
      </ul>
      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-4">
        <p>
          <span className="block text-price font-extrabold">
            {money(home.price)}
            {home.listing_type === "for_rent" && <span className="text-base font-medium text-soft"> a month</span>}
          </span>
          <span className="text-soft">{home.match_pct === null ? "No match score" : `${home.match_pct}% match`}</span>
        </p>
        {children}
      </div>
    </section>
  );
}
