"use client";

import { useSyncExternalStore } from "react";

const QUERY = "(min-width: 760px)";

function subscribe(onChange: () => void) {
  const query = matchMedia(QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** For the few things style sheets cannot decide. Matches the `laptop:` breakpoint. */
export const useIsLaptop = () =>
  useSyncExternalStore(
    subscribe,
    () => matchMedia(QUERY).matches,
    () => true,
  );
