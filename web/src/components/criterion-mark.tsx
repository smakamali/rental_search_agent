import { cn } from "cn";
import { CheckIcon, EqualApproximatelyIcon, MinusIcon, XIcon } from "lucide-react";
import type { Cell, Tone } from "@/lib/criteria";

const MARKS = {
  met: { Icon: CheckIcon, word: "Met", color: "text-met" },
  close: { Icon: EqualApproximatelyIcon, word: "Close", color: "text-ink" },
  missed: { Icon: XIcon, word: "Not met", color: "text-unmet" },
  unstated: { Icon: MinusIcon, word: "Not stated", color: "text-soft" },
} as const;

export function CriterionMark({ tone }: { tone: Tone }) {
  const { Icon, word, color } = MARKS[tone];
  return <Icon role="img" aria-label={word} strokeWidth={2.5} className={cn("size-4 shrink-0", color)} />;
}

/** The mark with what was found. Misses are coloured too, so they stand out when scanning. */
export function CriterionText({ cell, className }: { cell: Cell; className?: string }) {
  const color = { met: "", close: "", missed: "text-unmet", unstated: "text-soft" }[cell.tone];
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-medium", color, className)}>
      <CriterionMark tone={cell.tone} />
      <span>{cell.text}</span>
    </span>
  );
}
