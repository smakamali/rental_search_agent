import * as React from "react";
import { cn } from "@/lib/cn";
import { Slot } from "radix-ui";

const base =
  "inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-control px-4 text-base font-semibold whitespace-nowrap disabled:cursor-default disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0";
const looks = {
  main: "bg-ink text-white hover:bg-ink-hover",
  plain: "border border-control bg-white text-ink hover:bg-hover",
  quiet: "text-ink hover:bg-hover",
};

export function Button({
  className,
  look = "main",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> & { look?: keyof typeof looks; asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "button";
  return <Comp type={asChild ? undefined : "button"} className={cn(base, looks[look], className)} {...props} />;
}
