"use client";

import { useEffect } from "react";
import { Trouble } from "@/workspace/states";

/** For mistakes in the screens themselves. Trouble with the service is handled where it happens. */
export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => console.error(error), [error]);
  return <Trouble title="Something went wrong on this page." onRetry={retry} />;
}
