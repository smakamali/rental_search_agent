/** Today's names for what the service sends. `npm run types` reads them from `openapi.json`. */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Criteria = Schemas["Criteria"];
export type Home = Schemas["Home"];
export type Region = Schemas["Region"];
export type Trip = Schemas["Trip"];
export type ChecklistItem = Schemas["ChecklistItem"];
export type ChatItem = Required<Schemas["ChatItem"]>;
export type Summary = Schemas["Summary"];
export type SummaryAnswer = Schemas["SummaryAnswer"];
export type Route = Schemas["Route"];
export type Account = Schemas["Account"];
export type Me = Schemas["Me"];
export type Health = Schemas["Health"];
export type Problem = Schemas["Problem"];

export type ListingType = Criteria["listing_type"];
export type CriterionStatus = ChecklistItem["status"];
export type ComponentKey = keyof Schemas["ScoreComponents"];

export type SearchView = Omit<Schemas["SearchView"], "fetch_fields" | "conversation" | "budgets"> & {
  fetch_fields: (keyof Criteria)[];
  conversation: ChatItem[];
  budgets: Record<ListingType, number | null>;
};
export type SearchSummary = Schemas["SearchSummary"];
