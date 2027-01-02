import type { Home } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { criterion, criterionCell } from "@/lib/criteria";
import { money, NO_PRICE, sizeLabel } from "@/lib/format";

export const overLimit = (home: Home) => ["partial", "unmet"].includes(criterion(home, "budget")?.status ?? "");

export function MatchCell({ home }: { home: Home }) {
  if (home.match_pct === null) return <span className="text-soft">No score</span>;
  return (
    <span className="flex items-center gap-2 text-lead font-bold">
      <span className="min-w-11">{home.match_pct}%</span>
      <span aria-hidden className="h-2.5 w-10 overflow-hidden rounded-[3px] bg-sea">
        <span className="block h-full bg-accent" style={{ width: `${home.match_pct}%` }} />
      </span>
    </span>
  );
}

export function PriceCell({ home }: { home: Home }) {
  if (home.price === null) return <CriterionText cell={{ tone: "unstated", text: NO_PRICE }} />;
  return (
    <span className="block font-bold whitespace-nowrap">
      {money(home.price)}
      {overLimit(home) && <span className="block text-small font-medium text-unmet">Over your limit</span>}
    </span>
  );
}

export function SizeCell({ home }: { home: Home }) {
  const item = criterion(home, "sqft");
  const size = sizeLabel(home.sqft);
  if (!size) return <CriterionText cell={{ tone: "unstated", text: "Not stated" }} />;
  return item ? <CriterionText cell={{ ...criterionCell(item), text: size }} /> : <span className="font-medium">{size}</span>;
}
