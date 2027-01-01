"use client";

import { cn } from "@/lib/cn";
import { RadioGroup as Primitive } from "radix-ui";

/** One choice out of a few, always with something chosen. Arrow keys choose, as for any radio buttons. */
export function Segmented<T extends string>({
  label,
  value,
  onChange,
  options,
  className,
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  className?: string;
}) {
  return (
    <Primitive.Root
      aria-label={label}
      orientation="horizontal"
      value={value}
      onValueChange={(next) => onChange(next as T)}
      className={cn("inline-flex max-w-full flex-wrap rounded-control border border-control bg-white p-[3px]", className)}
    >
      {options.map((option) => (
        <Primitive.Item
          key={option.value}
          value={option.value}
          className="min-h-9 flex-1 rounded-[7px] px-3 text-base font-semibold whitespace-nowrap text-ink hover:bg-hover data-[state=checked]:bg-ink data-[state=checked]:text-white"
        >
          {option.label}
        </Primitive.Item>
      ))}
    </Primitive.Root>
  );
}
