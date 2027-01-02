"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { SearchClientContext } from "@/api/client";
import { makeClient } from "@/api/make-client";
import { makeQueries } from "./queries";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queries] = useState(() => makeQueries());
  const [client] = useState(makeClient);
  return (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client}>{children}</SearchClientContext>
    </QueryClientProvider>
  );
}
