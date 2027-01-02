"use client";

import * as React from "react";
import { CheckIcon } from "lucide-react";
import { Checkbox as Primitive } from "radix-ui";

export function Checkbox({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const id = React.useId();
  return (
    <div className="flex min-h-10 items-center gap-2.5">
      <Primitive.Root
        id={id}
        checked={checked}
        onCheckedChange={(next) => onChange(next === true)}
        className="grid size-6 shrink-0 place-items-center rounded-small border border-control bg-white text-white data-[state=checked]:border-ink data-[state=checked]:bg-ink"
      >
        <Primitive.Indicator>
          <CheckIcon className="size-4" aria-hidden />
        </Primitive.Indicator>
      </Primitive.Root>
      <label htmlFor={id} className="cursor-pointer py-2">
        {label}
      </label>
    </div>
  );
}
