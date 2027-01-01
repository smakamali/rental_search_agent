"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDownIcon } from "lucide-react";
import { useId, useState } from "react";
import { useSearchClient } from "@/api/client";
import type { Region } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { cityName } from "@/lib/draft";

type City = Region["cities"][number];

/** The City and the District of North Vancouver are one search, so they are one choice. */
export function eachSearchedOnce(cities: City[]): City[] {
  const byLocation = Map.groupBy(cities, (city) => city.search_location);
  return [...byLocation.values()].map(([city, ...same]) => (same.length ? { ...city, label: cityName(city.search_location) } : city));
}

/** Cities are always chosen by name, because each one is a search of its own. */
export function CityPicker({ cities, onChange }: { cities: string[]; onChange: (cities: string[]) => void }) {
  const client = useSearchClient();
  const { data: regions = [] } = useQuery({
    queryKey: ["regions"],
    queryFn: async () => (await client.regions()).map((region) => ({ ...region, cities: eachSearchedOnce(region.cities) })),
  });
  const [openRegion, setOpenRegion] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const id = useId();

  const known = eachSearchedOnce(regions.flatMap((region) => region.cities));
  const others = cities.filter((city) => known.length > 0 && !known.some((k) => k.search_location === city));
  const add = (more: string[]) => onChange([...new Set([...cities, ...more])]);
  const remove = (gone: string[]) => onChange(cities.filter((city) => !gone.includes(city)));

  function addTyped() {
    const name = typed.trim();
    if (!name) return;
    const match = known.find(({ label, search_location }) => [label, search_location].some((text) => text.toLowerCase() === name.toLowerCase()));
    if (!match && !/^[^,]+,\s*[^,]+$/.test(name)) return setHint(`Add the province too, such as ${name}, BC.`);
    add([match?.search_location ?? name.replace(/\s*,\s*/, ", ")]);
    setTyped("");
    setHint(null);
  }

  return (
    <div className="grid gap-4">
      <div>
        <label htmlFor={id} className="font-semibold">
          Add a city
        </label>
        <div className="mt-1 flex gap-2">
          <input
            id={id}
            list={`${id}-known`}
            value={typed}
            autoComplete="off"
            aria-describedby={hint ? `${id}-hint` : undefined}
            onChange={(event) => setTyped(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter") return;
              event.preventDefault(); // it would start the search
              addTyped();
            }}
            className="min-h-11 min-w-0 flex-1 rounded-control border border-control px-3"
          />
          <datalist id={`${id}-known`}>
            {known.map(({ search_location }) => (
              <option key={search_location} value={search_location} />
            ))}
          </datalist>
          <Button look="plain" onClick={addTyped}>
            Add
          </Button>
        </div>
        <p id={`${id}-hint`} role="status" className="text-small text-unmet">
          {hint}
        </p>
      </div>

      {others.length > 0 && (
        <fieldset>
          <legend className="font-semibold">Added</legend>
          {others.map((city) => (
            <Checkbox key={city} label={city} checked onChange={() => remove([city])} />
          ))}
        </fieldset>
      )}

      <div>
        <p className="font-semibold">Or choose an area, then its cities</p>
        <ul className="mt-1 border-t">
          {regions.map((region) => {
            const all = region.cities.map((city) => city.search_location);
            const chosen = all.filter((city) => cities.includes(city)).length;
            const open = region.name === openRegion;
            return (
              <li key={region.name} className="border-b">
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => {
                    setOpenRegion(open ? null : region.name);
                    // Picking an area with nowhere chosen yet means all of it. Otherwise only look.
                    if (!open && !cities.length) add(all);
                  }}
                  className="flex min-h-11 w-full items-center gap-3 px-1 text-left font-medium hover:bg-hover"
                >
                  <span className="flex-1">{region.name}</span>
                  <span className="text-small font-normal text-soft">{chosen > 0 && `${chosen} of ${all.length}`}</span>
                  <ChevronDownIcon className={open ? "size-4 rotate-180" : "size-4"} aria-hidden />
                </button>
                {open && (
                  <fieldset className="px-1 pb-3">
                    <legend className="sr-only">Cities in {region.name}</legend>
                    <div className="flex gap-2">
                      <Button look="quiet" onClick={() => add(all)}>
                        Choose all
                      </Button>
                      <Button look="quiet" onClick={() => remove(all)}>
                        Clear
                      </Button>
                    </div>
                    <div className="grid grid-cols-[repeat(auto-fill,minmax(min(11rem,100%),1fr))] gap-x-4">
                      {region.cities.map(({ label, search_location }) => (
                        <Checkbox
                          key={search_location}
                          label={label}
                          checked={cities.includes(search_location)}
                          onChange={(on) => (on ? add([search_location]) : remove([search_location]))}
                        />
                      ))}
                    </div>
                  </fieldset>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
