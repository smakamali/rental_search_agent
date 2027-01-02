# Map and Scorecard Screens Implementation Plan (Milestone 3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working web app in `web/` with the Map and Scorecard views, listing details and the search form, on a laptop and a phone, for renting and buying, running on sample homes.

**Architecture:** A Next.js app reads everything through one small `SearchClient` interface. For now a sample client fills it from JSON files; the real service replaces that client later and the screens stay. The JSON is produced by running made-up homes through the project's own scoring code, so the screens are built against the data they will really get. One workspace component owns the state, and both views draw from it.

**Tech Stack:** Next.js 16.5 (App Router), React 19.3, TypeScript 5, Tailwind CSS 4.3, shadcn/ui on Radix, TanStack Query 5, TanStack Table 9, `@vis.gl/react-google-maps` 1.10, Vitest 5 with happy-dom, Playwright 1.66 with axe.

**Spec:** `docs/superpowers/specs/2026-12-31-web-ui-redesign-design.md`, mainly section 5, "Front-end stack" in section 6, and section 13. The look to match is `docs/superpowers/mockups/2027-01-01-map-and-scorecard/`. Where they differ, the spec wins. The mockup is throwaway: do not copy its code.

## What is in and what is not

| Built here | Later, with the service |
|---|---|
| Map and Scorecard, switching, pin labels, sorting | Chat and the Assistant button |
| Listing details: facts, score breakdown, criteria, trip totals, original description, source link, brokerage | AI summary; walk and ride split with its route |
| Search form, "Search" and "Update ranking", five-stage progress | Real searches, saved defaults, saved searches, export |
| First use, searching, partial, no results, source unavailable, limit reached, missing photo | Reconnecting, expired search, not invited, sign-in, content security policy |
| `/search`, `/search/{id}`, `/search/{id}/listing/{listingId}` | `/`, `/privacy`, `/terms`, `/account` |

A control for something not built yet is left out, not shown disabled.

**Two things from the user, neither blocking:**

1. **Google Maps browser key.** Without it the app shows a plain stand-in map with the same pins. The key must be separate from the server key, limited to the Maps JavaScript API and to `http://localhost:3100`, with a budget alert. It goes in `web/.env.local`, and the user puts it there.
2. **Sample photos.** Sample homes use the plain placeholder. Twelve free-to-use photos would show the Map view as intended. Before downloading any, list each file, source, licence and size and get a yes.

## Global Constraints

- "It looks like a generic admin template" is a failure even if it works. Compare every screen with the mockup before calling its task done.
- "Ranking, scoring and filter rules stay in Python. The browser may sort and format what it was given."
- "Switching is instant. It keeps the filters, sort, selected home, pin labels and conversation, and never starts a search."
- "Meet WCAG 2.2 AA, work by keyboard, and never use colour alone for meaning." "Body text is 16 px and nothing is under 13 px." "Motion only in response to an action." Respect reduced motion.
- "No feature is laptop-only." The phone layout applies below 760 px.
- Light theme only. Only the Graphite tokens in the spec's Look table. Blue `#1F55D6` marks only what is selected, scores, and focus.
- Every screen showing sample homes says "Sample homes". Sample homes never use a real listing, photo, agent or brokerage.
- No paid call, no secret and no server key in `web/`. The only Python added is the sample script and its test.
- Sentence case, plain words, no middle dots or arrows as decoration. Empty and error messages say what to do next.
- Run web commands from `web/`. `AGENTS.md` there says to read the guide in `node_modules/next/dist/docs/` before writing Next.js code. Do that.
- Leave `todo`, `.claude/` and `scripts/test_rental_search_live.py` alone, and never stage them.

## Decisions the spec left open

- **A fourth status.** The scorer returns met, *partial*, unmet and unknown. Partial means up to 10% over budget or 25% over the trip limit. It shows as "Close" with its own icon, in normal text colour.
- **Silence is not "No".** For an amenity the scorer returns unmet with "Not mentioned in listing description" both when a listing says "no pets" and when it says nothing. The screens show both as "Not stated". The home still scores 0 for that item, because scoring is out of scope.
- **Who decides Search or Update ranking.** The service sends `fetch_fields`, the criteria whose change needs a fetch. Today: city, type, budget, bedrooms, bathrooms and size. The rest re-rank.
- **The match percentage** comes ready-made as `match_pct`, because Python and JavaScript round halves differently.
- **View and pin label** are kept in cookies until accounts exist, so the page loads in the right view without a flash.

## Review Focus

1. **Several homes in one building share the same coordinates.** Each must still have a pin that can be seen and clicked. Task 4, `homes at one address each keep a clickable spot`.
2. **A listing silent on pets.** It must not read "No pets". Task 2, `silence reads as not stated`.
3. **The user edits the form while a search is running, or the search fails.** Edits are kept, and the earlier homes stay with their own rent or sale wording. Task 8, `a failed search keeps the earlier homes and the edits`.
4. **A description containing HTML, or a link to an unexpected site.** HTML shows as text, and the link is not offered. Task 7, `listing text and links are not trusted`.
5. **A shared or stale link to a home that is not in the results.** The workspace still opens and says so. Task 7, `an unknown home says so and keeps the results`.

## File Structure

| File | Responsibility |
|---|---|
| `scripts/build_web_samples.py`, `tests/unit/test_web_samples.py` | Make the sample JSON with the real scorer; prove it has the real shape |
| `web/src/app/` | Routes, root layout, `globals.css` with the tokens |
| `web/src/api/types.ts`, `web/src/api/client.ts` | The data contract and the `SearchClient` interface |
| `web/src/sample/` | `rent.json`, `sale.json`, `regions.json`, `sample-client.ts`. Only `web/src/app/providers.tsx` may import from here |
| `web/src/lib/` | Pure functions: `format.ts`, `criteria.ts`, `sort.ts`, `pins.ts`, `workspace-state.ts` |
| `web/src/workspace/` | `workspace.tsx` (state and layout), `header.tsx`, `results-bar.tsx`, `states.tsx` |
| `web/src/map/` | `home-map.tsx` (picks a map), `google-map.tsx`, `simple-map.tsx`, `pin-layer.tsx`, `pin-label-control.tsx` |
| `web/src/map-view/`, `web/src/scorecard/` | The two views |
| `web/src/details/`, `web/src/search-form/` | Listing details; the form |
| `web/src/components/` | `photo.tsx`, `criterion-mark.tsx`, and shadcn parts in `ui/` |
| `web/e2e/` | Playwright tests |

Unit tests sit beside their file as `*.test.ts(x)`.

---

### Task 1: The app, the theme and the test tools

**Files:**
- Create: `web/`, `web/playwright.config.ts`, `web/vitest.config.ts`, `web/e2e/fixtures.ts`, `web/e2e/shell.spec.ts`
- Modify: `README.md` (a short "Web app (in progress)" section: install, run, test)

**Interfaces:**
- Produces: scripts `dev` and `start` (port 3100; the browser tests use 3101, so both can run at once), `build`, `check` (`tsc --noEmit && eslint .`), `test` (`vitest run`), `e2e` (`playwright test`). Tailwind colour names `ink, soft, line, control, hover, accent, met, unmet, sea, land, park`; radii `rounded-panel` 16 px, `rounded-photo` 14 px, `rounded-control` 10 px. Fixtures `expectAccessible(page)` and `pinLabels(page)`, which is `page.getByLabel("Pin labels")`: both it and the form have a "Rent" choice.

- [ ] **Step 1: Create the app.** These commands were tried on 2027-01-01 and work. Without `-p nova` shadcn stops at a question, and without `@types/node@24` Vitest does not install.

```bash
npx --yes create-next-app@16.5.3 web --ts --tailwind --eslint --app --src-dir --use-npm --import-alias "@/*" --disable-git
cd web
npm i @tanstack/react-query@5 @tanstack/react-table@9 @vis.gl/react-google-maps@1 @fontsource-variable/figtree
npm i -D @types/node@24 vitest@5 @vitejs/plugin-react happy-dom @testing-library/react @testing-library/dom @testing-library/user-event @testing-library/jest-dom @playwright/test@1.66 @axe-core/playwright @types/google.maps
npx shadcn@4.24.2 init -b radix -p nova -y
npx shadcn@4.24.2 add sheet popover checkbox select toggle-group -y
```

Then delete `web/node_modules` and `web/package-lock.json` and run `npm i` once more. Without that, npm leaves out the Windows build of Vitest's bundler and `npm test` stops with "Cannot find native binding".

Use happy-dom, not jsdom: jsdom 31 needs a newer Node than the 24.5 installed here.

- [ ] **Step 2: Configure the tests.** Playwright has two projects, `laptop` (1440 × 900) and `phone` (`devices["Pixel 7"]`), both with `channel: "chrome"`, which uses the installed Chrome and downloads nothing. Its `webServer` builds, then serves on port 3101 with `NEXT_PUBLIC_GOOGLE_MAPS_KEY` blank, so tests never call Google: a blank value wins over `.env.local`. Vitest skips `e2e/`. `expectAccessible` runs axe with tags `wcag2a, wcag2aa, wcag21aa, wcag22aa` and expects no violations.
- [ ] **Step 3: Write the failing test** in `e2e/shell.spec.ts`

```ts
test("the shell uses the Graphite theme", async ({ page, baseURL }) => {
  const other: string[] = [];
  page.on("request", r => { if (!r.url().startsWith(baseURL!)) other.push(r.url()); });
  await page.goto("/search");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find a home");
  const body = await page.evaluate(() => { const s = getComputedStyle(document.body); return [s.color, s.backgroundColor, s.fontSize, s.fontFamily]; });
  expect(body.slice(0, 3)).toEqual(["rgb(23, 25, 28)", "rgb(255, 255, 255)", "16px"]);
  expect(body[3]).toContain("Figtree");
  expect(other).toEqual([]);
  await expectAccessible(page);
});
```

- [ ] **Step 4:** Run `npm run e2e -- shell`. Expected: FAIL, the heading is missing.
- [ ] **Step 5: Implement.** Put the spec's Graphite table into `globals.css` as the shadcn CSS variables plus the names above. Remove the dark theme and any colour the table does not list. Import Figtree from the npm package. Set a 3 px blue focus ring. `/search` has the heading only. Delete the starter page and its images; `/` redirects to `/search` until the landing page exists.
- [ ] **Step 6:** Run `npm run check`, `npm run e2e -- shell`. Expected: PASS on both projects.
- [ ] **Step 7: Commit** `feat(web): start the web app with the Graphite theme`.

---

### Task 2: Sample homes in the real shape, and how facts are worded

**Files:**
- Create: `scripts/build_web_samples.py`, `tests/unit/test_web_samples.py`, `web/src/sample/{rent,sale,regions}.json`, `web/src/api/types.ts`, `web/src/lib/{format,criteria,sort}.ts` with tests

**Interfaces:**
- Produces:

```ts
export type ListingType = "for_rent" | "for_sale";
export type CriterionStatus = "met" | "partial" | "unmet" | "unknown";
export type ComponentKey = "structural" | "proximity" | "amenity" | "direction" | "semantic";
export interface ChecklistItem {
  id: string; name: string; status: CriterionStatus; group: "structural" | "proximity" | "amenity" | "direction";
  observed: string | null; required: string | null; comparator: string | null; detail: string | null;
}
export interface Home {
  id: string; rank: number; match_pct: number | null; listing_type: ListingType;
  address: string; postal_code: string | null; price: number; url: string; photo_url: string | null;
  bedrooms: number; bedrooms_display: string | null; bathrooms: number | null; sqft: number | null;
  description: string | null; latitude: number | null; longitude: number | null;
  house_category: string | null; ownership_category: string | null; lot_size: string | null;
  parking_spaces: number | null; listing_age_hours: number | null; brokerage_name: string | null;
  proximity: Record<string, { distance_km: number | null; duration_min: number | null } | null> | null;
  score_breakdown: { components: Record<ComponentKey, number | null>; checklist: ChecklistItem[] } | null;
}
export interface Criteria {
  listing_type: ListingType; cities: string[]; budget_max: number | null;
  min_bedrooms: number | null; max_bedrooms: number | null; min_bathrooms: number | null; min_sqft: number | null;
  require_den: boolean; proximity_preferences: string; preferred_directions: string[]; qualitative_preferences: string;
}
export interface Region { name: string; cities: { label: string; search_location: string }[] }

// format.ts
formatPrice(price: number, type: ListingType): string          // "$2,650 a month" | "$879,000"
formatPinPrice(price: number, type: ListingType): string
priceWord(type: ListingType): "Rent" | "Price"
countLabel(n: number, type: ListingType): string               // "1 home for rent", "7 homes for sale"
addressParts(home: Home): { street: string; locality: string } // split at the first comma
factsLine(home: Home): string                                  // "2 + 1 bedrooms, 1 bath, 815 sq ft", unknown parts omitted
ageLabel(hours: number | null): string | null                  // "Listed 2 days ago"
// criteria.ts
type Tone = "met" | "close" | "missed" | "unstated"
criterionCell(item: ChecklistItem | undefined): { tone: Tone; text: string }
scorecardColumns(homes: Home[]): { id: string; name: string }[]
// sort.ts
type SortKey = "match" | "price" | "commute"
sortHomes(homes: Home[], key: SortKey): Home[]
commuteMinutes(home: Home): number | null                      // first proximity item in the checklist
```

- [ ] **Step 1: Write the failing Python test**

```python
ROOT = Path(__file__).parents[2] / "web" / "src" / "sample"
HOMES = {name: json.loads((ROOT / f"{name}.json").read_text("utf-8")) for name in ("rent", "sale")}


@pytest.mark.parametrize("name, kind", [("rent", "for_rent"), ("sale", "for_sale")])
def test_samples_have_the_real_shape(name, kind):
    for i, home in enumerate(HOMES[name]):
        assert set(home) == set(Listing.model_fields) | {"rank", "match_pct"}
        Listing.model_validate(home)
        assert home["listing_type"] == kind and home["rank"] == i + 1
        assert home["brokerage_name"] == "Sample Brokerage" and home["agent_name"] is None


def test_samples_cover_the_awkward_cases():
    homes = HOMES["rent"] + HOMES["sale"]
    statuses = {c["status"] for h in homes if h["score_breakdown"] for c in h["score_breakdown"]["checklist"]}
    assert statuses == {"met", "partial", "unmet", "unknown"}
    assert any(h["latitude"] is None for h in homes)
    assert any(h["match_pct"] is None for h in homes)
    assert any(h["sqft"] is None for h in homes)
    assert any(h["bedrooms_display"] for h in homes) and any(h["lot_size"] for h in HOMES["sale"])
    spots = [(h["latitude"], h["longitude"]) for h in HOMES["rent"] if h["latitude"]]
    assert len(set(spots)) == len(spots) - 2  # three rentals share one building


def test_samples_are_up_to_date(tmp_path):
    build(tmp_path)
    for name in ("rent", "sale", "regions"):
        assert (tmp_path / f"{name}.json").read_bytes() == (ROOT / f"{name}.json").read_bytes()
```

- [ ] **Step 2:** From the repository root run `python -m pytest tests/unit/test_web_samples.py -q`. Expected: FAIL, files not found.
- [ ] **Step 3: Write `build(out: Path) -> None`.** Twelve rentals and ten homes for sale, hand-written from the mockup's Vancouver and Burnaby homes, plus the awkward cases above. Score each list with `score_listings_by_preferences`, replacing `match_scoring.embed_texts` with a function that raises: scoring then skips the wishes part and nothing goes online. Use the criteria two bedrooms, up to $2,900 or $1,000,000, 750 sq ft, west, "balcony, pets allowed, parking", and a 40-minute transit rule to Waterfront Station. Its proximity key is `Waterfront Station|transit`. Add one unscored home at the end, then `rank` with `with_display_rank` and `match_pct` with `listing_result_identity`. `url` is `https://www.realtor.ca/`. `regions.json` lists every region in `search_regions.py`. Write with sorted keys and `\n` line endings.
- [ ] **Step 4:** Run the script, then the test. Expected: PASS.
- [ ] **Step 5: Write the failing unit tests**

```ts
test.each([
  [2650, "for_rent", "$2,650"], [12500, "for_rent", "$12,500"], [879000, "for_sale", "$879K"],
  [1250000, "for_sale", "$1.25M"], [1000000, "for_sale", "$1M"], [999600, "for_sale", "$1M"],
] as const)("pin price %d %s", (price, type, out) => expect(formatPinPrice(price, type)).toBe(out));

test("wording follows rent or sale", () => {
  expect(formatPrice(2650, "for_rent")).toBe("$2,650 a month");
  expect(formatPrice(879000, "for_sale")).toBe("$879,000");
  expect([countLabel(1, "for_rent"), countLabel(7, "for_sale")]).toEqual(["1 home for rent", "7 homes for sale"]);
});

const item = (o: Partial<ChecklistItem>): ChecklistItem =>
  ({ id: "pets", name: "Pet-friendly", status: "met", group: "amenity", observed: "Yes", required: null, comparator: null, detail: null, ...o });

test("silence reads as not stated", () => {
  expect(criterionCell(item({ status: "unmet", observed: "No", detail: "Not mentioned in listing description" }))).toEqual({ tone: "unstated", text: "Not stated" });
  expect(criterionCell(item({ status: "unknown", observed: null }))).toEqual({ tone: "unstated", text: "Not stated" });
  expect(criterionCell(undefined)).toEqual({ tone: "unstated", text: "Not stated" });
});
test("the other statuses", () => {
  expect(criterionCell(item({ status: "unmet", observed: "No" }))).toEqual({ tone: "missed", text: "No" });
  expect(criterionCell(item({ status: "partial", group: "proximity", observed: "44 min" }))).toEqual({ tone: "close", text: "44 min" });
  expect(criterionCell(item({ status: "unknown", group: "proximity", observed: null }))).toEqual({ tone: "unstated", text: "Not available" });
});
test("columns are what was asked for; price and size have their own", () => {
  const ids = scorecardColumns(rent).map(c => c.id);
  expect(ids).toEqual(["beds", "proximity:Waterfront Station|transit", "parking", "balcony", "pets", "direction"]);
});
test("sorting keeps rank numbers and puts unknowns last", () => {
  const byTrip = sortHomes(rent, "commute");
  expect(byTrip.at(-1)!.proximity?.["Waterfront Station|transit"] ?? null).toBeNull();
  expect(sortHomes(rent, "match").at(-1)!.match_pct).toBeNull();
  expect(new Set(byTrip.map(h => h.rank)).size).toBe(rent.length);
  expect(rent[0].rank).toBe(1);
});
```

- [ ] **Step 6:** `npm test`. Expected: FAIL, modules missing. Implement the three files. Ties sort by rank. Run again. Expected: PASS.
- [ ] **Step 7: Commit** `feat(web): add sample homes scored by the real code`.

---

### Task 3: Opening a search, and the state both views share

**Files:**
- Create: `web/src/api/client.ts`, `web/src/sample/sample-client.ts`, `web/src/lib/workspace-state.ts`, `web/src/app/providers.tsx`, `web/src/app/search/page.tsx`, `web/src/app/search/[id]/{layout,page}.tsx`, `web/src/workspace/{workspace,header,results-bar,states}.tsx`, tests for the client and the state, `web/e2e/workspace.spec.ts`

**Interfaces:**
- Produces:

```ts
export interface SearchView { id: string; title: string; criteria: Criteria; fetch_fields: (keyof Criteria)[]; homes: Home[] | null; warnings: string[] }
// homes: null before the first search, [] when nothing matched
export type Stage = "prepare" | "search" | "commute" | "limits" | "rank";
export type RunEvent =
  | { type: "stage"; stage: Stage }
  | { type: "finished"; view: SearchView }
  | { type: "failed"; code: "source_unavailable" | "limit_reached"; run_id: string };
export interface SearchClient {
  list(): Promise<{ id: string; title: string }[]>;
  get(id: string): Promise<SearchView | null>;
  run(id: string, criteria: Criteria): AsyncIterable<RunEvent>;
  regions(): Promise<Region[]>;
}
useSearchClient(): SearchClient
createSampleClient(options?: { stageMs?: number }): SearchClient   // stageMs defaults to 700

type View = "map" | "scorecard"; type PinLabel = "rank" | "price" | "match"
interface WorkspaceState { view: View; pinLabel: PinLabel; sort: SortKey; selectedId: string | null; hotId: string | null }
workspaceReducer(state: WorkspaceState, action: WorkspaceAction): WorkspaceState
// actions: setView, setPinLabel, setSort, select{id}, hover{id|null}, homesChanged{ids}
```

Sample searches, listed on `/search` under "Sample homes". The first two are titled "Homes to rent" and "Homes to buy". Each id is a situation to look at, so no test switches are needed inside components:

| Id | Shows |
|---|---|
| `sample-rent`, `sample-buy` | Normal results |
| `sample-new` | First use: no homes yet |
| `sample-empty` | A search that found nothing |
| `sample-partial` | Results with the warning "Burnaby could not be searched. Showing Vancouver only." |
| `sample-down`, `sample-limit` | Results, and any new search fails with that code |
| `sample-100` | 100 rentals made by repeating and shifting the samples |

`run` filters the sample file by type, city, budget, bedrooms, bathrooms, size and den, renumbers, and updates `required` on the matching checklist items. It does not re-score. If the trip, facing or wishes changed it adds the warning "Sample homes are not re-scored when you change trips, facing or wishes."

- [ ] **Step 1: Write the failing tests**

```ts
test("switching view keeps everything else", () => {
  const s: WorkspaceState = { view: "map", pinLabel: "match", sort: "price", selectedId: "a", hotId: null };
  expect(workspaceReducer(s, { type: "setView", view: "scorecard" })).toEqual({ ...s, view: "scorecard" });
});
test("a home that left the results is replaced by the best one", () => {
  const s: WorkspaceState = { view: "map", pinLabel: "rank", sort: "match", selectedId: "gone", hotId: "gone" };
  expect(workspaceReducer(s, { type: "homesChanged", ids: ["b", "c"] })).toMatchObject({ selectedId: "b", hotId: null });
  expect(workspaceReducer(s, { type: "homesChanged", ids: [] })).toMatchObject({ selectedId: null });
});
test("a run reports five stages, then the result", async () => {
  const client = createSampleClient({ stageMs: 0 });
  const { criteria } = (await client.get("sample-rent"))!;
  const seen = await Array.fromAsync(client.run("sample-rent", { ...criteria, budget_max: 2600 }));
  expect(seen.map(e => e.type === "stage" ? e.stage : e.type)).toEqual(["prepare", "search", "commute", "limits", "rank", "finished"]);
  const { view } = seen.at(-1) as Extract<RunEvent, { type: "finished" }>;
  expect(view.homes!.every(h => h.price <= 2600)).toBe(true);
  expect(view.homes!.map(h => h.rank)).toEqual(view.homes!.map((_, i) => i + 1));
});
```

```ts
// e2e/workspace.spec.ts
test("a search opens with its count and says the homes are samples", async ({ page }) => {
  await page.goto("/search");
  await page.getByRole("link", { name: "Homes to buy" }).click();
  await expect(page).toHaveURL(/\/search\/sample-buy$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("10 homes for sale");
  await expect(page.getByText("Sample homes")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Sort by" })).toContainText("Best match");
});
test("an unknown search says so", async ({ page }) => {
  await page.goto("/search/nope");
  await expect(page.getByText("We can't find that search.")).toBeVisible();
});
test("each situation explains itself", async ({ page }) => {
  for (const [id, text] of [["sample-new", "Choose a city and the number of bedrooms to start."],
                            ["sample-empty", "No homes fit all of this."],
                            ["sample-partial", "Burnaby could not be searched. Showing Vancouver only."]]) {
    await page.goto(`/search/${id}`);
    await expect(page.getByText(text)).toBeVisible();
    await expectAccessible(page);
  }
});
```

- [ ] **Step 2:** `npm test` and `npm run e2e -- workspace`. Expected: FAIL.
- [ ] **Step 3: Implement.** The `[id]` layout reads cookies `hs_view` and `hs_pins` (defaults `map`, `rank`) and renders `<Workspace>`, so state survives opening `/listing/…` beneath it. TanStack Query holds the `SearchView`. Sort options are "Best match", "Lowest rent" or "Lowest price", and "Shortest trip" when any home has a trip time. An ESLint `no-restricted-imports` rule enforces the sample-folder boundary.
- [ ] **Step 4:** Run both again. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): open a sample search`.

---

### Task 4: The map and its pins

**Files:**
- Create: `web/src/lib/pins.ts` and test, `web/src/map/*`, `web/e2e/map.spec.ts`, `web/.env.example` (allow it in `web/.gitignore`, which skips `.env*`)
- Modify: `web/src/workspace/workspace.tsx`

**Interfaces:**
- Consumes: `Home`, `PinLabel`, `formatPinPrice` (Task 2), the workspace state (Task 3).
- Produces:

```ts
pinText(home: Home, label: PinLabel): string                   // "1" | "$2,650" | "94%" | "–" without a score
pinName(home: Home): string                                    // "Number 1, 1204 Victoria Dr, $2,650 a month, 94% match"
interface PlacedPin { id: string; x: number; y: number; mode: "label" | "dot" }
layoutPins(pins: { id: string; rank: number; x: number; y: number; width: number }[], selectedId: string | null): PlacedPin[]
<HomeMap homes label selectedId hotId onSelect={(id) => void} />
```

**Layout rule.** Place the selected pin first, then by rank. Labels are 34 px high and `width` wide, centred on their point. A pin whose box would touch a placed label becomes a dot with a 24 px target. A dot whose target would overlap a label or another dot moves to the nearest free 24 px slot along that label's bottom edge, left to right, then the next row down.

- [ ] **Step 1: Write the failing unit tests**

```ts
const at = (id: string, rank: number, x: number, y: number) => ({ id, rank, x, y, width: 60 });
const box = (p: PlacedPin) => p.mode === "label" ? { w: 60, h: 34 } : { w: 24, h: 24 };
const overlap = (a: PlacedPin, b: PlacedPin) =>
  Math.abs(a.x - b.x) < (box(a).w + box(b).w) / 2 && Math.abs(a.y - b.y) < (box(a).h + box(b).h) / 2;

test("the better-ranked home keeps its label", () => {
  const out = layoutPins([at("b", 2, 110, 100), at("a", 1, 100, 100)], null);
  expect(Object.fromEntries(out.map(p => [p.id, p.mode]))).toEqual({ a: "label", b: "dot" });
});
test("the selected home always keeps its label and its place", () => {
  const out = layoutPins([at("a", 1, 100, 100), at("b", 2, 110, 100)], "b");
  expect(out.find(p => p.id === "b")).toEqual({ id: "b", x: 110, y: 100, mode: "label" });
});
test("homes at one address each keep a clickable spot", () => {
  const out = layoutPins(["a", "b", "c", "d", "e"].map((id, i) => at(id, i + 1, 200, 200)), null);
  expect(out).toHaveLength(5);
  for (const a of out) for (const b of out) if (a !== b) expect(overlap(a, b)).toBe(false);
});
test("the match label shows a dash without a score, and the name always says everything", () => {
  const home = { ...rent[0], match_pct: null };
  expect(pinText(home, "match")).toBe("–");
  expect(pinName(home)).toBe(`Number 1, ${addressParts(home).street}, ${formatPrice(home.price, "for_rent")}, no match score`);
});
```

- [ ] **Step 2: Write the failing browser tests**

```ts
test("pins change label and are remembered", async ({ page }) => {
  await page.goto("/search/sample-buy");
  const first = page.getByRole("button", { name: /^Number 1,/ });
  await expect(first).toHaveText("1");
  await pinLabels(page).getByRole("radio", { name: "Price" }).click();
  await expect(first).toHaveText(/^\$\d{3}K$|^\$1(\.\d+)?M$/);
  await pinLabels(page).getByRole("radio", { name: "Match score" }).click();
  await expect(first).toHaveText(/^\d+%$/);
  await page.reload();
  await expect(first).toHaveText(/^\d+%$/);
});
test("homes without a location are counted", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByText("11 of 12 on map")).toBeVisible();
  await expect(pinLabels(page).getByRole("radio", { name: "Rent" })).toBeVisible();
});
test("arrow keys move between pins in rank order", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Number 1,/ }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("button", { name: /^Number 2,/ })).toBeFocused();
});
```

- [ ] **Step 3:** Run both. Expected: FAIL.
- [ ] **Step 4: Implement.** Each map supplies `project(lat, lng) → {x, y}` and redraws `<PinLayer>` when the camera moves. Pins are buttons sharing one Tab stop, with `aria-pressed` on the selected one. The selected pin is larger, ringed and blue.
  - `SimpleMap`: a flat projection fitted to the homes, with plain land colour and the note "Simplified map". No drawn coastline.
  - `GoogleMap`: used when `NEXT_PUBLIC_GOOGLE_MAPS_KEY` is set. Style it with an embedded JSON `styles` array in the spec's map colours and **no map ID**: Google advises against combining the two, and its own Advanced Markers require a map ID. Draw pins through an `OverlayView` in the `overlayMouseTarget` pane, positioned with `fromLatLngToDivPixel`.
  - Fit the camera to the homes when they change or the panel resizes, unless the user has moved the map. Selecting a home outside the visible area pans to it.
  - If Google fails to load or rejects the key, show `SimpleMap` with "The map could not load. Showing a simplified one." Look up Google's documented callback for a rejected key first.
  - The stand-in is for sample homes only. Google's terms tie its travel times to its own map, so add a comment saying that real results must use `GoogleMap`.
- [ ] **Step 5:** Run both. Expected: PASS. If the user has added a key, also open `/search/sample-rent` by hand and check colours, pins, dragging and zooming.
- [ ] **Step 6: Commit** `feat(web): add the map with rank, price and match pins`.

---

### Task 5: The Map view

**Files:**
- Create: `web/src/map-view/{map-view,photo-strip,selected-card}.tsx`, `web/src/components/{photo,criterion-mark}.tsx`, `web/e2e/map-view.spec.ts`
- Modify: `web/src/workspace/workspace.tsx`, `web/next.config.ts`

**Interfaces:**
- Consumes: `HomeMap` (Task 4), `criterionCell`, `sortHomes`, `factsLine` (Task 2).
- Produces: `<MapView homes listingType />`, `<Photo home sizes />`, `<CriterionMark tone />` whose accessible label is "Met", "Close", "Not met" or "Not stated".

- [ ] **Step 1: Write the failing tests**

```ts
const strip = (page: Page) => page.getByRole("list", { name: "Homes" });

test("a photo, its pin and the card always agree", async ({ page, isMobile }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Number 3,/ }).click();
  const third = strip(page).getByRole("button", { name: /^3\. / });
  await expect(third).toHaveAttribute("aria-pressed", "true");
  await expect(third).toBeInViewport();
  if (isMobile) return; // on a phone a tap on a strip photo opens its details: Task 7
  await expect(page.getByRole("region", { name: "Selected home" }).getByRole("heading")).toHaveText(/^3\. /);
  await strip(page).getByRole("button", { name: /^2\. / }).click();
  await expect(page.getByRole("button", { name: /^Number 2,/ })).toHaveAttribute("aria-pressed", "true");
});
test("sorting reorders the strip without renumbering", async ({ page }) => {
  await page.goto("/search/sample-rent");
  const first = strip(page).getByRole("button").first();
  const name = await first.textContent();
  await page.getByRole("combobox", { name: "Sort by" }).click();
  await page.getByRole("option", { name: "Lowest rent" }).click();
  await expect(first).not.toHaveText(name!);
  await expect(strip(page).getByRole("button", { name: /^1\. / })).toHaveText(name!);
});
test("a missing photo has a plain placeholder", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByText("No photo").first()).toBeVisible();
});
```

- [ ] **Step 2:** `npm run e2e -- map-view`. Expected: FAIL.
- [ ] **Step 3: Implement the laptop layout.** The map fills the page. The card is cut into its lower-left corner at 390 px wide: number and street, locality and facts, up to three reasons with marks (trip first, then amenities), price and match. The strip runs beneath with the count and sort at its left. The card's "See details" button arrives with Task 7.
- [ ] **Step 4: Implement the phone layout.** The map sits above a 178 px swipe strip, with no card. Selecting a pin scrolls its home into view.
- [ ] **Step 5: Photos.** `Photo` accepts only `https://cdn.realtor.ca` and local `/sample/` paths. Anything else, or a failed load, shows the placeholder. Use `next/image` with `unoptimized`, so our server keeps no copies of listing photos. Inside a button the photo and its placeholder are hidden from screen readers, so the button's name starts with the home's number.
- [ ] **Step 6:** Run again. Expected: PASS. Take laptop and phone screenshots, compare with the mockup, and fix what looks worse.
- [ ] **Step 7: Commit** `feat(web): add the Map view`.

---

### Task 6: The Scorecard view and the view switch

**Files:**
- Create: `web/src/scorecard/{scorecard,scorecard-blocks}.tsx`, `web/e2e/scorecard.spec.ts`
- Modify: `web/src/workspace/{workspace,header}.tsx`

**Interfaces:**
- Consumes: `scorecardColumns`, `criterionCell` (Task 2), `HomeMap` (Task 4), `setView` (Task 3).
- Produces: `<Scorecard homes listingType />`; the **Map | Scorecard** switch, in the header on a laptop and in the bottom bar on a phone.

- [ ] **Step 1: Write the failing tests**

```ts
test("switching keeps the sort, selection and labels, and never searches", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await pinLabels(page).getByRole("radio", { name: "Match score" }).click();
  await page.getByRole("button", { name: /^Number 4,/ }).click();
  await page.getByRole("combobox", { name: "Sort by" }).click();
  await page.getByRole("option", { name: "Lowest rent" }).click();
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await expect(page.getByRole("combobox", { name: "Sort by" })).toContainText("Lowest rent");
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await page.getByRole("radio", { name: "Map", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Number 4,/ })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: /^Number 4,/ })).toHaveText(/%$/);
});
test("the table has the columns that were asked for", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await expect(page.getByRole("columnheader")).toHaveText(["Home", "Match", "Rent", "Bedrooms", "Transit to Waterfront Station", "Parking", "Balcony", "Pet-friendly", "Facing", "Size"]);
  await page.getByRole("row").nth(3).hover();
  await expect(page.locator("[data-hot=true]")).toHaveCount(1);
});
test("on a phone each home is a block with every criterion", async ({ page, isMobile }) => {
  test.skip(!isMobile);
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  const block = page.getByRole("article").first();
  for (const name of ["Transit to Waterfront Station", "Balcony", "Pet-friendly", "Facing", "Size"]) await expect(block.getByText(name)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
```

- [ ] **Step 2:** `npm run e2e -- scorecard`. Expected: FAIL.
- [ ] **Step 3: Implement the table** with TanStack Table 9 (`useTable`, `tableFeatures({})`, columns in stable memos). It differs from version 8: read `node_modules/@tanstack/react-table/skills/getting-started/SKILL.md` first. Use a real `<table>`, a fixed header row and Home column, and sideways scrolling in a focusable region. The match cell is a percentage with a blue bar. The price cell adds "Over your limit" when the budget item is partial or unmet. The small map is 350 px wide at the right.
- [ ] **Step 4: Implement the phone blocks**, without the map.
- [ ] **Step 5:** Run again. Expected: PASS. Compare screenshots with the mockup.
- [ ] **Step 6: Commit** `feat(web): add the Scorecard view and the switch`.

---

### Task 7: Listing details

**Files:**
- Create: `web/src/details/{details,score-breakdown,criteria-list}.tsx`, `web/src/lib/safe-url.ts` and test, `web/src/app/search/[id]/listing/[listingId]/page.tsx`, `web/e2e/details.spec.ts`
- Modify: `web/src/workspace/workspace.tsx`, `web/src/map-view/*`, `web/src/scorecard/*`

**Interfaces:**
- Consumes: `criterionCell`, `formatPrice`, `ageLabel` (Task 2), `Photo`, `CriterionMark` (Task 5).
- Produces: `listingUrl(raw: string): string | null`, which returns only `https` addresses on `realtor.ca` or `www.realtor.ca`.

- [ ] **Step 1: Write the failing tests**

```ts
test.each([["https://www.realtor.ca/x", true], ["http://www.realtor.ca/x", false], ["https://realtor.ca.evil.com/", false],
           ["javascript:alert(1)", false], ["", false]])("listing url %s", (raw, ok) => expect(listingUrl(raw) !== null).toBe(ok));

test("listing text and links are not trusted", () => {
  render(<Details home={{ ...rent[0], description: "<img src=x onerror=alert(1)> **Bright**", url: "https://evil.example/" }} />);
  expect(screen.getByText("<img src=x onerror=alert(1)> **Bright**")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /original listing/i })).toBeNull();
});
test("an unscored home says why there is no breakdown", () => {
  render(<Details home={{ ...rent[0], match_pct: null, score_breakdown: null }} />);
  expect(screen.getByText("This home has no match score.")).toBeInTheDocument();
});
```

```ts
test("details open at their own address and close back to where you were", async ({ page, isMobile }) => {
  await page.goto("/search/sample-rent");
  if (isMobile) await page.getByRole("list", { name: "Homes" }).getByRole("button", { name: /^2\. / }).click();
  else { await page.getByRole("button", { name: /^Number 2,/ }).click(); await page.getByRole("link", { name: "See details" }).click(); }
  await expect(page).toHaveURL(/\/listing\//);
  const panel = page.getByRole("region", { name: "Listing details" });
  await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();
  await expect(panel.getByText(/^Meets \d of \d things you asked for$/)).toBeVisible();
  await expect(panel.getByText("Listed by Sample Brokerage")).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/sample-rent$/);
  await expect(panel).toBeHidden();
});
test("an unknown home says so and keeps the results", async ({ page }) => {
  await page.goto("/search/sample-rent/listing/nope");
  await expect(page.getByText("That home is not in these results.")).toBeVisible();
  await page.getByRole("button", { name: "Close details" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("12 homes for rent");
});
```

- [ ] **Step 2:** Run `npm test` and `npm run e2e -- details`. Expected: FAIL.
- [ ] **Step 3: Implement.** Order: photo, price, address and facts, "Ranked 2 with a 91% match" and its parts, "Meets 5 of 8 things you asked for" and the list with each limit, such as "19 min, up to 40 min", trip times, "From the listing", brokerage, "View original listing" in a new tab. Lot size and ownership show when present. Parts are named "Price, size, beds, baths", "Location and commute", "Building and unit features", "Facing" and "Wishes". A part without a score reads "Not scored".
  - Laptop: a 390 px panel at the right. In Map view the map shrinks and the card hides. In Scorecard the panel covers the small map, and selecting a row opens it. While it is open, selecting another home changes it.
  - Phone: a full page with a Back control. Opening from the strip or a block goes straight here.
  - Closing returns focus to what opened it. The browser's Back button closes it too.
- [ ] **Step 4:** Run both again. Expected: PASS. Compare screenshots with the mockup.
- [ ] **Step 5: Commit** `feat(web): add listing details`.

---

### Task 8: The search form, progress and failures

**Files:**
- Create: `web/src/lib/draft.ts` and test, `web/src/search-form/{search-form,city-picker,more-fields,search-progress}.tsx`, `web/src/workspace/use-run.ts`, `web/e2e/search.spec.ts`
- Modify: `web/src/workspace/{workspace,states}.tsx`

**Interfaces:**
- Consumes: `SearchClient.run`, `regions`, `RunEvent` (Task 3), `Criteria` (Task 2).
- Produces:

```ts
interface Draft { criteria: Criteria; budgets: Record<ListingType, number | null> }
startDraft(criteria: Criteria): Draft                          // the other type's budget starts empty
changeType(draft: Draft, type: ListingType): Draft
plannedAction(draft: Criteria, view: SearchView): "none" | "search" | "rerank"
draftProblems(draft: Criteria): string[]
useRun(id: string): { stage: Stage | null; failure: "source_unavailable" | "limit_reached" | null; start(c: Criteria): void }
```

- [ ] **Step 1: Write the failing unit tests**

```ts
test("rent and sale budgets are kept apart", () => {
  const buy = changeType(startDraft({ ...rentCriteria, budget_max: 2900 }), "for_sale");
  expect(buy.criteria.budget_max).toBeNull();
  buy.criteria.budget_max = 900000; buy.budgets.for_sale = 900000;
  expect(changeType(buy, "for_rent").criteria.budget_max).toBe(2900);
});
test("the button knows what it will do", () => {
  const c = rentView.criteria;
  expect(plannedAction(c, rentView)).toBe("none");
  expect(plannedAction({ ...c, qualitative_preferences: "quiet" }, rentView)).toBe("rerank");
  expect(plannedAction({ ...c, qualitative_preferences: "quiet", budget_max: 2500 }, rentView)).toBe("search");
  expect(plannedAction({ ...c, cities: [...c.cities].reverse() }, rentView)).toBe("none");
  expect(plannedAction(c, { ...rentView, homes: null })).toBe("search");
});
test("what is missing is said in words", () => {
  expect(draftProblems({ ...rentView.criteria, cities: [], min_bedrooms: null })).toEqual(["Choose at least one city.", "Choose the fewest bedrooms you need."]);
  expect(draftProblems({ ...rentView.criteria, cities: Array.from({ length: 26 }, (_, i) => `C${i}`) })).toEqual(["Choose 25 cities or fewer."]);
  expect(draftProblems({ ...rentView.criteria, min_bedrooms: 3, max_bedrooms: 2 })).toEqual(["The most bedrooms is less than the fewest."]);
});
```

- [ ] **Step 2: Write the failing browser tests.** `openForm(page)` opens the full-screen form on a phone and does nothing on a laptop.

```ts
test("changing to Buy searches again, and earlier homes stay labelled until then", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByRole("radio", { name: "Buy" }).click();
  await page.getByLabel("Price up to").fill("900000");
  await page.getByRole("button", { name: "Search 2 cities" }).click();
  await expect(page.getByRole("progressbar", { name: "Searching" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("12 homes for rent");
  await expect(page.getByText("These are your earlier results.")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/homes for sale$/);
  await expect(pinLabels(page).getByRole("radio", { name: "Price" })).toBeVisible();
});
test("a metro opens a city checklist before anything is searched", async ({ page }) => {
  await page.goto("/search/sample-new");
  await openForm(page);
  await page.getByRole("button", { name: /^Where/ }).click();
  await page.getByRole("button", { name: "Metro Vancouver" }).click();
  await expect(page.getByRole("checkbox", { name: "Burnaby" })).toBeChecked();
  await page.getByRole("checkbox", { name: "Burnaby" }).click();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});
test("wishes only update the ranking", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByRole("button", { name: "More" }).click();
  await page.getByLabel("Anything else").fill("quiet street");
  await expect(page.getByRole("button", { name: "Update ranking" })).toBeVisible();
});
for (const [id, message] of [["sample-down", "We could not reach the listing source. Your earlier homes are still here. Try again in a few minutes."],
                             ["sample-limit", "You have used today's searches. You can still sort, switch views and update the ranking."]])
  test(`a failed search keeps the earlier homes and the edits: ${id}`, async ({ page }) => {
    await page.goto(`/search/${id}`);
    await openForm(page);
    await page.getByLabel("Rent up to").fill("2500");
    await page.getByRole("button", { name: /^Search/ }).click();
    await expect(page.getByRole("alert").filter({ hasText: message })).toBeVisible(); // Next.js has an alert of its own
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("12 homes for rent");
    await openForm(page);
    await expect(page.getByLabel("Rent up to")).toHaveValue(/2,?500/);
  });
```

- [ ] **Step 3:** Run `npm test` and `npm run e2e -- search`. Expected: FAIL.
- [ ] **Step 4: Implement.** Where offers the metros and their cities, and a typed city outside those lists can be added, such as "Kelowna, BC". The bar holds Rent or Buy, Where, "Rent up to" or "Price up to", Bedrooms, and More. More holds most bedrooms, baths, den, size, trips, facing and "Anything else". Trips is a text box with the example "40 min by transit to Waterfront Station", because that is what the existing code reads. The button appears only when `plannedAction` is not "none". It reads "Search 1 city", "Search 2 cities" or "Update ranking", and plain "Search" before a city is chosen. Pressing it with a problem shows the message and moves focus to the field.
  - Progress names the five stages "Preparing", "Searching listings", "Working out trips", "Applying trip limits" and "Ranking". The button is off while a run is going; the fields stay editable.
  - Finishing keeps later edits and announces the new count to screen readers once. On a phone the form closes when a run starts, and progress shows above the results.
- [ ] **Step 5:** Run both again. Expected: PASS.
- [ ] **Step 6: Commit** `feat(web): add the search form, progress and failure messages`.

---

### Task 9: Whole-app checks

**Files:**
- Create: `web/e2e/quality.spec.ts`
- Modify: `docs/architecture.md` (one row for `web/`), `README.md`

- [ ] **Step 1: Write the tests.** They may pass at once; they guard the whole rather than drive one part.
  - `expectAccessible` on both views, details, the open form and each sample search.
  - Keyboard only: open a search, switch to Scorecard, open a home, close it, change the rent and search.
  - At 200% text size and at 320 px wide, no text is cut off and the page does not scroll sideways.
  - No visible text is under 13 px, and with reduced motion on nothing animates.
  - Speed, `sample-100` on the phone project, with processor slowed 4× and network at 9 Mbps and 170 ms: the first home in the strip can be tapped within 2.5 seconds. Scrolling 100 Scorecard blocks has no frame over 100 ms. Take the middle of three runs.
- [ ] **Step 2:** Run `npm run check`, `npm test` and `npm run e2e`. Expected: all pass. If a speed target is missed, find the cause first; render only visible rows if the count is to blame.
- [ ] **Step 3:** From the repository root run `python -m pytest -q`. Expected: only the known failure, `test_all_declared_icon_files_exist`.
- [ ] **Step 4:** Put laptop and phone screenshots of every state beside the mockup and list the differences. Fix the unintended ones.
- [ ] **Step 5: Commit** `test(web): check access, speed and layout across the app`.

## After the last task

Show the user the running app at `http://localhost:3100/search`, saying plainly that the homes are samples and that `http://localhost:8501` is still Streamlit. Ask for their comments on both views before the service is planned.

Check by hand, and say if any could not be done: a screen-reader pass over both views, and the Google map if a key was added.
