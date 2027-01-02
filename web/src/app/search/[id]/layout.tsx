import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";
import { COOKIES, PIN_LABELS, VIEWS } from "@/lib/workspace-state";
import { Loading } from "@/workspace/states";
import { Workspace } from "@/workspace/workspace";

// The workspace puts the search itself in the title once it has it.
export const metadata: Metadata = { title: "Your search" };

/** Nothing to check before the sign-in gate opens, which happens in the browser. */
export const instant = false;

export default function SearchLayout({ children, params }: LayoutProps<"/search/[id]">) {
  return (
    <Suspense fallback={<Loading />}>
      <Remembered params={params} />
      {children}
    </Suspense>
  );
}

/** Opens in the view the user last chose, without showing the other one first. */
async function Remembered({ params }: Pick<LayoutProps<"/search/[id]">, "params">) {
  const [{ id }, jar] = await Promise.all([params, cookies()]);
  const view = VIEWS.find((v) => v === jar.get(COOKIES.view)?.value) ?? "map";
  const pinLabel = PIN_LABELS.find((p) => p === jar.get(COOKIES.pinLabel)?.value) ?? "rank";
  return <Workspace key={id} id={id} view={view} pinLabel={pinLabel} />;
}
