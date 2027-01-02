"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { SearchClientContext } from "@/api/client";
import { makeClient } from "@/api/make-client";
import { ServiceError } from "@/api/request";

const makeQueries = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: Infinity,
        refetchOnWindowFocus: false,
        networkMode: "always", // offline is a failure to show, not a reason to wait
        retry: (failures, error) => failures < 2 && !(error instanceof ServiceError && error.status < 500),
      },
    },
  });

export function Providers({ children }: { children: React.ReactNode }) {
  const [queries] = useState(makeQueries);
  const [client] = useState(makeClient);
  return (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client}>{children}</SearchClientContext>
    </QueryClientProvider>
  );
}
