"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

/** Marks whatever opens a home, so that closing can put focus back on it. */
export const opens = (id: string) => ({ "data-opens-details": id });
const openerOf = (id: string) => document.querySelector<HTMLElement>(`[data-opens-details="${CSS.escape(id)}"]`);

/** Which home is open is part of the address, so it can be shared and Back closes it. */
export function useDetails(searchId: string) {
  const router = useRouter();
  const params = useParams<{ listingId?: string }>();
  const openId = params.listingId ? decodeURIComponent(params.listingId) : null;

  const openedHere = useRef(false);
  const opener = useRef<HTMLElement | null>(null);
  const lastId = useRef<string | null>(null);

  const href = useCallback((id: string) => `/search/${encodeURIComponent(searchId)}/listing/${encodeURIComponent(id)}`, [searchId]);

  /** Call as a link or button opens details, before the address changes. */
  const opening = useCallback(() => {
    openedHere.current = true;
    opener.current = document.activeElement instanceof HTMLButtonElement || document.activeElement instanceof HTMLAnchorElement ? document.activeElement : null;
  }, []);

  const open = useCallback(
    (id: string) => {
      if (id === openId) return;
      // Looking at another home takes the place of this one, so that one step back closes them.
      if (openId !== null) return router.replace(href(id), { scroll: false });
      opening();
      router.push(href(id), { scroll: false });
    },
    [openId, router, href, opening],
  );

  const close = useCallback(() => {
    if (openedHere.current) router.back();
    else router.replace(`/search/${encodeURIComponent(searchId)}`, { scroll: false });
    openedHere.current = false;
  }, [router, searchId]);

  useEffect(() => {
    if (openId !== null) {
      lastId.current = openId;
      return;
    }
    if (lastId.current === null) return;
    const target = opener.current?.isConnected ? opener.current : openerOf(lastId.current);
    target?.focus();
    opener.current = null;
    lastId.current = null;
  }, [openId]);

  return { openId, open, close, opening, href };
}
