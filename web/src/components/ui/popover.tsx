"use client";

import * as React from "react";
import { cn } from "@/lib/cn";
import { Popover as Primitive } from "radix-ui";

export const Popover = Primitive.Root;
export const PopoverTrigger = Primitive.Trigger;

export function PopoverContent({ className, ...props }: React.ComponentProps<typeof Primitive.Content>) {
  return (
    <Primitive.Portal>
      <Primitive.Content
        align="start"
        sideOffset={6}
        collisionPadding={12}
        className={cn(
          "scroll-quiet z-40 max-h-(--radix-popover-content-available-height) overflow-auto rounded-panel border border-control bg-white p-5 shadow-lg",
          className,
        )}
        {...props}
      />
    </Primitive.Portal>
  );
}
