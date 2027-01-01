"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { SearchClientContext } from "@/api/client";
import { createSampleClient } from "@/sample/sample-client";

/** The one place that decides where homes come from. */
export function Providers({ children }: { children: React.ReactNode }) {
  const [queries] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } }));
  const [client] = useState(() => createSampleClient());
  return (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client}>{children}</SearchClientContext>
    </QueryClientProvider>
  );
}
