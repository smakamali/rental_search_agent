/**
 * The shape of what the service will send. Names follow `rental_search_agent.models.Listing`.
 * These are written by hand until they can be generated from the service's own description.
 */
export type ListingType = "for_rent" | "for_sale";
export type CriterionStatus = "met" | "partial" | "unmet" | "unknown";
export type ComponentKey = "structural" | "proximity" | "amenity" | "direction" | "semantic";

export interface ChecklistItem {
  id: string;
  name: string;
  status: CriterionStatus;
  group: "structural" | "proximity" | "amenity" | "direction";
  observed: string | null;
  required: string | null;
  comparator: string | null;
  detail: string | null;
}

export interface Trip {
  distance_km: number | null;
  duration_min: number | null;
}

export interface Home {
  id: string;
  rank: number;
  /** The overall score as shown everywhere. Python works it out, because it rounds halves differently. */
  match_pct: number | null;
  listing_type: ListingType;
  address: string;
  postal_code: string | null;
  price: number;
  url: string;
  photo_url: string | null;
  bedrooms: number;
  bedrooms_display: string | null;
  bathrooms: number | null;
  sqft: number | null;
  description: string | null;
  latitude: number | null;
  longitude: number | null;
  house_category: string | null;
  ownership_category: string | null;
  lot_size: string | null;
  parking_spaces: number | null;
  listing_age_hours: number | null;
  brokerage_name: string | null;
  /** Keyed by "place|mode". */
  proximity: Record<string, Trip | null> | null;
  score_breakdown: { components: Record<ComponentKey, number | null>; checklist: ChecklistItem[] } | null;
}

export interface Criteria {
  listing_type: ListingType;
  cities: string[];
  budget_max: number | null;
  min_bedrooms: number | null;
  max_bedrooms: number | null;
  min_bathrooms: number | null;
  min_sqft: number | null;
  require_den: boolean;
  proximity_preferences: string;
  preferred_directions: string[];
  qualitative_preferences: string;
}

export interface Region {
  name: string;
  cities: { label: string; search_location: string }[];
}
