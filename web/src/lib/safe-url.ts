/** Listing text comes from outside, so links and photos are only used when they go where expected. */

function parse(raw: string | null): URL | null {
  const url = raw ? URL.parse(raw) : null;
  return url?.protocol === "https:" && !url.username && !url.port ? url : null;
}

export function listingUrl(raw: string | null): string | null {
  const url = parse(raw);
  return url && ["realtor.ca", "www.realtor.ca"].includes(url.hostname) ? url.href : null;
}

export function photoUrl(raw: string | null): string | null {
  if (raw && /^\/sample\/[\w-]+\.(jpg|webp)$/.test(raw)) return raw;
  const url = parse(raw);
  return url?.hostname === "cdn.realtor.ca" ? url.href : null;
}
