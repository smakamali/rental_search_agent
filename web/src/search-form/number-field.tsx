"use client";

import { cn } from "@/lib/cn";
import { useEffect, useId, useState } from "react";

const whole = new Intl.NumberFormat("en-CA", { maximumFractionDigits: 0 });

const AMOUNT =
  /^\$?\s*(\d{1,3}(?:[,\s]\d{3})+|\d+)(\.\d{1,2})?\s*(k|thousand|m|million)?\s*(?:(?:\/|a|per)?\s*(?:month|mo)\.?|sq\.?\s*ft\.?|square feet)?$/i;
const TIMES: Record<string, number> = { k: 1e3, thousand: 1e3, m: 1e6, million: 1e6 };

/** Null when empty, and NaN when it is not an amount, so that a slip is never taken to mean "no limit". */
function parse(text: string): number | null {
  if (!text.trim()) return null;
  const [, whole, cents = "", times = ""] = AMOUNT.exec(text.trim()) ?? [];
  const amount = Math.round(Number(whole?.replace(/[,\s]/g, "") + cents) * (TIMES[times.toLowerCase()] ?? 1));
  return amount > 0 ? amount : NaN;
}

/** A whole number, shown with its commas except while it is being typed, or when it cannot be read. */
export function NumberField({
  label,
  unit,
  value,
  onChange,
  className,
  wide,
  ref,
}: {
  label: string;
  /** "$" goes before the number and anything else after it. */
  unit?: string;
  value: number | null;
  onChange: (value: number | null) => void;
  className?: string;
  wide?: boolean;
  ref?: React.Ref<HTMLInputElement>;
}) {
  const id = useId();
  const [typing, setTyping] = useState<string | null>(null);
  const shown = value === null || Number.isNaN(value) ? "" : whole.format(value);
  useEffect(() => {
    if (typing === null && Number.isNaN(value)) onChange(null); // what was typed went when the field was last closed
  });
  const mark = unit && (
    <span aria-hidden className="text-soft">
      {unit}
    </span>
  );
  return (
    <div
      className={cn(
        "flex min-h-11 items-center gap-1.5 rounded-control border border-control bg-white px-3 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-accent",
        className,
      )}
    >
      <label htmlFor={id} className="whitespace-nowrap text-soft">
        {label}
      </label>
      {unit === "$" && mark}
      <input
        id={id}
        ref={ref}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        value={typing ?? shown}
        onFocus={() => setTyping((kept) => kept ?? shown)}
        onBlur={() => setTyping((typed) => (Number.isNaN(value) ? typed : null))}
        onChange={(event) => {
          setTyping(event.target.value);
          onChange(parse(event.target.value));
        }}
        className={cn("min-w-0 flex-1 self-stretch bg-transparent font-medium outline-none", wide ? "w-full" : "w-20")}
      />
      {unit !== "$" && mark}
    </div>
  );
}
