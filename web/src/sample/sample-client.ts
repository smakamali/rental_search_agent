/**
 * Stands in for the service. It shows made-up homes and never goes online. Each search is a
 * situation to look at, so the screens themselves need no test switches.
 */
import type { ChatMessage, FailureCode, RunEvent, SearchClient, SearchView, Stage } from "@/api/client";
import type { ChatItem, ChecklistItem, Criteria, Home, ListingType, Region, Route, Summary } from "@/api/types";
import { money } from "@/lib/format";
import criteriaJson from "./criteria.json";
import regionsJson from "./regions.json";
import rentJson from "./rent.json";
import saleJson from "./sale.json";

const HOMES: Record<ListingType, Home[]> = {
  for_rent: rentJson as unknown as Home[],
  for_sale: saleJson as unknown as Home[],
};
const RENT = criteriaJson.rent as Criteria;
const SALE = criteriaJson.sale as Criteria;
const FETCH_FIELDS: SearchView["fetch_fields"] = [
  "listing_type",
  "cities",
  "budget_max",
  "min_bedrooms",
  "max_bedrooms",
  "min_bathrooms",
  "min_sqft",
];
const STAGES: Stage[] = ["prepare", "search", "commute", "limits", "rank"];
const NOT_RESCORED = "Sample homes are not re-scored when you change trips, facing or wishes.";

const renumber = (homes: Home[]) => homes.map((home, i) => ({ ...home, rank: i + 1 }));

/** 100 rentals, made by repeating the samples a little way apart. */
function hundred(): Home[] {
  const homes = Array.from({ length: 100 }, (_, i) => {
    const home = HOMES.for_rent[i % HOMES.for_rent.length];
    const round = Math.floor(i / HOMES.for_rent.length);
    return {
      ...home,
      id: `${home.id}-${i}`,
      address: round ? `${100 + round} ${home.address}` : home.address,
      price: (home.price ?? 0) + round * 15,
      match_pct: home.match_pct === null ? null : Math.max(0, home.match_pct - round * 2),
      latitude: home.latitude === null ? null : home.latitude + Math.sin(i * 2.4) * 0.0035 * round,
      longitude: home.longitude === null ? null : home.longitude + Math.cos(i * 2.4) * 0.006 * round,
    };
  });
  return renumber(homes.sort((a, b) => (b.match_pct ?? -1) - (a.match_pct ?? -1)));
}

type Sample = SearchView;

const view = (id: string, title: string, criteria: Criteria, homes: Home[] | null, change: Partial<SearchView> = {}): Sample => ({
  id,
  title,
  version: 1,
  asked: null,
  criteria,
  fetch_fields: FETCH_FIELDS,
  homes,
  warnings: [],
  needs: null,
  can_rerank: Boolean(homes?.length),
  expired: false,
  active_run: null,
  saved: false,
  searched_at: homes && "2027-01-01T12:00:00Z",
  narrowed: [],
  conversation: [],
  unsent: null,
  defaults: null,
  budgets: { for_rent: null, for_sale: null },
  ...change,
});

const NOTHING: Criteria = { ...RENT, cities: [], budget_max: null, min_bedrooms: null, min_sqft: null, proximity_preferences: "", preferred_directions: [], qualitative_preferences: "" };

const inCity = (home: Home, cities: string[]) => cities.some((city) => home.address.includes(`, ${city.split(",")[0]},`));

function startingSearches(): Sample[] {
  const vancouver = renumber(HOMES.for_rent.filter((home) => inCity(home, ["Vancouver"])));
  return [
    view("sample-rent", "Homes to rent", RENT, HOMES.for_rent),
    view("sample-buy", "Homes to buy", SALE, HOMES.for_sale),
    view("sample-100", "100 homes to rent", RENT, hundred()),
    view("sample-new", "A new search", NOTHING, null),
    view("sample-empty", "A search with no results", { ...RENT, budget_max: 900 }, []),
    view("sample-partial", "A search that missed a city", RENT, vancouver, { warnings: ["Burnaby could not be searched. Showing Vancouver only."] }),
    view("sample-expired", "When homes have been removed", RENT, null, { expired: true }),
    view("sample-down", "When the listing source is down", RENT, HOMES.for_rent),
    view("sample-limit", "When today's searches are used up", RENT, HOMES.for_rent),
  ];
}
const FAILURES: Record<string, { code: FailureCode; after: Stage }> = {
  "sample-down": { code: "source_unavailable", after: "search" },
  "sample-limit": { code: "limit_reached", after: "prepare" },
};

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** The limits shown beside each criterion follow the new search. Scores are left alone. */
function withLimits(home: Home, criteria: Criteria): Home {
  if (!home.score_breakdown) return home;
  const limits: Record<string, string | null> = {
    budget: criteria.budget_max === null ? null : money(criteria.budget_max),
    beds: criteria.min_bedrooms === null ? null : String(criteria.min_bedrooms),
    sqft: criteria.min_sqft === null ? null : `${criteria.min_sqft} sq ft`,
  };
  const checklist = home.score_breakdown.checklist.flatMap((item): ChecklistItem[] => {
    if (!(item.id in limits)) return [item];
    const required = limits[item.id];
    if (required === null) return [];
    return [{ ...item, required, status: item.status === "unknown" ? "unknown" : "met" }];
  });
  return { ...home, score_breakdown: { ...home.score_breakdown, checklist } };
}

function search(c: Criteria): Home[] {
  const fits = (home: Home) =>
    inCity(home, c.cities) &&
    (c.budget_max === null || (home.price ?? 0) <= c.budget_max) &&
    (c.min_bedrooms === null || home.bedrooms >= c.min_bedrooms) &&
    (c.max_bedrooms === null || home.bedrooms <= c.max_bedrooms) &&
    (c.min_bathrooms === null || home.bathrooms === null || home.bathrooms >= c.min_bathrooms) &&
    (c.min_sqft === null || home.sqft === null || home.sqft >= c.min_sqft) &&
    (!c.require_den || Boolean(home.bedrooms_display?.includes("+")));
  return renumber(HOMES[c.listing_type].filter(fits).map((home) => withLimits(home, c)));
}

const item = (id: string, kind: ChatItem["kind"], text: string, more: Partial<ChatItem> = {}): ChatItem => ({
  id,
  kind,
  text,
  choices: [],
  multiple: false,
  answer: null,
  ...more,
});

/** What the pretend assistant does with a few kinds of request. */
function reply(before: Sample, words: string): { step?: string; text: string; note?: string; change?: Partial<Sample>; ask?: string[] } {
  const amount = /\$\s?([\d,]+)/.exec(words);
  if (amount) {
    const criteria = { ...(before.homes ? before.criteria : RENT), budget_max: Number(amount[1].replaceAll(",", "")) };
    const homes = search(criteria);
    const note = `Search changed. ${criteria.listing_type === "for_rent" ? "Rent" : "Price"} up to ${money(criteria.budget_max)}.`;
    return { step: "Searching listings", text: `**${homes.length} homes** fit. Number 1 is at ${homes[0]?.address ?? "no address"}.`, note, change: { criteria, homes, can_rerank: homes.length > 0 } };
  }
  if (/apartment/i.test(words) && before.homes) {
    const homes = before.homes.filter((home) => home.house_category === "Apartment");
    return { step: "Narrowing the homes", text: `${homes.length} of them are apartments.`, change: { homes: renumber(homes), narrowed: ["Apartment only"] } };
  }
  if (/compare|best/i.test(words) && before.homes) {
    return { text: before.homes.slice(0, 3).map((home, i) => `${i + 1}. **${home.address.split(",")[0]}**: ${money(home.price ?? 0)}, ${home.match_pct ?? 0}% match`).join("\n") };
  }
  if (/help/i.test(words)) return { text: "What matters most to you?", ask: ["A short trip to work", "A low price", "More space"] };
  return { text: "This is a sample, so I only know a few answers. Try “up to $2,500”, “show only apartments” or “compare the best three”." };
}

const SUMMARY: Summary = {
  text: "A sample summary. With the service, the model reads the listing and says in a few sentences what stands out for you.",
  matches: ["Fits your budget", "Enough bedrooms"],
  gaps: ["The listing does not mention pets"],
};
const ROUTE: Route = {
  minutes: 22,
  parts: [
    { mode: "walk", minutes: 5, line: null, from_stop: null, to_stop: null, path: [] },
    { mode: "transit", minutes: 14, line: "Expo Line", from_stop: "Commercial", to_stop: "Waterfront", path: [] },
    { mode: "walk", minutes: 3, line: null, from_stop: null, to_stop: null, path: [] },
  ],
};

export function createSampleClient({ stageMs = 700 }: { stageMs?: number } = {}): SearchClient {
  const searches = new Map(startingSearches().map((s) => [s.id, s]));
  const stopped = new Set<string>();
  let count = 0;
  const wait = () => new Promise((done) => setTimeout(done, stageMs));

  return {
    list: async () =>
      [...searches.values()].map(({ id, title, saved, criteria, homes, expired }) => ({
        id,
        title,
        saved,
        criteria,
        home_count: homes?.length ?? null,
        expired,
        updated_at: "2027-01-01T12:00:00Z",
      })),
    create: async () => {
      const id = `sample-new-${++count}`;
      searches.set(id, view(id, "A new search", NOTHING, null));
      return id;
    },
    cancel: async (runId) => void stopped.add(runId),
    async *follow() {}, // nothing here runs without the page
    get: async (id) => searches.get(id) ?? null,
    regions: async () => regionsJson as Region[],
    summary: async () => {
      await wait();
      return SUMMARY;
    },
    route: async () => {
      await wait();
      return ROUTE;
    },
    update: async (id, change) => void searches.set(id, { ...searches.get(id)!, ...change }),
    remove: async (id) => void searches.delete(id),
    exportUrl: () => null,
    account: null,
    async *send({ id }, message: ChatMessage, signal): AsyncGenerator<RunEvent> {
      const before = searches.get(id);
      if (!before) throw new Error(`No search ${id}`);
      const runId = `sample-run-${++count}`;
      const words = "text" in message ? message.text : message.selected.join(", ");
      yield { type: "started", runId };
      await wait();
      if (id === "sample-down" || stopped.has(runId)) {
        const view = { ...before, unsent: words };
        return yield { type: "failed", failure: { code: stopped.has(runId) ? "cancelled" : "assistant_unavailable", runId }, view };
      }
      const { step, text, note, change, ask } = reply(before, words);
      if (step) {
        yield { type: "step", seq: 1, label: step };
        await wait();
        yield { type: "stepDone", seq: 1, ok: true };
      }
      for (const word of ask ? [] : text.split(/(?<= )/)) {
        yield { type: "text", text: word };
        await new Promise((done) => setTimeout(done, stageMs / 20));
        if (signal?.aborted) return;
      }
      const earlier = before.conversation.map((said) => (message.questionId === said.id ? { ...said, answer: [words] } : said));
      const conversation = [...earlier];
      const add = (...more: Parameters<typeof item> extends [string, ...infer Rest] ? Rest : never) => conversation.push(item(`${runId}-${conversation.length}`, ...more));
      if (!message.questionId) add("user", words);
      if (ask) add("question", text, { choices: ask });
      else add("assistant", text);
      if (note) add("note", note);
      const after: Sample = { ...before, ...change, version: before.version + 1, conversation, unsent: null };
      searches.set(id, after);
      yield { type: "finished", view: after };
    },
    async *run({ id }, criteria, _action, signal, again): AsyncGenerator<RunEvent> {
      const before = searches.get(id);
      if (!before) throw new Error(`No search ${id}`);
      const fetches = again || before.homes === null || FETCH_FIELDS.some((key) => !same(criteria[key], before.criteria[key]));
      const runId = `sample-run-${++count}`;
      const fail = (code: FailureCode): RunEvent => ({ type: "failed", failure: { code, runId, scope: "user", needed: 2, left: 0 }, view: before });
      yield { type: "started", runId };
      const failure = fetches ? FAILURES[id] : undefined;
      for (const stage of fetches ? STAGES : (["rank"] as const)) {
        yield { type: "stage", stage };
        await wait();
        if (signal?.aborted) return;
        if (stopped.has(runId)) return yield fail("cancelled");
        if (failure?.after === stage) return yield fail(failure.code);
      }
      const unscored = (["proximity_preferences", "preferred_directions", "qualitative_preferences"] as const).some(
        (key) => !same(criteria[key], (criteria.listing_type === "for_rent" ? RENT : SALE)[key]),
      );
      const fresh = fetches || criteria.require_den !== before.criteria.require_den;
      const homes = fresh ? search(criteria) : before.homes;
      const after: Sample = {
        ...before,
        version: before.version + 1,
        criteria,
        homes,
        can_rerank: Boolean(homes?.length),
        expired: false,
        narrowed: [],
        searched_at: fetches ? new Date().toISOString() : before.searched_at,
        warnings: unscored ? [NOT_RESCORED] : [],
      };
      searches.set(id, after);
      yield { type: "finished", view: after };
    },
  };
}
