import type { Metadata } from "next";
import { SearchList } from "@/workspace/search-list";

export const metadata: Metadata = { title: "Your searches" };

export default function SearchPage() {
  return (
    <main className="mx-auto max-w-2xl px-4 py-10 laptop:px-6">
      <h1 className="text-title">Find a home</h1>
      <p className="mt-2 text-soft">These homes are made up, so you can try both views before real searches are connected.</p>
      <h2 className="mt-8 text-lead">Sample homes</h2>
      <SearchList />
    </main>
  );
}
