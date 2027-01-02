import { TriangleAlertIcon } from "lucide-react";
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

export const Loading = ({ children = "Opening your search" }: { children?: React.ReactNode }) => (
  <main className="grid h-dvh place-content-center">
    <p role="status" className="text-soft">
      {children}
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

export const FirstUse = ({ filled }: { filled: boolean }) => (
  <Message title={filled ? "Your defaults are filled in." : "Choose a city and the number of bedrooms to start."}>
    <p className="max-w-md text-soft">{filled && "Change what is different this time, then search. "}Add a budget, a trip to work or anything else that matters, and each home will be ranked by how well it fits.</p>
  </Message>
);

export const NoResults = () => (
  <Message title="No homes fit all of this.">
    <p className="max-w-md text-soft">Try a higher price, fewer bedrooms or another city.</p>
  </Message>
);

export const Expired = () => (
  <Message title="These homes were removed after 30 days.">
    <p className="max-w-md text-soft">Search again to see what is available now.</p>
  </Message>
);

export const Trouble = ({ title, children, onRetry }: { title: string; children?: React.ReactNode; onRetry: () => void }) => (
  <main className="h-dvh">
    <h1 className="sr-only">Something went wrong</h1>
    <Message title={title}>
      {children}
      <Button onClick={onRetry}>Try again</Button>
    </Message>
  </main>
);

export const Failed = ({ children }: { children: React.ReactNode }) => (
  <p role="alert" className="flex items-start gap-2 rounded-control bg-hover px-3 py-2 font-medium">
    <TriangleAlertIcon className="mt-1 size-4 shrink-0 text-unmet" aria-hidden />
    {children}
  </p>
);

/** What the assistant left out that the form cannot say, and how to get it back. */
export function Narrowed({ by }: { by: string[] }) {
  if (!by.length) return null;
  const limits = by.map((limit, i) => (i ? limit : limit[0].toLowerCase() + limit.slice(1))).join(", ");
  return (
    <p className="rounded-control bg-hover px-3 py-2 text-small">
      <span className="font-medium">Narrowed by the assistant: {limits}.</span> Ask it to show all again, or search again.
    </p>
  );
}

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
