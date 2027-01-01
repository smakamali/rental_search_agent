import type { SortKey } from "./sort";

export const VIEWS = ["map", "scorecard"] as const;
export type View = (typeof VIEWS)[number];
export const PIN_LABELS = ["rank", "price", "match"] as const;
export type PinLabel = (typeof PIN_LABELS)[number];

/** Where the remembered choices are kept until there are accounts. */
export const COOKIES = { view: "hs_view", pinLabel: "hs_pins" } as const;

export interface WorkspaceState {
  view: View;
  pinLabel: PinLabel;
  sort: SortKey;
  selectedId: string | null;
  /** The home being pointed at, to light up its pin. */
  hotId: string | null;
}

export type WorkspaceAction =
  | { type: "setView"; view: View }
  | { type: "setPinLabel"; pinLabel: PinLabel }
  | { type: "setSort"; sort: SortKey }
  | { type: "select"; id: string }
  | { type: "hover"; id: string | null }
  /** `ids` best first. */
  | { type: "homesChanged"; ids: string[] };

export function workspaceReducer(state: WorkspaceState, action: WorkspaceAction): WorkspaceState {
  switch (action.type) {
    case "setView":
      return { ...state, view: action.view };
    case "setPinLabel":
      return { ...state, pinLabel: action.pinLabel };
    case "setSort":
      return { ...state, sort: action.sort };
    case "select":
      return { ...state, selectedId: action.id };
    case "hover":
      return { ...state, hotId: action.id };
    case "homesChanged": {
      const kept = state.selectedId !== null && action.ids.includes(state.selectedId);
      return { ...state, selectedId: kept ? state.selectedId : (action.ids[0] ?? null), hotId: null };
    }
  }
}
