import type { Metadata } from "next";
import { SAMPLES } from "@/api/samples";
import { Header } from "@/workspace/header";
import { NewSearch, SearchList } from "@/workspace/search-list";

export const metadata: Metadata = { title: "Your searches" };

/** Nothing to check before the sign-in gate opens, which happens in the browser. */
export const instant = false;

export default function SearchPage() {
  return (
    <>
      <Header />
      <main className="mx-auto max-w-2xl px-4 py-8 laptop:px-6">
        <h1 className="text-title">Find a home</h1>
        {SAMPLES && <p className="mt-2 text-soft">These homes are made up, so you can try both views without the service.</p>}
        <NewSearch />
        <h2 className="mt-10 text-lead">Recent searches</h2>
        <SearchList />
      </main>
    </>
  );
}
