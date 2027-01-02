import type { Home, ListingType } from "@/api/types";

const whole = new Intl.NumberFormat("en-CA", { maximumFractionDigits: 0 });
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export const money = (amount: number) => `$${whole.format(amount)}`;

export const NO_PRICE = "Price not given";

export const formatPrice = (price: number | null, type: ListingType) =>
  price === null ? NO_PRICE : type === "for_rent" ? `${money(price)} a month` : money(price);

/** Short enough for a pin: $2,650, $879K, $1.25M. */
export function formatPinPrice(price: number | null, type: ListingType): string {
  if (price === null) return "–";
  if (type === "for_rent") return money(price);
  const thousands = Math.round(price / 1000);
  return thousands < 1000 ? `$${thousands}K` : `$${Number((thousands / 1000).toFixed(2))}M`;
}

export const priceWord = (type: ListingType) => (type === "for_rent" ? "Rent" : "Price");

export const countLabel = (n: number, type: ListingType) =>
  `${plural(n, "home")} for ${type === "for_rent" ? "rent" : "sale"}`;

export const homesLabel = (n: number) => plural(n, "home");

const day = new Intl.DateTimeFormat("en-CA", { dateStyle: "medium" });
export const dateLabel = (moment: string) => day.format(new Date(moment));

export function addressParts(home: Home): { street: string; locality: string } {
  const [street, ...rest] = home.address.split(",").map((part) => part.trim());
  return { street: street || "Address not given", locality: rest.filter(Boolean).join(", ") };
}

export const sizeLabel = (sqft: number | null) => (sqft === null ? null : `${whole.format(sqft)} sq ft`);

export function factsLine(home: Home): string {
  const beds = home.bedrooms_display
    ? `${home.bedrooms_display} bedrooms`
    : home.bedrooms === 0
      ? "Studio"
      : plural(home.bedrooms, "bedroom");
  const baths = home.bathrooms === null ? null : plural(home.bathrooms, "bath");
  return [beds, baths, sizeLabel(home.sqft)].filter(Boolean).join(", ");
}

export function ageLabel(hours: number | null): string | null {
  if (hours === null) return null;
  const days = Math.floor(hours / 24);
  return days === 0 ? "Listed today" : `Listed ${plural(days, "day")} ago`;
}
