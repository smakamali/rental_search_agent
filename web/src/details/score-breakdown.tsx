import type { ComponentKey, Home } from "@/api/types";

const PARTS: { key: ComponentKey; name: string }[] = [
  { key: "structural", name: "Price, size, beds, baths" },
  { key: "proximity", name: "Location and commute" },
  { key: "amenity", name: "Building and unit features" },
  { key: "direction", name: "Facing" },
  { key: "semantic", name: "Wishes" },
];

export function ScoreBreakdown({ home }: { home: Home }) {
  if (home.match_pct === null || !home.score_breakdown) {
    return <p className="text-soft">This home has no match score.</p>;
  }
  const { components } = home.score_breakdown;
  return (
    <>
      <h3 className="text-lead">
        Ranked {home.rank} with a {home.match_pct}% match
      </h3>
      <ul aria-label="Parts of the score" className="mt-2 grid gap-1.5">
        {PARTS.map(({ key, name }) => {
          const score = components[key];
          const pct = score === null ? null : Math.round(score * 100);
          return (
            <li key={key} className="grid grid-cols-[minmax(0,1fr)_4rem_auto] items-center gap-3">
              <span>{name}</span>
              {pct === null ? (
                <span className="col-span-2 text-soft">Not scored</span>
              ) : (
                <>
                  <span aria-hidden className="h-2 overflow-hidden rounded-[3px] bg-sea">
                    <span className="block h-full bg-accent" style={{ width: `${pct}%` }} />
                  </span>
                  <span className="min-w-10 text-right font-semibold">{pct}%</span>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
