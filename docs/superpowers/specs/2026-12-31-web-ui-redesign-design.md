# Web UI redesign: invite-only beta, built for a licensed public launch

Status: approved 2027-01-01
Date: 2026-12-31, revised 2027-01-01

Points marked **(my call)** were not discussed. They are proposals and easy to change now.

## 1. Intent

Replace the Streamlit UI with a professionally designed web app. It is meant to become a public product. It starts as an invite-only beta because the current listing source, scraping REALTOR.CA through Apify, is not a sound basis for a public launch.

Success for the beta:

- An invited person can sign in, search, refine by form or chat, and understand why a listing ranks where it does, on a laptop or a phone.
- They can do that for homes to rent and homes to buy.
- They can choose between two views of the same results: Map and Scorecard.
- It does everything the Streamlit UI does (section 12), so Streamlit can be deleted.
- Moving to a licensed listing source later does not require rebuilding the screens.
- One user, or a bug, cannot run up an unbounded bill.

## 2. Scope

### Goals

- Rent and purchase searches, equally supported throughout.
- New responsive web app covering search, results, map, chat, listing analysis and export.
- Accounts by invitation, with saved preferences, search history and named saved searches.
- Searches that survive a closed tab or a dropped phone connection.
- Server-side usage limits.
- A listing-source boundary that records what each source allows.

### Non-goals for the beta

- Public sign-up, guest searching and public share links.
- Integrating a licensed feed. That is a separate project once a feed and its terms are agreed.
- Scheduled searches and new-listing alerts. They would multiply scraping.
- Viewing bookings and calendar tools. They stay available through the MCP server only.
- Native apps, payments, languages other than English, the US market.
- Rewriting ranking, proximity or the agent's prompts.

### Anti-goals

These would make it a failure even if it works:

- It looks like a generic admin template.
- Chat changes the results and the user cannot tell what changed.
- The app can be opened to the public by accident while it still scrapes.

## 3. Constraints

- **Listing rights.** CREA says it sends cease-and-desist letters to scrapers of REALTOR.CA. An invite-only beta reduces exposure but does not remove the risk. Get legal advice before inviting people outside your own circle.
- **Unknown licence terms.** Rental coverage, storage, and use of listing text in AI prompts are unconfirmed for licensed feeds. The design must tolerate "not allowed" for each.
- **Slow, paid searches.** One search is one Apify run per city, up to 25 cities. Failed runs retry up to twice by default.
- **Synchronous Python.** The agent loop is a synchronous generator and uses context variables for the current user and limits.
- **CLI and MCP server keep working** throughout.

## 4. Approaches considered

| Approach | For | Against |
|---|---|---|
| **A. Next.js front end, FastAPI over the existing Python (chosen)** | Full design control; keeps the search code; server-rendered public pages when launch comes | Two languages and a separate worker to run |
| B. Vite single-page app, FastAPI | Simpler front end; enough for the beta alone | Public landing and shared pages would later need server rendering added |
| C. Python UI framework (Reflex, NiceGUI) | One language | Less control over design, map and mobile behaviour, which are the point of this work |

You chose a public product, then "beta, then license". A was recommended for that direction. The honest cost is that the beta alone does not need Next.js; it is there to avoid a migration at launch.

## 5. What users see

### Pages

| Path | Purpose | Access |
|---|---|---|
| `/` | What the product does, sign in, request an invite | Anyone |
| `/privacy`, `/terms` | Required before collecting emails. Text needs your review | Anyone |
| `/search` | New search, recent searches, saved searches | Invited |
| `/search/{id}` | The workspace | Owner only |
| `/search/{id}/listing/{listingId}` | Workspace with listing details open | Owner only |
| `/account` | Profile, default preferences, usage, delete account | Invited |

The landing page uses illustrative sample data, clearly labelled, and no scraped listings or photos.

### Two views, chosen by the user

A **Map | Scorecard** switch sits in the header. Both show the same search.

- Switching is instant. It keeps the filters, sort, selected home, pin labels and conversation, and never starts a search.
- The choice and the pin label are remembered with the account. New users start on Map **(my call)**.

**Map view on a laptop**

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Logo  [Map | Scorecard]                       Save search  Assistant │
│ [Rent | Buy] [Vancouver, Burnaby v] [Up to $2,900 v] [2+ beds v] ... │
├──────────────────────────────────────────────────────────────────────┤
│                                     [Rank | Rent | Match score]      │
│                     (6)                  (7)                         │
│                          (3)     (1)              (4)                │
│ 1. Victoria Dr at E 14th     |         (2)                           │
│ 19 min · balcony · pets      |               (5)                     │
│ $2,650, 94%   [See details]  |                  (9)                  │
├──────────────────────────────────────────────────────────────────────┤
│ 9 homes     [photo 1] [photo 2] [photo 3] [photo 4] [photo 5]  ...   │
│ Sort v       $2,650    $2,580    $2,895    $2,790    $2,500          │
└──────────────────────────────────────────────────────────────────────┘
```

- The map takes the place of the large picture in the original Window mockup.
- Ranked homes run along the bottom as photos. Selecting a photo or a pin selects the home in both places and shows it in the card at the lower left.
- "See details" opens listing details on the right, and the map shrinks to fit beside it. The assistant docks in the same place.

**Scorecard view on a laptop**

```text
├──────────────────────────────────────────────────┬───────────────────┤
│ 9 homes for rent                    Sort by v    │ [Rank|Rent|Match] │
│ Home             Match  Rent    To work  Balcony │      (7)          │
│ 1 [] Victoria Dr  94%   $2,650  v 19 min  v  ... │   (3)  (1)  (4)   │
│ 2 [] Vanness Ave  91%   $2,580  v 23 min  v  ... │        (2)        │
│ 3 [] E 10th       89%   $2,895  v 21 min  v  ... │           (5)     │
└──────────────────────────────────────────────────┴───────────────────┘
```

- One row per home. Home, match score and price are always shown. Every other column is something the user asked for, such as commute, pets or direction, and size comes last.
- Each cell says met, close, not met or not stated, with an icon and a word. "Close" is the scorer's partial: up to 10% over budget or 25% over a trip limit. The scorer cannot tell "no pets" from a listing that does not mention pets, so both read "Not stated". Criteria that do not fit the width are reached by scrolling the table sideways, with the Home column fixed.
- Hovering or focusing a row highlights its pin. Selecting it opens listing details over the map.

**Both views**

- **Search bar.** Location accepts cities or a metro area. Picking a metro expands to a city checklist before anything is searched. "More" opens the remaining preferences: max beds, baths, den, size, commute, facing direction and free-text wishes.
- **The button says what it will do.** "Search" when new listings must be fetched, with the number of cities it will use. "Update ranking" when existing results can be re-ranked without a fetch. It appears once a filter has changed; the mockup applies filters at once because its data is local.
- **Ranks.** Sorting by price or commute with the results control does not renumber listings, so "listing 3" on screen and in chat is the same home. Refining through the form or chat does renumber them, as today.
- **Export** sits beside the sort control.
- **Assistant.** A docked side panel. When it narrows results or changes criteria, the affected filters update visibly and a line in the chat says what changed.
- **Assistant questions**, such as which cities to include, appear as buttons or checkboxes in the conversation. They remain there after a reload.

### Map pins

A Google map in both views, with one control for what the pins say:

| Label | Pin shows |
|---|---|
| Rank | `1` |
| Rent or Price, named to match the search | `$2,650` for rent; `$879K` or `$1.25M` for sale |
| Match score | `94%`, the same overall score shown everywhere else, or a dash when a home has no score |

- Every pin's accessible name includes rank, address, price and match score, whichever label is showing.
- The selected pin is larger and ringed as well as recoloured.
- When pins would overlap, better-ranked homes keep their label and the others shrink to dots until there is room **(my call)**. The selected pin always keeps its label.
- Listings with no coordinates are counted ("44 of 47 on map") and still appear in the strip and the table.

### Renting and buying

Both stay fully supported. **Rent | Buy** is the first search control, and each search is one or the other.

| | Rent | Buy |
|---|---|---|
| Price wording | "Rent up to $2,900", "$2,650 a month" | "Price up to $1,000,000", "$879,000" |
| Scorecard column and pin label | Rent | Price |
| Sort | Lowest rent | Lowest price |
| Count | "9 homes for rent" | "7 homes for sale" |

- Changing between them needs a new search, so the button reads "Search". Earlier results stay, still labelled as rent or sale, until the new ones arrive.
- **Budgets are saved separately.** Today there is one saved budget, so a $2,900 rent limit would carry over to a purchase search. The web app keeps one for each, and passes the matching one to the existing code, which does not change. The existing saved budget becomes the one for the type saved with it **(my call)**.
- The assistant can switch type when asked, and says so like any other change.
- Lot size and ownership type show for homes that have them. Strata fees and property tax are not in today's data, so they are not shown as fields. Mortgage calculations are out of scope.

### Chat criteria versus saved defaults

Today, criteria stated in chat override stored preferences for the current search only. That stays, and becomes visible:

- The workspace shows the criteria in force **for this search**.
- Account defaults change only when the user chooses "Save as my defaults", or when chat fills a default that was empty, as it does now. The app says so when that happens. This is a change: today, searching from the sidebar also overwrites the saved defaults **(my call)**.

### Listing details

Opens as a side panel on a laptop and a full page on a phone. It shows:

- photo, price, address and key facts;
- match score with its breakdown, and the criteria met, missed and unknown;
- trip times to every saved place, with the walk and ride split and the route on the map;
- an AI summary, labelled as such, beside the original description;
- a link to the original listing, and brokerage attribution.

Facts and scores show immediately. The AI analysis loads after, and is reused until the preferences, chat context or listing change.

### Phone

- Search collapses to one summary line that opens a full-screen form.
- The bottom bar switches between Map, Scorecard and Assistant.
- Map fills the screen above a strip of homes to swipe. Selecting a pin brings its home into the strip, and selecting a home opens its details.
- Scorecard shows each home as a block with its criteria beneath, without the small map.
- The assistant opens full screen with the input above the keyboard.
- No feature is laptop-only.

### States that must be designed

First use, searching, partial results with warnings, no results, source unavailable, limit reached, reconnecting, expired search, not invited, and missing photo.

During a search, show the five existing stages (prepare, search, calculate commute, apply commute limits, rank). If earlier results exist they stay visible and are marked as being updated.

### Look

On 2027-01-01 you replaced the earlier Line direction with two designs the user can choose between: **Map**, based on the Window mockup, and **Scorecard**. The reference is `docs/superpowers/mockups/2027-01-01-map-and-scorecard/`. Where it differs from this document, this document wins. The mockup is throwaway: production code is written fresh.

**Both views use one theme, Graphite.** You chose it on 2027-01-01 from four options, replacing the separate colours each view had before. There is one set of design tokens, so the app keeps its character when the user switches and only the layout changes.

| Role | Value |
|---|---|
| Page and panels | White `#FFFFFF` |
| Text, main action, switched-on controls, pins | Graphite `#17191C` |
| Selected pin, route, score bars, focus ring | Blue `#1F55D6` |
| Secondary text | `#5D6268` |
| Dividers / control borders | `#E0E2E5` / `#85898F` |
| Hover and highlighted areas | `#EFF2F7` |
| Map water / land / parks | `#DFE5EA` / `#F8F8F8` / `#E6ECE4` |
| Met / not met, always with an icon and a word | `#1A7048` / `#B3263A` |
| Type | Figtree throughout |
| Corners | 16 px on the map and panels, 14 px on photo cards, 10 px on controls |

Blue is the only accent: it marks what is selected and how well a home scores. Fonts are self-hosted. Body text is 16 px and nothing is under 13 px. Pages outside the workspace use the same theme.

**What makes each one itself**

- **Map:** the map is the page. The selected home's card is cut into its lower-left corner, and photos supply the colour.
- **Scorecard:** reasons line up in columns, so a miss stands out when scanning down.

**Rules**

- Meet WCAG 2.2 AA, work by keyboard, and never use colour alone for meaning.
- Motion only in response to an action.
- Lead with homes and facts rather than AI styling.
- Use real listing photos, with a plain placeholder when one is missing. The mockup's drawings are not carried over.
- Light theme only for the beta **(my call)**.

**Trips.** Today's data has only total time and distance per trip, so results show totals. The walk and ride split with its route is fetched when a listing is opened **(my call)**, at the cost of one extra Google request per opened trip. An unknown trip time reads "Not available" and the home stays in the results.

## 6. Architecture

```text
Browser
   │  one origin
   ▼
Reverse proxy ──── /api/* ───► FastAPI ───► Postgres ◄─── Worker
   │                          (auth, reads,  (state, queue,   │
   └──── everything else ─►    live events)   events)         ▼
              Next.js                              Existing Python domain code
                                                   Apify · LLM · Google Maps
```

- **Next.js** renders pages and holds no secrets or business rules. The browser calls `/api` on the same origin, so there is no cross-origin setup.
- **FastAPI** handles sign-in, validation, reads and queueing. It never runs a search inside a request.
- **Worker** is a separate Python process that runs searches, chat turns and analyses.
- **Postgres** holds state, the job queue and run events. No Redis **(my call)**: beta volume does not justify another service.

### Front-end stack

Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, TanStack Query for server data, TanStack Table for the Scorecard, and the Google Maps JavaScript API for the map.

**Why Google for the map.** Travel times come from Google, and its terms do not allow Distance Matrix data to be used with a non-Google map. A Google map styled to the Graphite theme keeps this simple. Using another map would mean replacing the travel-time source too.

API types are generated from FastAPI's OpenAPI schema; CI fails if they are stale.

Ranking, scoring and filter rules stay in Python. The browser may sort and format what it was given.

### Repository layout

```text
src/rental_search_agent/
  api/            FastAPI app, routes, auth, response models
  worker/         job loop and run handlers
  db/             SQLAlchemy models, repositories, Alembic migrations
  workflows/      search, chat and analysis orchestration, free of any UI
  ...             existing domain modules stay where they are
web/              Next.js app
deploy/           Dockerfiles, Compose file, proxy configuration
```

API and worker dependencies go in a `web` optional extra, so CLI and MCP installs stay light.

### Extracting logic from Streamlit

Three flows currently live inside Streamlit files and move to `workflows/`:

- the preference search in `streamlit_app._run_sidebar_search`;
- applying agent results in `_apply_listing_state`, including the proximity safeguard and default sort;
- the analysis preparation inside `_main_body`.

One addition: the form can pass a list of chosen cities. Today its location is a single text value, which becomes either one city or every city in a metro. The search filters already accept a list, so only the form path and the stored value change.

The workflows take explicit inputs and return results, with no session global. Streamlit switches to them first, with its tests passing, so both UIs share one implementation during the transition. Pure display helpers in `streamlit_results.py` that the API needs move to a UI-free module.

## 7. Runs: how long work is executed

A **run** is one search, chat turn or analysis.

1. The browser posts an action with an idempotency key.
2. The API checks access and limits, stores a queued run and returns its id.
3. The worker claims it with `FOR UPDATE SKIP LOCKED` and executes it.
4. Progress is written as numbered events.
5. The browser receives them by server-sent events. On reconnect it sends the last number seen and gets the rest.
6. New state and the final event are committed in one transaction.

Rules:

- **One thread per run, start to finish.** The agent's user and quota context lives in context variables, which do not reliably carry over if each step of a synchronous generator runs in a different thread-pool call.
- **One active run per search.** A second request gets a clear "still working" response.
- **No automatic replay.** Workers renew a lease. If one dies, the run is marked failed and the user is offered a retry, because replaying could pay for a scrape twice.
- **Cancel** is cooperative. A scrape already started may finish and still counts.
- **Failure keeps the previous results.**
- Text events are batched at about 100 ms to limit database writes.
- Events are deleted 24 hours after a run ends. The final state is kept separately.

Event types: `run_started`, `stage`, `tool_start`, `tool_end`, `text_reset`, `text_delta`, `question`, `state_updated`, `warning`, `run_finished`, `run_failed`. They map from today's agent and progress events. Internal errors are logged with a run id; users see a plain message and that id.

## 8. Data

| Table | Holds |
|---|---|
| `users` | Internal id, Google subject, email, name, picture, role, timestamps |
| `invites` | Email or domain, status, who added it. Also holds access requests |
| `auth_sessions` | Hashed session token, user, expiry |
| `preferences` | Account defaults, same keys as today, with separate rent and purchase budgets, chosen view and pin label |
| `searches` | Owner, title, saved flag, criteria, state, state version, content expiry |
| `runs` | Search, kind, status, lease, error code |
| `run_events` | Run, sequence number, type, payload |
| `analyses` | Search, listing, input fingerprint, result |
| `usage_events` | User, kind, units, run, time |

- **`searches.state`** is a JSON document with the chat messages, original scrape, ranked results, last filters, sort and any open question. The existing agent rebuilds its listings from tool messages, so splitting these into relational tables would mean rewriting it. Revisit when a licensed feed arrives.
- **State version** prevents one tab from silently overwriting another.
- **A saved search** is a named search whose criteria are kept until deleted. Reopening it shows stored results if they have not expired, and offers a fresh search.
- **Listing content expires.** The default is 30 days for the beta **(my call)**. Expiry removes listings, listing text in chat tool messages, and analyses. Title and criteria remain. Each source can set a shorter period.
- **Travel times are kept briefly.** Google restricts storing them. They are removed from a search after 24 hours without activity, and calculated again when it is reopened **(my call, to confirm in the legal review)**. Scores that used them are recalculated at the same time.
- **Deleting an account** removes the user's searches, preferences, sessions and analyses. Usage rows stay without the user link, for cost totals.
- **Google attribution.** Travel times shown without a map beside them, as in the phone Scorecard, may need a Google credit **(to confirm in the legal review)**.
- **Migration.** A one-time script copies Google-account preferences from the existing SQLite file. Local `preferences.json` remains for the CLI.

## 9. Listing source and launch gate

Keep the existing `SearchBackend` interface and add a description of what each source permits:

| Property | Apify in beta | Licensed feed |
|---|---|---|
| Licensed for public display | No | Per agreement |
| Transaction types | Rent, sale | To confirm |
| Maximum content age | 30 days | Per agreement |
| Listing text allowed in AI prompts | Yes, as today | To confirm |
| Attribution and logo | Brokerage and link to original | Per agreement |

- If AI use is not allowed, semantic scoring, AI summaries and listing text in chat are turned off. Structural, commute and amenity scoring still work, and weights already rebalance when a component is missing.
- **The gate:** sign-up mode defaults to `invite`. Setting it to `public` while the source is not licensed stops the API from starting, with an explanatory error.

Public launch is a later decision that needs all of: a signed data agreement, confirmed rental coverage, legal review, and the licensed backend built and tested.

## 10. Accounts, limits and security

### Access

- Google sign-in through Authlib in FastAPI, keyed on Google's stable subject id and a verified email.
- Sessions are random tokens stored hashed, in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie. Requests that change data also check the `Origin` header.
- Someone not invited can request access and sees a pending message. They cannot search.
- Invites are managed by a small command-line tool in the beta, with no admin screen **(my call)**. The current `AUTH_ALLOWLIST` is imported once.
- Every read and write checks ownership. Another user's search returns "not found".
- The unrestricted local `dev` user is refused outside local development.

### Limits

Signed-in users are unlimited today. Proposed defaults, all configurable **(my call)**:

| Limit | Per user per day | Whole app per day |
|---|---|---|
| City searches (a 5-city search uses 5) | 30 | 300 |
| Chat messages | 100 | 1,000 |
| Listing analyses | 30 | 300 |

- Units are reserved in one database transaction before work starts, so parallel requests cannot slip past.
- Searches started by chat use the same counter as searches from the form. This needs a quota hook in `session_runtime`, because `CapabilityPolicy` treats signed-in users as unlimited.
- Re-ranking does not use a city search.
- A switch pauses all paid work immediately.
- These are counts, not dollars, and a retried scrape can cost more than one run. Also set spending limits in the Apify, LLM and Google consoles.

### Other protections

- Listing descriptions are untrusted text. Chat and summaries render sanitized Markdown with no raw HTML.
- Listing and photo links keep the existing host allowlist. A content security policy limits scripts, images and connections.
- Provider keys stay on the server. The browser map key is public by nature, so it is separate from the server key and restricted by domain and to the map itself.
- Logs exclude message text, commute addresses, tokens and emails.

## 11. Hosting

Ship containers for the web app, API, worker and proxy, plus managed Postgres with daily backups. The same Compose file runs everything locally. Any container host works. The provider and domain are your decisions, needed by milestone 6.

Provide health checks, structured logs with run ids, error reporting, and a daily usage summary. Deployments let active runs finish, or mark them failed.

## 12. Parity list before Streamlit is removed

- All sidebar preferences, including directions and commute text
- Rent and purchase searches
- Metro expansion and multi-city search
- Re-rank without a new scrape
- Chat with live text, tool status and questions
- Grid (now the Map view's photo strip), table (now Scorecard), and map with rank, rent or price, and match score labels
- Five-stage progress and warnings
- Listing analysis with scores, criteria, highlights and open questions
- CSV and Excel export with the current scopes
- Saved preferences and sign-in

Guest mode is intentionally dropped for the beta. Its domain code stays for the public-launch decision.

Then delete the `streamlit_*` modules and UI assets used only by them, the HTML renderers in `search_progress.py`, and the Streamlit, folium and pydeck dependencies. Replace the Streamlit lookups in `auth_principal.py`, and update the dev container and docs.

## 13. Testing

- **Existing suite** passes throughout.
- **Workflows:** characterization tests written before extraction, so behaviour is shown to be unchanged.
- **API and worker:** run against real Postgres. Cover ownership, limits under parallel requests, event replay, stale writes, worker death, expiry and the launch gate.
- **Browser (Playwright):** laptop and phone sizes, using a fake listing source and a scripted model, so CI makes no paid calls. Flows: first search for rent and for sale, switching views without losing state, each pin label, re-rank, chat question and answer, reload during a run, listing details, export, limit reached, not invited.
- **Accessibility:** automated checks on each page plus a manual keyboard and screen-reader pass.
- **Live check:** one small real search before each beta release, run by hand.

Targets **(my call)**: the results page is usable within 2.5 seconds on a mid-range phone over 4G, and 100 results scroll smoothly.

## 14. Milestones

Each ends in something that works. Each gets its own implementation plan.

1. **Foundation.** Done. Extract workflows; Streamlit runs on them unchanged.
2. **Look.** Done: Map and Scorecard.
3. **Screens.** Done. Both views, listing details, the search form and the phone layout, for rent and purchase, on sample homes. Plan: `docs/superpowers/plans/2027-01-01-web-screens.md`.
4. **Service.** Done. Database, sign-in, invites, runs, limits, launch gate, and the screens connected to real searches. Plan: `docs/superpowers/plans/2027-01-01-service.md`.
5. **Full parity.** Done. Chat, analysis, saved searches, export, account. Plan: `docs/superpowers/plans/2027-01-01-chat-and-parity.md`.
6. **Beta.** Hosting, monitoring, security review, first invites.
7. **Cleanup.** Remove Streamlit.

On 2027-01-01 you chose to build the screens before the service, and to merge nothing into `main` until the service is built with the new UI.

### Changes made while building milestone 4

- **Ranking updates have a limit too:** 100 per person and 1,000 for the whole app per day, because each can call the language model and Google Maps. Section 10 leaves them uncounted.
- **Homes that were paid for are kept** when a run is cut short after fetching them. They show unranked. "Failure keeps the previous results" still holds when the fetch itself fails.
- **A run nobody starts within 2 minutes fails** and gives its units back.
- **A new table, `app_settings`,** holds the pause switch. `users.role`, `searches.title` and the saved flag wait until something uses them.

### Changes made while building milestone 5

- **Events.** `state_updated`, `question` and `warning` are not used. The browser reads the search again when a run ends, and that holds all three.
- **Summaries do not block a search,** so "one active run per search" leaves them out.
- **A summary is words only.** Scores, criteria and open questions come from the ranking, and it never comments on trips.
- **The conversation goes with the homes after 30 days,** because the assistant's own answers quote the listings too.
- **Routes have a limit:** 100 per person and 1,000 for the app per day. They say "Leaving now", as they can differ from the time used in the ranking.
- **Narrowing that the form cannot show,** such as apartments only, is told above the homes. "Search again" searches for exactly what the form says, which undoes it.
- **On a phone** the Assistant button stands beside the Map and Scorecard switch. Export and "Search again" share one small menu beside the sort control.
- **Someone whose invite was taken back** can still see and delete their account.

## 15. Left to the builder

Exact endpoint names, component structure, indexes, animation details, and library versions. They must respect the rules above.

## 16. Open items for you

None block design approval or milestone 1.

1. Google sign-in client for the new app. Needed for milestone 4.
2. A browser key for Google Maps in your existing Google Cloud project, with a budget alert. Wanted for milestone 3, where a plain stand-in map is used without it. Needed for milestone 4.
3. Product name, domain and hosting provider. Needed for milestone 6.
4. Privacy and terms text, with legal advice on the beta and on how long Google travel times may be kept. Needed for milestone 6.
5. Contact with CREA or a brokerage partner. Start early, since it decides whether both rentals and sales can be part of the public product.
