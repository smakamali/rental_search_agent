import { ExternalLinkIcon } from "lucide-react";
import type { Home, Trip } from "@/api/types";
import { Photo } from "@/components/photo";
import { Button } from "@/components/ui/button";
import { addressParts, ageLabel, factsLine, money } from "@/lib/format";
import { listingUrl } from "@/lib/safe-url";
import { CriteriaList } from "./criteria-list";
import { ScoreBreakdown } from "./score-breakdown";

const BY: Record<string, string> = { transit: "by transit", drive: "by car", walk: "on foot" };

const tripText = (trip: Trip | null) => {
  const time = trip?.duration_min == null ? null : `${Math.round(trip.duration_min)} min`;
  const distance = trip?.distance_km == null ? null : `${trip.distance_km.toFixed(1)} km`;
  return [time, distance].filter(Boolean).join(", ") || "Not available";
};

function Facts({ facts }: { facts: [name: string, value: string | null][] }) {
  return (
    <dl>
      {facts.map(
        ([name, value]) =>
          value && (
            <div key={name} className="flex flex-wrap justify-between gap-x-4 border-b py-1.5 last:border-b-0">
              <dt className="text-soft">{name}</dt>
              <dd className="font-medium">{value}</dd>
            </div>
          ),
      )}
    </dl>
  );
}

/** Everything known about one home. All listing text is shown as plain text. */
export function Details({ home, headingRef }: { home: Home; headingRef?: React.Ref<HTMLHeadingElement> }) {
  const { street, locality } = addressParts(home);
  const url = listingUrl(home.url);
  const trips = Object.entries(home.proximity ?? {}).map(([key, trip]): [string, string] => {
    const [place, mode] = key.split("|");
    return [`${place} ${BY[mode] ?? ""}`.trim(), tripText(trip)];
  });
  const facts: [string, string | null][] = [
    ["Type", home.house_category],
    ["Ownership", home.ownership_category],
    ["Lot size", home.lot_size],
    ["Postal code", home.postal_code],
  ];
  const age = ageLabel(home.listing_age_hours);
  return (
    <div className="grid gap-6">
      <div>
        <Photo home={home} className="aspect-[16/10] w-full" />
        <p className="mt-4 text-price font-extrabold">
          {money(home.price)}
          {home.listing_type === "for_rent" && <span className="text-base font-medium text-soft"> a month</span>}
        </p>
        <h2 ref={headingRef} tabIndex={-1} className="mt-1 text-price text-balance focus-visible:outline-none">
          {street}
        </h2>
        <p className="text-soft">{[locality, factsLine(home)].filter(Boolean).join(". ")}</p>
      </div>
      <section>
        <ScoreBreakdown home={home} />
      </section>
      <CriteriaList home={home} />
      {trips.length > 0 && (
        <section>
          <h3 className="text-lead">Trip times</h3>
          <Facts facts={trips} />
        </section>
      )}
      <section>
        <h3 className="text-lead">From the listing</h3>
        {home.description && <p className="mt-1 max-w-prose break-words whitespace-pre-line">{home.description}</p>}
        <Facts facts={facts} />
        <p className="mt-2 text-small text-soft">
          {home.brokerage_name && <span className="block">Listed by {home.brokerage_name}</span>}
          {age && <span className="block">{age}</span>}
        </p>
        {url && (
          <Button asChild look="plain" className="mt-3">
            <a href={url} target="_blank" rel="noopener noreferrer">
              View original listing
              <ExternalLinkIcon aria-label="(opens in a new tab)" role="img" />
            </a>
          </Button>
        )}
      </section>
    </div>
  );
}
