import { TriangleAlertIcon } from "lucide-react";
import type { FailureCode } from "@/api/client";
import Link from "next/link";
import { Button } from "@/components/ui/button";

function Message({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="grid h-full place-content-center justify-items-center gap-3 px-6 py-12 text-center">
      <p className="text-lead font-bold">{title}</p>
      {children}
    </div>
  );
}

export const Loading = () => (
  <main className="grid h-dvh place-content-center">
    <p role="status" className="text-soft">
      Opening your search
    </p>
  </main>
);

export const SearchNotFound = () => (
  <main className="h-dvh">
    <h1 className="sr-only">Search not found</h1>
    <Message title="We can't find that search.">
      <p className="text-soft">The link may be old, or the search may have been deleted.</p>
      <Button asChild>
        <Link href="/search">See your searches</Link>
      </Button>
    </Message>
  </main>
);

export const FirstUse = () => (
  <Message title="Choose a city and the number of bedrooms to start.">
    <p className="max-w-md text-soft">Add a budget, a trip to work or anything else that matters, and each home will be ranked by how well it fits.</p>
  </Message>
);

export const NoResults = () => (
  <Message title="No homes fit all of this.">
    <p className="max-w-md text-soft">Try a higher price, fewer bedrooms or another city.</p>
  </Message>
);

const FAILURES: Record<FailureCode, { kept: string; none: string }> = {
  source_unavailable: {
    kept: "We could not reach the listing source. Your earlier homes are still here. Try again in a few minutes.",
    none: "We could not reach the listing source. Try again in a few minutes.",
  },
  limit_reached: {
    kept: "You have used today's searches. You can still sort, switch views and update the ranking.",
    none: "You have used today's searches. You can search again tomorrow.",
  },
};

export const Failure = ({ code, kept }: { code: FailureCode; kept: boolean }) => (
  <p role="alert" className="flex items-start gap-2 rounded-control bg-hover px-3 py-2 font-medium">
    <TriangleAlertIcon className="mt-1 size-4 shrink-0 text-unmet" aria-hidden />
    {FAILURES[code][kept ? "kept" : "none"]}
  </p>
);

export function Warnings({ warnings }: { warnings: string[] }) {
  if (!warnings.length) return null;
  return (
    <ul className="grid gap-1 rounded-control bg-hover px-3 py-2 text-small">
      {warnings.map((warning) => (
        <li key={warning} className="flex items-start gap-2">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          {warning}
        </li>
      ))}
    </ul>
  );
}
