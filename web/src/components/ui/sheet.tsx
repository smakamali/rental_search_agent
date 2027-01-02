"use client";

import * as React from "react";
import { XIcon } from "lucide-react";
import { Dialog as Primitive } from "radix-ui";

export const Sheet = Primitive.Root;
export const SheetTrigger = Primitive.Trigger;

/** A form that takes over the whole phone screen. */
export function SheetContent({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Primitive.Portal>
      <Primitive.Content aria-describedby={undefined} className="fixed inset-0 z-40 flex flex-col bg-white">
        <div className="flex items-center justify-between border-b px-4 py-2">
          <Primitive.Title className="text-lead">{title}</Primitive.Title>
          <Primitive.Close aria-label="Close" className="grid size-11 place-items-center rounded-control hover:bg-hover">
            <XIcon className="size-5" aria-hidden />
          </Primitive.Close>
        </div>
        {children}
      </Primitive.Content>
    </Primitive.Portal>
  );
}
