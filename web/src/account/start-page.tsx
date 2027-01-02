"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { useHealth, useLocalSignIn, useMe } from "./account-api";

const PROBLEMS: Record<string, string> = {
  sign_in: "Sign-in did not finish. Try again.",
  email_unverified: "Google has not verified that email address. Verify it with Google or use another account.",
};

/** Only ever a page of ours. The service checks it again. */
const ourPage = (next: string | null) => (next && /^\/(?:account|search(?:[/?][^\\\s]*)?)$/.test(next) ? next : "/search");

export function StartPage() {
  const params = useSearchParams();
  const next = ourPage(params.get("next"));
  const problem = PROBLEMS[params.get("problem") ?? ""];
  const router = useRouter();
  const { data: me } = useMe();
  const { data: health } = useHealth();
  useEffect(() => {
    if (me) router.replace(next); // the pages there explain it to someone who is not invited
  }, [me, next, router]);

  return (
    <main className="grid min-h-dvh grid-cols-[minmax(0,1fr)] laptop:grid-cols-2">
      <div className="grid w-full max-w-xl content-center justify-items-start gap-5 px-6 py-16 laptop:justify-self-end laptop:px-12">
        <p className="text-lead font-extrabold tracking-tight">Home search</p>
        <h1 className="text-display text-balance">Find a home that fits your day</h1>
        <p className="text-lead text-soft">Search homes to rent or buy, and see why each one fits.</p>
        {problem && (
          <p role="alert" className="text-unmet">
            {problem}
          </p>
        )}
        {health?.google_sign_in !== false && (
          <Button asChild className="mt-3">
            {/* A page of the service, not one of ours. */}
            <a href={`/api/auth/google?next=${encodeURIComponent(next)}`}>Continue with Google</a>
          </Button>
        )}
        {health?.dev_sign_in && <LocalSignIn />}
      </div>
      <div className="relative hidden laptop:block">
        <Picture />
      </div>
    </main>
  );
}

const PINS = [
  { rank: 1, x: 262, y: 318 },
  { rank: 2, x: 392, y: 452 },
  { rank: 3, x: 176, y: 486 },
  { rank: 4, x: 448, y: 300 },
  { rank: 5, x: 330, y: 596 },
];

/** An invented place with homes in order of fit, and the way from the best one into town. */
function Picture() {
  return (
    <svg aria-hidden viewBox="0 0 600 800" preserveAspectRatio="xMidYMid slice" className="absolute inset-3 h-[calc(100%-1.5rem)] w-[calc(100%-1.5rem)] rounded-panel bg-land">
      <path className="fill-sea" d="M0 0H600V120C520 150 470 96 388 118S262 208 176 176 64 196 0 244Z" />
      <path className="fill-park" d="M52 560Q92 520 148 548T176 640Q128 690 72 660T52 560ZM470 540Q540 516 562 572T508 656Q456 636 470 540Z" />
      <path className="fill-none stroke-line" strokeWidth="5" d="M0 380 600 340M0 540 600 500M0 700 600 660M120 205 150 800M300 190 330 800M480 130 510 800" />
      <path className="fill-none stroke-accent" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" d="M262 318V361L307 358 302 226" />
      <circle className="fill-white stroke-accent" strokeWidth="5" cx="302" cy="222" r="9" />
      {PINS.map(({ rank, x, y }) => (
        <g key={rank}>
          <circle className={rank === 1 ? "fill-accent stroke-white" : "fill-ink stroke-white"} strokeWidth="3" cx={x} cy={y} r={rank === 1 ? 23 : 19} />
          <text className="fill-white text-lead font-bold" x={x} y={y} textAnchor="middle" dominantBaseline="central">
            {rank}
          </text>
        </g>
      ))}
    </svg>
  );
}

/** For a developer's own computer. */
function LocalSignIn() {
  const signIn = useLocalSignIn();
  const [email, setEmail] = useState("");
  const id = useId();
  return (
    <form
      className="mt-3 grid w-full max-w-sm gap-1"
      onSubmit={(event) => {
        event.preventDefault();
        signIn.mutate(email.trim());
      }}
    >
      <label htmlFor={id} className="font-semibold">
        Email
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="min-h-11 min-w-0 flex-1 rounded-control border border-control px-3"
        />
        <Button type="submit" look="plain" disabled={signIn.isPending}>
          Local sign-in
        </Button>
      </div>
      {signIn.isError && (
        <p role="alert" className="text-unmet">
          That did not work. Try again.
        </p>
      )}
    </form>
  );
}
