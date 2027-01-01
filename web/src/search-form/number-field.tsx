"use client";

import { cn } from "@/lib/cn";
import { useId, useState } from "react";

const whole = new Intl.NumberFormat("en-CA", { maximumFractionDigits: 0 });

function parse(text: string): number | null {
  const amount = Math.round(Number(text.replace(/[$,\s]/g, "")));
  return amount > 0 ? amount : null; // not a number is not above 0 either
}

/** A whole number, shown with its commas except while it is being typed. */
export function NumberField({
  label,
  unit,
  value,
  onChange,
  className,
  wide,
}: {
  label: string;
  /** "$" goes before the number and anything else after it. */
  unit?: string;
  value: number | null;
  onChange: (value: number | null) => void;
  className?: string;
  wide?: boolean;
}) {
  const id = useId();
  const [typing, setTyping] = useState<string | null>(null);
  const shown = value === null ? "" : whole.format(value);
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
        type="text"
        inputMode="numeric"
        autoComplete="off"
        value={typing ?? shown}
        onFocus={() => setTyping(shown)}
        onBlur={() => setTyping(null)}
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
