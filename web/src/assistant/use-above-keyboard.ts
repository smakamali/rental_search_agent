"use client";

import { type CSSProperties, useEffect, useState } from "react";

/** iPhones lay the keyboard over the page. This is the part of the screen it leaves free. */
export function useAboveKeyboard(on: boolean): CSSProperties | undefined {
  const [room, setRoom] = useState<CSSProperties>();
  useEffect(() => {
    const screen = window.visualViewport;
    if (!on || !screen) return;
    const fit = () => setRoom({ top: screen.offsetTop, height: screen.height, bottom: "auto" });
    fit();
    screen.addEventListener("resize", fit);
    screen.addEventListener("scroll", fit);
    return () => {
      screen.removeEventListener("resize", fit);
      screen.removeEventListener("scroll", fit);
    };
  }, [on]);
  return on ? room : undefined;
}
