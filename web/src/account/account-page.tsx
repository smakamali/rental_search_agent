"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { request } from "@/api/request";
import type { Account } from "@/api/types";
import { Button } from "@/components/ui/button";
import { summarize } from "@/lib/draft";
import { useLeave } from "./account-api";

const KINDS: Record<Account["usage"][number]["kind"], string> = {
  city_search: "City searches",
  ranking: "Ranking updates",
  chat_message: "Messages to the assistant",
  summary: "AI summaries",
  route: "Routes",
};

function Part({ title, children }: { title: string; children: React.ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="mt-10 grid justify-items-start gap-2">
      <h2 id={id} className="text-lead">
        {title}
      </h2>
      {children}
    </section>
  );
}

const Failed = ({ children = "That did not work. Try again." }: { children?: string }) => (
  <p role="alert" className="text-unmet">
    {children}
  </p>
);

export function AccountPage() {
  const queries = useQueryClient();
  const { data, isError, isFetching, refetch } = useQuery({
    queryKey: ["account"],
    queryFn: () => request<Account>("/api/account"),
    refetchOnMount: "always",
  });
  const clear = useMutation({
    mutationFn: () => request("/api/account/defaults", { method: "DELETE" }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ["account"] }),
  });

  if (!data) {
    if (!isError || isFetching) {
      return (
        <p role="status" className="mt-3 text-soft">
          Loading your account
        </p>
      );
    }
    return (
      <div className="mt-3 grid justify-items-start gap-3">
        <p>We could not load your account.</p>
        <Button look="plain" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  return (
    <>
      <p className="mt-3 break-words">
        {data.name && <span className="block font-medium">{data.name}</span>}
        <span className="text-soft">{data.email}</span>
      </p>
      <Part title="Your defaults">
        {data.defaults ? (
          <>
            <p>{data.defaults.cities.length ? summarize(data.defaults) : "Saved, without a city"}</p>
            <p className="text-soft">New searches start with this.</p>
            <Button look="plain" disabled={clear.isPending} onClick={() => clear.mutate()}>
              Clear defaults
            </Button>
          </>
        ) : (
          <p className="text-soft">None yet. Save them from the search form, under More.</p>
        )}
        {clear.isError && <Failed />}
      </Part>
      <Part title="Used today">
        <dl className="w-full">
          {data.usage.map(({ kind, used, limit }) => (
            <div key={kind} className="flex justify-between gap-4 border-b py-1.5 last:border-b-0">
              <dt className="text-soft">{KINDS[kind]}</dt>
              <dd className="font-medium">
                {used} of {limit}
              </dd>
            </div>
          ))}
        </dl>
      </Part>
      <DeleteAccount />
    </>
  );
}

function DeleteAccount() {
  const leave = useLeave();
  const remove = useMutation({ mutationFn: () => request("/api/account", { method: "DELETE" }), onSuccess: leave });
  const [sure, setSure] = useState(false);
  return (
    <Part title="Delete account">
      <p>This deletes your searches, homes, conversations and defaults for good. Your invite stays, so you can sign in again and start over.</p>
      {sure ? (
        <div className="mt-1 flex flex-wrap gap-2">
          <Button disabled={remove.isPending} onClick={() => remove.mutate()}>
            Delete everything
          </Button>
          <Button look="plain" autoFocus disabled={remove.isPending} onClick={() => setSure(false)}>
            Keep my account
          </Button>
        </div>
      ) : (
        <Button look="plain" className="mt-1 text-unmet" onClick={() => setSure(true)}>
          Delete account
        </Button>
      )}
      {remove.isError && <Failed>That did not work. Nothing was deleted. Try again.</Failed>}
    </Part>
  );
}
