import Link from "next/link";
import { AccountMenu } from "@/account/account-menu";
import { SAMPLES } from "@/api/samples";

export function Header({ children, inert }: { children?: React.ReactNode; inert?: boolean }) {
  return (
    <header inert={inert} className="flex min-h-14 flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2 laptop:px-6 laptop:pt-3">
      <Link href="/search" className="rounded-small text-lead font-extrabold tracking-tight">
        Home search
      </Link>
      {children}
      {SAMPLES ? <p className="ml-auto rounded-small bg-hover px-2.5 py-1 text-small font-medium">Sample homes</p> : <AccountMenu />}
    </header>
  );
}
