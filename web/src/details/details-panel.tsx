"use client";

import { ArrowLeftIcon, XIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Details, type DetailsProps } from "./details";

/** Beside the results on a laptop, and a page of its own on a phone. */
export function DetailsPanel({
  home,
  onClose,
  ...rest
}: Omit<DetailsProps, "home" | "headingRef"> & { home: DetailsProps["home"] | undefined; onClose: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    // In braces: scrollTo returns a promise in newer browsers, which React would take for a clean-up.
    panel.current?.scrollTo(0, 0);
  }, [home?.id]);
  useEffect(() => {
    // An open menu or dialog takes Escape first, and says so by preventing the default.
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && !event.defaultPrevented && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    // Laid over a space of its own, so that a long listing scrolls instead of stretching the page.
    <div className="laptop:relative laptop:w-[390px] laptop:shrink-0">
    <section
      ref={panel}
      aria-label="Listing details"
      className="scroll-quiet fixed inset-0 z-40 overflow-y-auto bg-white px-4 pb-8 laptop:absolute laptop:rounded-panel laptop:border laptop:pb-6"
    >
      <div className="sticky top-0 z-10 -mx-4 flex bg-white px-2 py-1.5 laptop:justify-end">
        <Button look="quiet" aria-label="Close details" onClick={onClose} className="px-3">
          <ArrowLeftIcon className="laptop:hidden" aria-hidden />
          <span className="laptop:hidden">Back</span>
          <XIcon className="max-laptop:hidden" aria-hidden />
        </Button>
      </div>
      {home ? (
        <Details home={home} headingRef={heading} {...rest} />
      ) : (
        <div className="grid gap-2 py-6">
          <h2 ref={heading} tabIndex={-1} className="text-lead focus-visible:outline-none">
            That home is not in these results.
          </h2>
          <p className="text-soft">It may have been taken down, or the search may have changed since the link was made.</p>
        </div>
      )}
    </section>
    </div>
  );
}
