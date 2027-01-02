# Architecture

This document describes how the Property Search Assistant is structured. Product scope and surfaces are in [overview.md](overview.md). Tool contracts are summarized in [tools.md](tools.md).

## Layers

```text
┌─────────────────────────────────────────────────────────────┐
│  Presentation                                                │
│  streamlit_app · streamlit_results · streamlit_analysis      │
│  client (CLI) · MCP hosts                                    │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  Agent orchestration                                         │
│  client.run_agent_step_events · agent.flow_instructions      │
│  AGENT_TOOLS → run_tool() (in-process for UI/CLI)            │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  Domain                                                      │
│  adapter · preference_apply · filtering · proximity*         │
│  match_scoring · search_regions · preference_* · summarizer  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  Backends & external APIs                                    │
│  Apify → REALTOR.CA · OpenRouter/OpenAI · Google Maps/Cal    │
└─────────────────────────────────────────────────────────────┘
```

**UI and CLI do not speak MCP over the network.** They call the same Python functions the MCP server wraps. MCP is for external agent hosts only.

## End-to-end data flow

### Chat-driven search

1. User message is appended to the conversation. The system prompt includes today’s date, `agent.flow_instructions()`, and a block of stored Search Preferences when present.
2. The LLM may call tools in rounds via `run_agent_step_events` (OpenAI-compatible chat completions with tool calling).
3. Geography: metro name → `expand_search_region` → `ask_user` multi-select → `location: [cities]`.
4. `rental_search` → capability checks (guest scrape / multi-city) → `adapter.search`:
   - one city → `ApifyRealtorCaBackend.search`
   - many cities → thread pool (`APIFY_MAX_CONCURRENT`) → merge/dedupe by listing id
5. After a successful scrape with listings, **`apply_search_preferences`** runs in code (not as an LLM-chosen chain):
   - structural `filter_listings`
   - parse / geocode / enrich proximity when proximity text is set
   - `score_listings_by_preferences` → sort by `match_score`
   - assign 1-based `rank` for table, map, and “listing N” references
6. Synthetic tool messages inject the applied listings so the model sees the ranked set.
7. `summarize_listings` → model writes a bullet summary; Streamlit binds `display_list` / related session state.
8. Refine: reductive filters operate on the current display set; relaxing within scrape bounds restores from the enriched master; criteria outside the last scrape require a new `rental_search`.

### Sidebar Search

`prepare_sidebar_search` (via preference apply helpers): if location / listing type / structural scrape keys changed → new scrape + pipeline; otherwise **re-rank only** on the existing master list.

### Analyze listing

UI triggers `listing_analysis` with stored prefs, chat criteria, and optional proximity rules; optional chat summary for conversation context.

## Listing state

| Concept | Meaning |
|---------|---------|
| **Search master** | Raw listings from the last successful `rental_search` (recoverable corpus). |
| **Master / display** | Preference-applied set after filter/proximity/score; what the table and map show. |
| **`rank`** | Explicit 1-based identity on each listing after preference apply / relevant tool results. Do not recompute from display order alone. |

Conversation tool-result messages are the durable source for reconstructing listing corpora in the CLI/agent loop; Streamlit also mirrors lists in `st.session_state`.

## Key modules (`src/rental_search_agent/`)

| Module | Responsibility |
|--------|----------------|
| `agent.py` | `flow_instructions()`, `AgentState`, approval helpers, `TOOL_STATUS_LABELS` |
| `client.py` | Tool schemas, `run_tool`, `AGENT_TOOLS`, agent loop, auto-apply after search, CLI |
| `server.py` | FastMCP stdio server wrapping domain operations |
| `streamlit_app.py` | Chat UI, auth sidebar, Search Preferences, session wiring |
| `streamlit_results.py` | Results table / map presentation |
| `streamlit_running_search.py` | Keeps a search's results when a click stops the script running it |
| `listing_display.py` | Facts about one listing for display (price, rank, match, commute); no UI library |
| `workflows/state.py` | `SearchState`: one search and its conversation as a plain value |
| `workflows/display.py` | Which homes to show and in what order (commute limit, default match sort) |
| `workflows/preference_search.py` | Search from saved preferences: fetch or re-rank, with guest limits and progress |
| `workflows/agent_results.py` | System message, user messages and answers, and applying an assistant turn's results |
| `workflows/analysis.py` | What to compare a listing with, and running that analysis |
| `streamlit_analysis.py` / `analysis_view.py` / `display_format.py` | Analyze UI and formatting |
| `adapter.py` | Multi-city fan-out, merge, dedupe |
| `backends/apify_realtor_ca.py` | Apify actor runs, retries, map dataset → `Listing` |
| `backends/base.py` | `SearchBackend` protocol; `get_search_backend()` (`SEARCH_MARKET=ca`) |
| `search_regions.py` | Canadian metro catalogs → city labels / `search_location` |
| `preference_apply.py` | Deterministic post-search pipeline; sidebar scrape vs re-rank |
| `preference_resolution.py` / `preference_store.py` / `preference_criteria.py` | Merge chat over stored prefs; JSON/SQLite persistence; scoring primitives |
| `preferred_directions.py` | Compass facing parse/extract and fifth `match_score` component |
| `filtering.py` | In-memory structural + proximity filter/sort |
| `proximity_parser.py` / `geocoding.py` / `proximity.py` | Rules, geocode, Distance Matrix / Directions / Places enrich |
| `match_scoring.py` / `semantic_scoring.py` / `scoring_config.py` | Weighted match score + embeddings |
| `listing_analysis.py` / `chat_summary.py` | Per-listing analysis; conversation context for Analyze |
| `summarizer.py` | Aggregate stats for chat summaries |
| `models.py` | Pydantic models (`RentalSearchFilters`, `Listing`, proximity, calendar, etc.) |
| `api_config.py` | Provider keys, `LLM_MODEL` / `EMBEDDING_MODEL`, clients |
| `session_runtime.py` / `auth_principal.py` / `auth_allowlist.py` / `capability_policy.py` | Principal, guest caps, allowlist |
| `calendar_service.py` / `viewing_plan.py` | Google Calendar + geo-clustered viewing plans (MCP / disabled in chat) |
| `logging_config.py` | Levels, optional file log, run ids, `log_stage` |

### Web app (`web/`)

The Next.js app that will replace Streamlit. Its screens ask only the client in `src/api/client.ts` for homes. That client is either the service below, or made-up samples in `src/sample/` when the app is built with `NEXT_PUBLIC_DATA=sample`. `scripts/build_web_samples.py` writes the samples with the real scoring code. Next.js passes `/api` on to the service and holds no secrets or business rules.

### Web service

| Part | Responsibility |
|------|----------------|
| `api/` | FastAPI: sign-in, access, reading searches, queueing runs, live progress. Never runs a search itself |
| `worker/` | Takes queued runs from Postgres and does them with the same `workflows/` Streamlit uses. Also deletes what has expired |
| `db/` | Tables, migrations, access, daily limits, and how a search is stored |
| `service_settings.py` | Settings, and the checks that stop an unsafe start |
| `admin.py` | `rental-search-admin`: invites, the pause switch, today's use, importing Streamlit's saved preferences |

The browser's types come from the service: `python scripts/export_openapi.py` writes `web/openapi.json`, and `npm run types` turns it into `web/src/api/schema.d.ts`. Run both after changing `api/schemas.py`.

**A search, from button to result**

1. The browser posts the criteria with a key, so a repeated request starts nothing new, and with the version of the search it was looking at. An older version is refused, so one tab cannot overwrite another.
2. In one transaction the API checks that nothing else runs for this search, reserves today's units and queues the run.
3. A worker thread claims the run (`FOR UPDATE SKIP LOCKED`) and does all of it. It renews its hold on the run every 15 seconds.
4. Progress is written as numbered events. The browser follows them over server-sent events, and after a dropped connection asks for those after the last one it saw.
5. The results and the last event are saved in one transaction.

**A message to the assistant** is a run like any other, with the same agent loop as Streamlit and the CLI. `worker/chat.py` adds what a shared service needs:

- Every search the model makes is checked against the limits first, and a refusal is told to the model.
- Each turn has at most 12 rounds. The last one must answer.
- Homes are saved as soon as they are paid for, so stopping or failing later does not lose them.
- Only the latest homes stay whole in the stored conversation. Earlier copies are cut down.
- The model is sent less than is stored (`worker/model_messages.py`): only the newest list of homes, without the working of their scores, and with long descriptions cut when there are many homes. Analysing a home reads the whole listing.
- What the assistant narrowed beyond the form, such as townhouses only, stays when the homes are ranked again. A new search from the form lifts it.
- What changed is worked out by comparing the criteria before and after, not by asking the model.

**A summary of a home** is asked for after it has been open for a second, and is the one kind of run that does not hold up others for the same search. It is kept with a fingerprint of the listing and the criteria, and written again only when those change. **A route** is one request to Google, answered directly by the API and never stored.

**When it does not go to plan**

- Homes that were paid for are kept, unranked, if a run is stopped or fails after fetching them.
- A run whose worker died is marked failed after about a minute. It is never repeated automatically, because that could pay twice.
- A run nobody starts within 2 minutes fails and gives its units back.
- A message that gets no answer goes back into the input box. It still counts toward the day.
- Code that changes both locks the search row first, then the run row.

**What is kept, and for how long**

| What | Until |
|------|-------|
| Listings, photo links, scores, AI summaries and the conversation | 30 days after they were fetched, or sooner if the source says so. Ranking again does not extend it |
| Trip times | 24 hours after the search was last used. They are worked out again when it is opened |
| Routes | Not stored |
| Criteria, including trip addresses, and the name | Until the search or the account is deleted |
| Defaults | Until they are cleared or the account is deleted |
| What was used each day | Kept without a name after the account is deleted |
| Progress events | 24 hours after the run |
| Sign-ins | 30 days |

Logs leave out addresses, emails, tokens and listing text. Unexpected errors are logged by type and place, without their message.

## Design choices

1. **LLM orchestrates; code owns cost** — After `rental_search`, preference apply runs filter → proximity → score in-process so Maps and ranking are not left to fragile multi-step tool guessing.
2. **Master vs display** — Scrape is recoverable; reductive filters use the display set; relaxing within scrape bounds restores from master with enrichment overlay.
3. **In-process tools for UI/CLI** — Same functions as MCP; no mandatory MCP hop for Streamlit/CLI.
4. **Pluggable search backend** — `SearchBackend` + `SEARCH_MARKET`; only Canada Apify today.
5. **Chat scope narrowed** — Booking/calendar tools remain implemented for MCP and future UI, but are stripped from `AGENT_TOOLS` and forbidden in `flow_instructions`.
6. **Guest vs signed-in policy** — Caps on scrapes, multi-city, and proximity rule count; scrape attempts consume guest credits.
7. **Multi-metric ranking** — Weighted structural + proximity + amenity + direction (facing) + semantic; missing components are renormalized out (not scored as zero). Direction is omitted when listing remarks do not mention facing. Coverage is checklist-only (not part of overall `match_score`).
8. **Den ≠ bedroom** — Source strings like `"2 + 1"` parse so den does not inflate bedroom filters; qualitative/scoring handle dens.
9. **URL hygiene** — Listing/photo URL host allowlists for Realtor.ca when mapping scraped data.

## External integrations

| Service | Use |
|---------|-----|
| **Apify** + actor `igolaizola/realtor-canada-scraper-ppe` | Scrape REALTOR.CA `for_rent` / `for_sale` |
| **OpenRouter or OpenAI** | Chat agent + embeddings for semantic score |
| **Google Maps** | Geocoding, Distance Matrix / Directions, Places (transit) |
| **Google Calendar** | Optional slot discovery + events (MCP tools; not in chat agent) |
| **Postgres** | Web service: people, invites, searches, runs and daily use |
| **SQLite / JSON** | Signed-in prefs DB vs local/dev JSON prefs |

For Streamlit and the CLI there is no SQL listing database: results live in session memory and conversation tool history. The web service keeps each search in Postgres as one JSON document.

## Related

- [Overview](overview.md)
- [Tools](tools.md)
- [Configuration](configuration.md)
