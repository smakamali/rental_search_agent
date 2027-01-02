import type { Metadata } from "next";
import { AccessGate } from "@/account/access-gate";
import { AccountPage } from "@/account/account-page";
import { Header } from "@/workspace/header";

export const metadata: Metadata = { title: "Your account" };

/** Nothing to check before the sign-in gate opens, which happens in the browser. */
export const instant = false;

export default function Page() {
  return (
    <AccessGate anyone>
      <Header />
      <main className="mx-auto max-w-2xl px-4 py-8 laptop:px-6">
        <h1 className="text-title">Your account</h1>
        <AccountPage />
      </main>
    </AccessGate>
  );
}
