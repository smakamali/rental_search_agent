"use client";

import { ExternalLinkIcon } from "lucide-react";
import { useId } from "react";
import type { Home, Route } from "@/api/types";
import { Photo } from "@/components/photo";
import { Price } from "@/components/price";
import { Button } from "@/components/ui/button";
import { addressParts, ageLabel, factsLine } from "@/lib/format";
import { checklist, criterionCell } from "@/lib/criteria";
import { listingUrl } from "@/lib/safe-url";
import { CriteriaList } from "./criteria-list";
import { ScoreBreakdown } from "./score-breakdown";
import { AiSummary } from "./summary";
import { Trips } from "./trips";
import { useLingered } from "./use-lingered";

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

export interface DetailsProps {
  home: Home;
  searchId: string;
  version: number;
  onRoute: (route: Route | null) => void;
  headingRef?: React.Ref<HTMLHeadingElement>;
}

/** Everything known about one home. All listing text is shown as plain text. */
export function Details({ home, searchId, version, onRoute, headingRef }: DetailsProps) {
  const id = useId();
  const { street, locality } = addressParts(home);
  const url = listingUrl(home.url);
  const lingered = useLingered(home.id);
  const unstated = checklist(home).filter((item) => item.group !== "proximity" && criterionCell(item).tone === "unstated");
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
          <Price home={home} />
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
      {unstated.length > 0 && (
        <section aria-labelledby={`${id}-ask`}>
          <h3 id={`${id}-ask`} className="text-lead">
            Worth asking about
          </h3>
          <p className="text-soft">The listing does not say.</p>
          <ul className="mt-1 list-disc pl-5">
            {unstated.map((item) => (
              <li key={item.id}>{item.name}</li>
            ))}
          </ul>
        </section>
      )}
      <Trips key={home.id} home={home} searchId={searchId} wanted={lingered} onRoute={onRoute} />
      <AiSummary searchId={searchId} version={version} homeId={home.id} wanted={lingered} />
      {home.highlights.length > 0 && (
        <section aria-labelledby={`${id}-know`}>
          <h3 id={`${id}-know`} className="text-lead">
            Good to know
          </h3>
          <ul className="mt-1 grid gap-2">
            {home.highlights.map(({ title, body }) => (
              <li key={title}>
                <span className="block font-medium">{title}</span>
                <span className="block break-words text-soft">{body}</span>
              </li>
            ))}
          </ul>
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
