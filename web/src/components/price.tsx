import type { Home } from "@/api/types";
import { money, NO_PRICE } from "@/lib/format";

/** The price in large type, with its period beside it. */
export function Price({ home }: { home: Home }) {
  if (home.price === null) return NO_PRICE;
  return (
    <>
      {money(home.price)}
      {home.listing_type === "for_rent" && <span className="text-base font-medium text-soft"> a month</span>}
    </>
  );
}
