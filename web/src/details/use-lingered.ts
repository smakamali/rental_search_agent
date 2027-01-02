"use client";

import { useEffect, useState } from "react";

const LONG_ENOUGH = 1000;

/** Whether someone has stayed with this home, and is not only passing it on the way to another. */
export function useLingered(id: string): boolean {
  const [stayed, setStayed] = useState<string | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setStayed(id), LONG_ENOUGH);
    return () => clearTimeout(timer);
  }, [id]);
  return stayed === id;
}
