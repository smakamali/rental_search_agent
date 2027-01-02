import { cn } from "@/lib/cn";
import type { Home } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { Price } from "@/components/price";
import { reasons } from "@/lib/criteria";
import { addressParts, factsLine } from "@/lib/format";

export const CARD_WIDTH = 390;

/** Cut into the map's lower-left corner, or raised above it by `lift` pixels. */
export function SelectedCard({ home, hidden, lift, children }: { home: Home; hidden: boolean; lift: number; children: React.ReactNode }) {
  const { street, locality } = addressParts(home);
  return (
    <section
      aria-label="Selected home"
      style={{ width: CARD_WIDTH, bottom: lift - 1, maxHeight: `calc(100% - ${lift}px)` }}
      className={cn(
        "scroll-quiet absolute -left-px z-30 hidden grid-cols-[minmax(0,1fr)] gap-1.5 rounded-tr-panel border-t border-r bg-white pt-4 pr-6 pb-1 overflow-y-auto",
        lift > 0 && "rounded-br-panel border-b pb-4",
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
