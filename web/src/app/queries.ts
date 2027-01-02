import { QueryCache, QueryClient } from "@tanstack/react-query";
import { ServiceError } from "@/api/request";

export const ME = ["me"];

export function makeQueries(queries: { retry?: false } = {}) {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        // Signed out, or no longer invited, while working. The gate takes it from there.
        if (error instanceof ServiceError && error.noAccess) void client.invalidateQueries({ queryKey: ME });
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: Infinity,
        refetchOnWindowFocus: false,
        networkMode: "always", // offline is a failure to show, not a reason to wait
        retry: (failures, error) => failures < 2 && !(error instanceof ServiceError && error.status < 500),
        ...queries,
      },
      mutations: { networkMode: "always" },
    },
  });
  return client;
}
