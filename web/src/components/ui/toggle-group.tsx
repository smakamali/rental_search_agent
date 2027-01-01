"use client";

import * as React from "react";
import { cn } from "cn";
import { ToggleGroup as Primitive } from "radix-ui";

/** One choice out of a few, always with something chosen. */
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
      type="single"
      aria-label={label}
      value={value}
      onValueChange={(next) => next && onChange(next as T)}
      className={cn("inline-flex rounded-control border border-control bg-white p-[3px]", className)}
    >
      {options.map((option) => (
        <Primitive.Item
          key={option.value}
          value={option.value}
          className="min-h-9 flex-1 rounded-[7px] px-3 text-base font-semibold whitespace-nowrap text-ink hover:bg-hover data-[state=on]:bg-ink data-[state=on]:text-white"
        >
          {option.label}
        </Primitive.Item>
      ))}
    </Primitive.Root>
  );
}
