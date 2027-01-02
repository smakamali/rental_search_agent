"use client";

import { CircleUserIcon } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useMe, useSignOut } from "./account-api";

export function AccountMenu() {
  const { data: me } = useMe();
  const signOut = useSignOut();
  if (!me) return null;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button look="quiet" aria-label="Account" className="ml-auto w-11 px-0 [&_svg]:size-6">
          <CircleUserIcon aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" aria-label="Account" className="grid max-w-80 gap-3">
        <p className="break-words">
          <span className="block text-small text-soft">Signed in as</span>
          {me.email}
        </p>
        <Button asChild look="plain">
          <Link href="/account">Your account</Link>
        </Button>
        <Button look="plain" disabled={signOut.isPending} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
        {signOut.isError && (
          <p role="alert" className="text-unmet">
            That did not work. Try again.
          </p>
        )}
      </PopoverContent>
    </Popover>
  );
}
