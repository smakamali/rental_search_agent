"use client";

import * as React from "react";
import { CheckIcon, ChevronDownIcon } from "lucide-react";
import { cn } from "@/lib/cn";
import { Select as Primitive } from "radix-ui";

export function Select<T extends string>({
  label,
  value,
  onChange,
  options,
  placeholder,
  className,
  ...trigger
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  /** Shown while the value is "". */
  placeholder?: string;
  className?: string;
} & Omit<React.ComponentProps<typeof Primitive.Trigger>, "value" | "onChange">) {
  return (
    <Primitive.Root value={value} onValueChange={(next) => onChange(next as T)}>
      <Primitive.Trigger
        aria-label={label}
        className={cn(
          "flex min-h-11 items-center justify-between gap-2 rounded-control border border-control bg-white px-3 text-base font-medium whitespace-nowrap text-ink hover:bg-hover",
          className,
        )}
        {...trigger}
      >
        <Primitive.Value placeholder={placeholder} />
        <Primitive.Icon asChild>
          <ChevronDownIcon className="size-4 shrink-0" aria-hidden />
        </Primitive.Icon>
      </Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Content
          position="popper"
          sideOffset={4}
          className="z-50 max-h-(--radix-select-content-available-height) min-w-(--radix-select-trigger-width) overflow-auto rounded-control border border-control bg-white p-1 shadow-lg"
        >
          <Primitive.Viewport>
            {options.map((option) => (
              <Primitive.Item
                key={option.value}
                value={option.value}
                className="flex min-h-10 cursor-pointer items-center justify-between gap-4 rounded-small px-2.5 text-base outline-none select-none data-highlighted:bg-hover"
              >
                <Primitive.ItemText>{option.label}</Primitive.ItemText>
                <Primitive.ItemIndicator>
                  <CheckIcon className="size-4" aria-hidden />
                </Primitive.ItemIndicator>
              </Primitive.Item>
            ))}
          </Primitive.Viewport>
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  );
}
