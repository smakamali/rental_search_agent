import { useEffect } from "react";

/** Names the tab after what it shows, which is only known once it is here. */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} | Home search`;
  }, [title]);
}
