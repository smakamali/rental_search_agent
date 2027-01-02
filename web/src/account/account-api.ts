"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { request, ServiceError } from "@/api/request";
import type { Health, Me } from "@/api/types";
import { ME } from "@/app/queries";

/** Who is signed in, or null when nobody is. */
export const useMe = () =>
  useQuery({
    queryKey: ME,
    queryFn: () =>
      request<Me>("/api/me").catch((error) => {
        if (error instanceof ServiceError && error.status === 401) return null;
        throw error;
      }),
  });

/** Which ways of signing in there are. */
export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: () => request<Health>("/api/health") });

export function useAccessRequest() {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: () => request<Pick<Me, "access">>("/api/access-request", { method: "POST" }),
    onSuccess: ({ access }) => queries.setQueryData<Me | null>(ME, (me) => me && { ...me, access }),
  });
}

export function useLocalSignIn() {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (email: string) => request("/api/auth/dev", { method: "POST", body: { email } }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ME }),
  });
}

/** Leaves nothing behind for the next person on this computer. */
export function useLeave() {
  const queries = useQueryClient();
  return () => {
    queries.clear();
    // A full load, because Next keeps pages that are out of sight.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/");
  };
}

export function useSignOut() {
  const leave = useLeave();
  return useMutation({ mutationFn: () => request("/api/auth/sign-out", { method: "POST" }), onSuccess: leave });
}
