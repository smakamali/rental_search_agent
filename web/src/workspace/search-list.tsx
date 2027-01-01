"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRightIcon } from "lucide-react";
import Link from "next/link";
import { useSearchClient } from "@/api/client";

export function SearchList() {
  const client = useSearchClient();
  const { data } = useQuery({ queryKey: ["searches"], queryFn: () => client.list() });
  return (
    <ul className="mt-2 border-t">
      {data?.map((search) => (
        <li key={search.id} className="border-b">
          <Link href={`/search/${search.id}`} className="flex min-h-12 items-center justify-between gap-4 px-2 py-2 font-medium hover:bg-hover">
            {search.title}
            <ChevronRightIcon className="size-4 text-soft" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}
