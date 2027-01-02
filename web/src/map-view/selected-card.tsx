import { cn } from "@/lib/cn";
import type { Home } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { Price } from "@/components/price";
import { reasons } from "@/lib/criteria";
import { addressParts, factsLine } from "@/lib/format";

export const CARD_WIDTH = 390;

/** Space between the map's edge and a card that floats over it. */
const INSET = 12;

/** Cut into the map's lower-left corner, or floating `lift` pixels above its lower edge. */
export function SelectedCard({ home, hidden, lift, children }: { home: Home; hidden: boolean; lift: number; children: React.ReactNode }) {
  const { street, locality } = addressParts(home);
  const floats = lift > 0;
  return (
    <section
      aria-label="Selected home"
      style={
        floats
          ? { width: CARD_WIDTH - INSET, bottom: lift, maxHeight: `calc(100% - ${lift + INSET}px)` }
          : { width: CARD_WIDTH, bottom: -1, maxHeight: "100%" }
      }
      className={cn(
        "scroll-quiet absolute z-30 hidden grid-cols-[minmax(0,1fr)] gap-1.5 overflow-y-auto bg-white pt-4",
        floats ? "left-3 rounded-panel border px-6 pb-4" : "-left-px rounded-tr-panel border-t border-r pr-6 pb-1",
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
            <Price home={home} />
          </span>
          <span className="text-soft">{home.match_pct === null ? "No match score" : `${home.match_pct}% match`}</span>
        </p>
        {children}
      </div>
    </section>
  );
}
