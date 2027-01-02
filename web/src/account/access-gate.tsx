"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { SAMPLES } from "@/api/samples";
import type { Me } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Loading, Trouble } from "@/workspace/states";
import { useAccessRequest, useMe, useSignOut } from "./account-api";

interface GateProps {
  children: React.ReactNode;
  /** Who is signed in, invited or not. */
  anyone?: boolean;
}

/** Shows its content to invited people only. The service checks again for everything it sends. */
export function AccessGate({ children, anyone = false }: GateProps) {
  return SAMPLES ? children : <Gate anyone={anyone}>{children}</Gate>;
}

function Gate({ children, anyone }: GateProps) {
  const { data: me, isError, isFetching, refetch } = useMe();
  const router = useRouter();
  const signedOut = me === null;
  useEffect(() => {
    if (signedOut) router.replace(`/?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
  }, [signedOut, router]);

  if (me && (anyone || me.access === "invited")) return children;
  if (me && me.access !== "invited") return <NotInvited me={me} access={me.access} />;
  if (isError && !isFetching) {
    return (
      <Trouble title="We could not reach the app." onRetry={() => void refetch()}>
        <p className="text-soft">Check your connection and try again.</p>
      </Trouble>
    );
  }
  return <Loading>One moment</Loading>;
}

const EXPLAINED = {
  none: { title: "You need an invite", text: "This app is being tested with a small group." },
  requested: { title: "Your request is in", text: "You can search once it is approved. Check back here." },
  revoked: { title: "Your access has ended", text: "Ask the person who invited you if this is a mistake." },
};

function NotInvited({ me, access }: { me: Me; access: keyof typeof EXPLAINED }) {
  const ask = useAccessRequest();
  const signOut = useSignOut();
  const { title, text } = EXPLAINED[access];
  return (
    <main className="grid min-h-dvh place-content-center px-6 py-12">
      <div className="grid max-w-sm justify-items-start gap-2">
        <h1 className="text-title">{title}</h1>
        <p className="text-soft">{text}</p>
        {access === "none" && (
          <Button className="mt-3" disabled={ask.isPending} onClick={() => ask.mutate()}>
            Request access
          </Button>
        )}
        <p className="mt-6 w-full border-t pt-4 break-words">Signed in as {me.email}</p>
        <Button look="plain" disabled={signOut.isPending} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
        <Button asChild look="quiet" className="-ml-3 px-3">
          <Link href="/account">Your account</Link>
        </Button>
        {(ask.isError || signOut.isError) && (
          <p role="alert" className="text-unmet">
            That did not work. Try again.
          </p>
        )}
      </div>
    </main>
  );
}
