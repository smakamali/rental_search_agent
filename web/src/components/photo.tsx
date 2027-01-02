"use client";

import { cn } from "@/lib/cn";
import { HouseIcon } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import type { Home } from "@/api/types";
import { photoUrl } from "@/lib/safe-url";

/**
 * Decorative: whatever holds it names the home. `unoptimized` because resizing would keep
 * copies of listing photos on our server.
 */
export function Photo({ home, compact = false, className }: { home: Home; compact?: boolean; className?: string }) {
  const src = photoUrl(home.photo_url);
  const [broken, setBroken] = useState<string | null>(null);
  return (
    <span aria-hidden className={cn("relative block overflow-hidden rounded-photo bg-sea", className)}>
      {src && src !== broken ? (
        <Image src={src} alt="" fill unoptimized className="object-cover" onError={() => setBroken(src)} />
      ) : (
        <span className="absolute inset-0 grid place-content-center justify-items-center gap-1 text-note font-medium text-soft">
          <HouseIcon className="size-5" strokeWidth={1.75} />
          {!compact && "No photo"}
        </span>
      )}
    </span>
  );
}
