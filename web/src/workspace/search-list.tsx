"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRightIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useSearchClient } from "@/api/client";
import { ServiceError } from "@/api/request";
import type { SearchSummary } from "@/api/types";
import { ME } from "@/app/queries";
import { Button } from "@/components/ui/button";
import { summarize } from "@/lib/draft";
import { dateLabel, homesLabel } from "@/lib/format";

export function NewSearch() {
  const client = useSearchClient();
  const queries = useQueryClient();
  const router = useRouter();
  const busy = useRef(false);
  const [failed, setFailed] = useState(false);
  // Next keeps this page while the new search is open, so it must work again on the way back.
  useEffect(() => () => void (busy.current = false), []);

  async function open() {
    if (busy.current) return;
    busy.current = true;
    setFailed(false);
    try {
      router.push(`/search/${await client.create()}`);
    } catch (error) {
      console.error(error);
      busy.current = false;
      setFailed(true);
      // Signed out meanwhile. The gate takes it from there.
      if (error instanceof ServiceError && error.noAccess) void queries.invalidateQueries({ queryKey: ME });
    }
  }

  return (
    <div className="mt-5">
      <Button onClick={() => void open()}>New search</Button>
      {failed && (
        <p role="alert" className="mt-2 text-unmet">
          We could not start a new search. Try again.
        </p>
      )}
    </div>
  );
}

const found = ({ criteria, home_count, expired }: SearchSummary) => {
  if (expired) return "Homes removed after 30 days";
  if (home_count !== null) return homesLabel(home_count);
  return criteria.cities.length ? "No homes yet" : null;
};

export function SearchList() {
  const client = useSearchClient();
  const { data, isError, isFetching, refetch } = useQuery({ queryKey: ["searches"], queryFn: () => client.list(), refetchOnMount: "always" });
  if (!data) {
    if (!isError || isFetching) {
      return (
        <p role="status" className="mt-3 text-soft">
          Loading your searches
        </p>
      );
    }
    return (
      <div className="mt-3 grid justify-items-start gap-3">
        <p>We could not load your searches.</p>
        <Button look="plain" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!data.length) return <p className="mt-3 text-soft">Your searches will appear here.</p>;
  return (
    <ul className="mt-2 border-t">
      {data.map((search) => (
        <li key={search.id} className="border-b">
          <Link href={`/search/${search.id}`} className="flex min-h-12 items-center justify-between gap-4 rounded-small px-2 py-2.5 hover:bg-hover">
            <span className="min-w-0">
              <span className="block font-medium">{search.title ?? (search.criteria.cities.length ? summarize(search.criteria) : "New search")}</span>{" "}
              {!search.title && (
                <span className="flex flex-wrap gap-x-4 text-small text-soft">
                  {found(search) && <span>{found(search)}</span>} <span>{dateLabel(search.updated_at)}</span>
                </span>
              )}
            </span>
            <ChevronRightIcon className="size-4 shrink-0 text-soft" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}
