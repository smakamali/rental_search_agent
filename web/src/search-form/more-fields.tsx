"use client";

import { useId } from "react";
import type { Criteria } from "@/api/types";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { NumberField } from "./number-field";

const DIRECTIONS = { N: "North", NE: "North-east", E: "East", SE: "South-east", S: "South", SW: "South-west", W: "West", NW: "North-west" };
/** The service reads no more than this. */
const LONGEST = 500;
const ANY = "any";
const numbers = (from: number, to: number, label: (n: number) => string) =>
  Array.from({ length: to - from + 1 }, (_, i) => ({ value: String(from + i), label: label(from + i) }));

export const moreCount = (c: Criteria) =>
  [c.max_bedrooms !== null, c.min_bathrooms !== null, c.min_sqft !== null, c.require_den, c.proximity_preferences.trim(), c.preferred_directions.length, c.qualitative_preferences.trim()].filter(Boolean).length;

export function MoreFields({
  criteria,
  onEdit,
  maxBedroomsRef,
  minSizeRef,
}: {
  criteria: Criteria;
  onEdit: (change: Partial<Omit<Criteria, "listing_type">>) => void;
  maxBedroomsRef: React.Ref<HTMLButtonElement>;
  minSizeRef: React.Ref<HTMLInputElement>;
}) {
  const id = useId();
  const toNumber = (value: string) => (value === ANY ? null : Number(value));
  const area = "mt-1 w-full rounded-control border border-control px-3 py-2";
  return (
    <div className="grid gap-5">
      <div className="grid gap-3 laptop:grid-cols-3">
        <Select
          ref={maxBedroomsRef}
          label="Most bedrooms"
          value={String(criteria.max_bedrooms ?? ANY)}
          onChange={(value) => onEdit({ max_bedrooms: toNumber(value) })}
          options={[{ value: ANY, label: "No bedroom limit" }, ...numbers(0, 6, (n) => (n === 0 ? "Studio only" : `Up to ${n} bedroom${n === 1 ? "" : "s"}`))]}
        />
        <Select
          label="Baths"
          value={String(criteria.min_bathrooms ?? ANY)}
          onChange={(value) => onEdit({ min_bathrooms: toNumber(value) })}
          options={[{ value: ANY, label: "Any baths" }, ...numbers(1, 4, (n) => `${n}+ baths`)]}
        />
        <NumberField ref={minSizeRef} label="Size from" unit="sq ft" value={criteria.min_sqft} onChange={(min_sqft) => onEdit({ min_sqft })} />
      </div>
      <Checkbox label="Must have a den" checked={criteria.require_den} onChange={(require_den) => onEdit({ require_den })} />
      <div>
        <label htmlFor={`${id}-trips`} className="font-semibold">
          Trips
        </label>
        <textarea
          id={`${id}-trips`}
          rows={2}
          maxLength={LONGEST}
          aria-describedby={`${id}-trips-hint`}
          value={criteria.proximity_preferences}
          onChange={(event) => onEdit({ proximity_preferences: event.target.value })}
          className={area}
        />
        <p id={`${id}-trips-hint`} className="text-small text-soft">
          For example: 40 min by transit to Waterfront Station
        </p>
      </div>
      <fieldset>
        <legend className="font-semibold">Facing</legend>
        <div className="grid grid-cols-2 gap-x-4 laptop:grid-cols-4">
          {Object.entries(DIRECTIONS).map(([code, name]) => (
            <Checkbox
              key={code}
              label={name}
              checked={criteria.preferred_directions.includes(code)}
              onChange={(on) =>
                onEdit({ preferred_directions: on ? [...criteria.preferred_directions, code] : criteria.preferred_directions.filter((d) => d !== code) })
              }
            />
          ))}
        </div>
      </fieldset>
      <div>
        <label htmlFor={`${id}-wishes`} className="font-semibold">
          Anything else
        </label>
        <textarea
          id={`${id}-wishes`}
          rows={2}
          maxLength={LONGEST}
          aria-describedby={`${id}-wishes-hint`}
          value={criteria.qualitative_preferences}
          onChange={(event) => onEdit({ qualitative_preferences: event.target.value })}
          className={area}
        />
        <p id={`${id}-wishes-hint`} className="text-small text-soft">
          For example: balcony, pets allowed, quiet street
        </p>
      </div>
    </div>
  );
}
