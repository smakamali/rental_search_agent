/** Scrolls just enough to show something, at once for anyone who asked for less motion. */
export function scrollToShow(element: Element | null | undefined, inline: "nearest" | "start" = "nearest") {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  element?.scrollIntoView({ block: "nearest", inline, behavior: still ? "instant" : "smooth" });
}
