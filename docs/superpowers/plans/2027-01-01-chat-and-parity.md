# Chat and Parity Implementation Plan (Milestone 5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Everything Streamlit does for someone searching for a home works in the web app: the assistant, listing summaries, trip routes, saved searches, export and account defaults.

**Architecture:** A chat turn and a listing summary are two new kinds of run, done by the same worker, queue and event stream as a search. The chat turn is the existing `client.run_agent_step_events`, told through `session_runtime` that it is hosted: it must reserve searches before paying for them, and it must not touch the local preference files. What a chat turn did to the search is read back from its tool calls into the same `Criteria` the form uses.

**Tech Stack:** as milestone 4, plus `react-markdown` 10.

**Spec:** `docs/superpowers/specs/2026-12-31-web-ui-redesign-design.md`, sections 5, 7, 8, 10, 12 and 13. Differences are listed under "Changes to the design".

## What is in and what is not

| Built here | Left out, and why |
|---|---|
| Assistant with live text, tool status, questions and a line saying what changed | "Undo" on that line, which only the mockup had: the form undoes any change |
| AI summary of a listing, highlights, things to ask about | Running with a source that forbids AI use: start-up refuses such a source today, which is safe, and there is none yet |
| Walk and ride split, drawn on the Google map | The route on the simplified map: Google's terms do not allow its data on another map |
| Named and saved searches, deleting, searching again for new listings | Retrying one failed city alone |
| CSV and Excel export, `/account`, defaults, deletion, import from SQLite | Editing defaults field by field on `/account`: they are saved from a search and cleared there |
| Limits for chat, summaries and routes | Hosting, `/privacy`, `/terms`, content security policy (milestone 6); removing Streamlit (milestone 7) |

## Changes to the design

- **Event types.** `state_updated`, `question` and `warning` are not added. The browser reads the search again when a run ends, and that holds all three.
- **Summaries do not block a search.** The rule "one active run per search" leaves summaries out, or opening a listing would make the search button answer "still working". They never change the search.
- **A summary does not score again.** It is words only. Scores, criteria, highlights and open questions come from the ranking, so a home has one score everywhere, and trip times never reach the stored summary.
- **The conversation goes when the homes go**, after 30 days. The design removes only listing text in tool messages, but the assistant's own answers quote the listings too.
- **Routes have a limit**, 100 per person and 1,000 for the app per day, as each is a Google request. They are not stored on the server.
- **Trip times for a route are "leaving now"**, so they can differ by a few minutes from the time used in the ranking. The screen says so.
- **The worker has 4 threads by default**, not 2, because a chat turn holds one for as long as it talks.

## Global Constraints

Those of `2027-01-01-service.md` apply, all of them. Also:

- "Logs exclude message text, commute addresses, tokens and emails." This now covers `client.py`, `chat_summary.py` and `listing_analysis.py`.
- "Listing descriptions are untrusted text. Chat and summaries render sanitized Markdown with no raw HTML." No images, and links only to the listing hosts already allowed.
- "No feature is laptop-only." "Every control works by keyboard."
- CLI, MCP server and Streamlit keep working as they do. Nothing new happens in `client.py` unless the runtime is hosted, apart from log wording and keeping a run id that is already set.
- No paid call in any test. Real calls only after asking the user.
- Nothing is merged into `main`.

## Review Focus

1. A turn that fails or is stopped after its search was paid for: the homes must be kept, and the next message must still be accepted by the model provider. (Task 4)
2. The assistant narrows by something the form has no field for (townhouses only, a lowest price). The person must see that the list is narrowed and how to undo it. (Task 3, Task 8)
3. A long conversation: each search adds a copy of every home, so the stored state and the bill must not grow without end. (Task 3)
4. The model keeps calling tools and never answers. It must stop, with an answer. (Task 2)
5. Someone flicks through twenty homes with details open. That must not use up the day's summaries. (Task 9)

## File structure

```text
src/rental_search_agent/
  session_runtime.py                 + Hosted, SearchRefused
  client.py                          hosted rules, round limit, quieter logs
  listing_analysis.py                describe_listing split out of the analysis
  analysis_view.py                   + highlights_for
  trip_routes.py                     one Google route, as parts and a line
  workflows/chat_criteria.py         what a conversation did to the search
  db/state_codec.py                  compacting and cleaning chat's tool messages
  db/models.py, migrations 0002      new tables, columns and kinds
  db/runs.py                         start_chat, start_summary
  db/preferences.py                  account defaults
  db/summaries.py                    stored summaries and their fingerprint
  api/conversation.py                the stored conversation as the browser sees it
  api/listings.py  api/account.py    routes for one home; for the account
  worker/runner.py                   shared parts of a run, and searches
  worker/chat.py  worker/summary.py  the two new kinds
  admin.py                           + import-preferences, usage of the new kinds
tests/fixtures/scripted_model.py     a model that answers from a script
web/src/assistant/                   panel, conversation, question, composer, Markdown
web/src/details/                     + summary.tsx, trips.tsx
web/src/workspace/                   + save-search.tsx, export-menu.tsx
web/src/app/account/, src/account/account-page.tsx
web/src/lib/polyline.ts
```

---

### Task 1: Tables, limits and settings

**Files:** Modify `db/models.py`, `db/limits.py`, `db/runs.py`, `db/searches.py`, `service_settings.py`, `.env.example`; create `db/migrations/versions/0002_chat_and_parity.py`; test `tests/service/test_database.py`, `test_limits.py`.

**Interfaces — produces:**

| Table | Change |
|---|---|
| `searches` | `title` text null, `saved` bool default false, `fetched_at` null, `chat_notes` JSONB default `[]` |
| `runs` | `kind` also `chat`, `summary`; `request` JSONB null (what was asked, until it is in the conversation) |
| `usage_events` | `kind` also `chat_message`, `summary`, `route` |
| `preferences` | `user_id` primary key cascade, `defaults` JSONB null, `budgets` JSONB default `{}`, `view` null, `pin_label` null |
| `summaries` | primary key (`search_id` cascade, `listing_id`), `fingerprint`, `result` JSONB, `created_at` |

- The unique index "one active run per search" and `active_run()` ignore `kind = 'summary'`.
- `LIMITS: dict[str, ...]` in `db/limits.py` names every kind once; `reserve` and `usage_today(db, settings, user_id, now) -> list[Use]`, where `Use(kind, used, limit)`, read it.
- Settings: `chat_messages_user/app` 100/1000, `summaries_user/app` 30/300, `routes_user/app` 100/1000, `worker_threads` 4, with variables `LIMIT_CHAT_MESSAGES_*`, `LIMIT_SUMMARIES_*`, `LIMIT_ROUTES_*`.

- [ ] Failing tests: models and migration agree (existing test covers it); a summary run can be active beside a search run, a second search run cannot; each new kind is refused at its own limit and does not count towards the others; `usage_today` counts from midnight in Vancouver.
- [ ] Implement, run `tests/service/test_database.py tests/service/test_limits.py`, commit.

### Task 2: The agent loop, hosted

**Files:** Modify `session_runtime.py`, `client.py`, `chat_summary.py`, `listing_analysis.py`; test `tests/unit/test_hosted_agent.py`, `tests/fixtures/scripted_model.py`.

**Interfaces — produces:**

```python
@dataclass(frozen=True)
class Hosted:
    before_search: Callable[[int], None]   # cities; raises SearchRefused, or anything to end the turn

class SearchRefused(Exception): ...        # its message goes to the model

set_runtime(principal, *, ..., hosted: Hosted | None = None)
get_hosted() -> Hosted | None
run_agent_step_events(..., max_rounds: int | None = None)
scripted_model(*rounds) / ScriptedModel    # streams like the OpenAI client; rounds are text or tool calls
```

When hosted: `save_active_preferences` changes the holder only; `rental_search` calls `before_search` with the number of different cities just before the fetch; a failed source answers the model "The listing source could not be reached. Try again in a few minutes."; an invalid filter names the field, never the provider. In the last allowed round the model is called with `tool_choice="none"`, so it has to answer.

- [ ] Failing tests: nothing is written to SQLite or JSON in a hosted turn; `before_search` gets 2 for `["Vancouver, BC", "Burnaby, BC"]` and runs before the source; a refusal means no fetch, and its text reaches the model; another exception ends the turn; a model that always calls tools stops after `max_rounds` with a reply; a run id already set is kept and not cleared; no log record contains the message, address or provider text when a tool, the stream and the summary fail.
- [ ] Implement. In the three modules, log `describe_error(e)` in place of `e` and `exc_info`, and tool errors by tool name and `code` only. Run the unit suite, commit.

### Task 3: What the conversation did

**Files:** Create `workflows/chat_criteria.py`; modify `db/state_codec.py`, `db/searches.py`; test `tests/unit/test_chat_criteria.py`, `tests/unit/test_state_codec.py`, `tests/service/test_cleanup.py`.

**Interfaces — produces:**

```python
criteria_after(before: dict, old: list[dict], new: list[dict], homes: list[dict]) -> dict   # Criteria fields
changes(before: dict, after: dict) -> list[str]      # "Rent up to $2,500", "Cities: Vancouver, Burnaby", "Trips: none"
narrowed_by(messages, homes) -> list[str]            # filters the form has no field for: "Townhouses only", "At least $1,800"
compact_messages(messages) -> list[dict]             # now also chat's calls
without_trips(messages) -> list[dict]                # replaces without_rankings
```

Rules for `criteria_after`, using only the tool calls in `new`:

- After a working `rental_search`, type, cities, budget, bedrooms, bathrooms and size are that search's. Wishes, trips, facing and den are kept.
- `filter_listings` changes a field it names, if every home now shown obeys it (a home that does not state the value does). Otherwise the field keeps the search's own value: the model can lift a limit without naming it.
- `parse_proximity_preferences` followed by `enrich_listings_with_proximity` sets trips to its text; `filter_listings` with `proximity_rules: []` clears them.
- `score_listings_by_preferences` sets wishes and facing from its arguments, unless they are placeholders.
- Every value is fitted to `RequestedCriteria`'s bounds; one that does not fit keeps the old value.

Compacting: a result with homes is replaced by `{"replaced": true, "total_count": n}` when a later one makes it unnecessary. Arguments and text stay. What the agent works out from a conversation must be the same before and after: current homes, master homes, ranked homes, criteria, proximity rules, last filters, sort and display source.

- [ ] Failing tests: one for each rule above; a compacted two-search conversation holds each home at most three times and gives the same eight answers; after 24 quiet hours no trip time is left anywhere in the state; after 30 days neither homes, conversation, notes nor summaries are left, and title and criteria are.
- [ ] Implement, run, commit.

### Task 4: A chat turn from message to answer

**Files:** Create `worker/chat.py`, `api/conversation.py`; modify `worker/runner.py`, `worker/main.py`, `db/runs.py`, `db/searches.py`, `api/searches.py`, `api/schemas.py`, `api/views.py`, `db/preferences.py` (`defaults_of`, `fill_empty`); test `tests/service/test_chat.py`.

**Interfaces — produces:**

```text
POST /api/searches/{id}/messages   Idempotency-Key   -> 202 {run_id}
  {base_version, text: 1..2000 | null, selected: [str] | null, question_id: str | null}
SearchView + conversation: [ChatItem], unsent: str | null, narrowed: [str], title, saved, searched_at
ActiveRun.action + "chat", ActiveRun.message: str | null
ChatItem {kind: user | assistant | question | note, text, id, choices, multiple, answer: [str] | null}
events: tool_start {seq, label}, tool_end {seq, ok}, text_delta {text}, text_reset {}
error codes: + assistant_unavailable
```

Decisions:

- While a question waits, `question_id` must be that question's, or the answer is `stale`. `selected` must come from its choices. Typed text answers it too.
- The person's message is kept in `runs.request` until a saved state holds it. If the newest run is a chat turn that ended without that, `unsent` gives the text back to the input.
- The system message is built for each turn and not stored. A conversation that began with a form search has none, so it is added in front, never put in place of the first message.
- `before_search`: in one short transaction, check cancel and pause, reserve city searches, set `fetch_started_at`. At the limit: "Today's city searches are used up: this needs 3 and 1 is left. Tell the person, and do not search again." No number of retries gets past it.
- A checkpoint that brought new homes is saved at once, with the message. Anything else is saved only at the end.
- At the end, in one transaction: state, criteria, `fetched_prefs` for those criteria, a note with `changes(...)`, defaults that were empty filled and named in the note ("Saved to your defaults: budget"), run finished. `needs` and `warnings` stay as they were when the homes did not change.
- Text is sent in pieces at most every 100 ms; each piece is also a look at whether to stop.
- At most 12 rounds in a turn. A provider failure is `assistant_unavailable`. A turn no worker started gives its message back; a turn that ran does not.
- `asked_for` looks at the newest run that is not a summary, and only if that is a search or ranking.

- [ ] Failing tests, with the scripted model: a first message on a new search finds homes, and the view has criteria, homes, conversation and note; "under $2,500" changes the budget, keeps ranks unique, uses no city search, and "Update ranking" for a new wish is then accepted and keeps the limit; a question is in the view after a reload, answered by choice, by several and by typing; a wrong `question_id` is stale; a form search while a question waits leaves it answerable; the 31st city search is refused inside the chat and the reply arrives; paused and stopped turns; failure after a paid search keeps the homes and the next message works; failure before one gives `unsent`; text arrives in order and resets; defaults filled once and never overwritten; someone else's search is not found; a source error's own words are nowhere in events, state or view.
- [ ] Implement, run `tests/service`, commit.

### Task 5: One home: summary, highlights and route

**Files:** Create `worker/summary.py`, `db/summaries.py`, `trip_routes.py`, `api/listings.py`; modify `listing_analysis.py`, `analysis_view.py`, `api/schemas.py`, `api/views.py`; test `tests/service/test_summaries.py`, `tests/unit/test_trip_routes.py`.

**Interfaces — produces:**

```text
POST /api/searches/{id}/listings/{listing_id}/summary -> {summary: Summary | null, run_id: uuid | null}
  Summary {text, matches: [str], gaps: [str]}
POST /api/searches/{id}/listings/{listing_id}/route  {trip: "place|mode"} -> Route
  Route {minutes, parts: [{mode: walk|transit|drive|bike, minutes, line, from_stop, to_stop, path}]}
Home + highlights: [{title, body}]
describe_listing(listing, preferences_text, context) -> dict   # raises when the model fails
get_trip_route(lat, lon, destination, mode) -> dict | None
```

- The fingerprint covers the listing's own facts, the wishes, facing, trips and limits, and what the person wrote in chat. Not rank, scores or trip times. The same fingerprint costs nothing, and a second request while one is being written gets the same run.
- Context is what the person wrote, newest last, at most 2,000 characters, so no extra model call is made to condense it.
- A summary that fails gives its unit back.
- The route request is made in the API, not the worker: one short call (5 s at most), with no database transaction open. Only for trips the home has. Destination coordinates come from the same lookup as the ranking.

- [ ] Failing tests: made once, then reused; made again after a new wish, a new message or a changed listing; not after a new ranking alone; works while a search runs; limits; a failure is refunded; no trip time reaches the prompt; expired or unknown home is not found; route parts merge walking, name lines and add up; a Google failure is `route_unavailable` and refunded; Streamlit's analysis gives what it gave.
- [ ] Implement, run, commit.

### Task 6: Saving, searching again and export

**Files:** Modify `api/searches.py`, `db/searches.py`, `db/runs.py`, `workflows/preference_search.py`, `worker/runner.py`; test `tests/service/test_searches.py`, `test_start_run.py`, `test_export.py`.

**Interfaces — produces:** `PATCH /api/searches/{id} {title?: 1..80, saved?}` and `DELETE /api/searches/{id}`, both 204; `RunRequest.fresh: bool = false`, with which unchanged criteria fetch again; `GET /api/searches/{id}/export?format=csv|xlsx&sort=match|price|commute`; `SearchSummary` + `title, saved`.

- The list has every saved search first, then the 50 newest others.
- The file holds the homes on screen in the order on screen, the criteria, and summaries already written. It makes no paid call, and leaves out agent names, as the screens do.
- Deleting a search ends its run; what it used still counts.

- [ ] Failing tests for each point, and: `fresh` is counted as city searches; a cell that begins with `=` is not a formula; an empty search exports nothing (`not_ready`).
- [ ] Implement, run, commit.

### Task 7: Account

**Files:** Create `api/account.py`; modify `db/preferences.py`, `db/access.py`, `api/auth.py`, `api/views.py`, `admin.py`; test `tests/service/test_account.py`, `test_admin.py`.

**Interfaces — produces:**

```text
GET /api/account -> {email, name, defaults: Criteria | null, usage: [{kind, used, limit}]}
PUT /api/account/defaults (RequestedCriteria)    DELETE /api/account/defaults
PATCH /api/account/look {view?, pin_label?}      DELETE /api/account
SearchView + defaults: Criteria | null, budgets: {for_rent, for_sale}
rental-search-admin import-preferences PATH
```

- A search that was never run opens with the defaults. Saving them for rent leaves the purchase budget alone, and the other way round.
- Signing in sets the two look cookies from the account, so a new device opens in the chosen view.
- Deleting removes the person's row and everything that hangs from it, signs out everywhere, and leaves usage rows without a person. The invite stays, and the screen says so.
- The import takes rows of `users` and `preferences` from the SQLite file, matched by Google's subject id, puts the budget under the type saved with it, and never replaces defaults already there. Run twice, it changes nothing the second time.

- [ ] Failing tests for each point; then implement, run the whole Python suite, `scripts/export_openapi.py`, `npm run types`, commit.

### Task 8: The assistant on screen

**Files:** Create `web/src/assistant/{assistant-panel,conversation,question,composer,rich-text}.tsx`; modify `api/client.ts`, `api/service-client.ts`, `sample/sample-client.ts`, `workspace/{use-run,workspace,header,view-switch,failure-text}`; test beside each.

**Interfaces — produces:** `SearchClient.send(view, message: Message, signal): AsyncIterable<RunEvent>` with `Message = {text} | {questionId, selected} | {questionId, text}`; `RunEvent` + `{type: "step", seq, label, done, ok}`, `{type: "text", text}`, `{type: "textReset"}`; `useRun` + `send`, `reply: {text, steps}`, `sent`.

- Laptop: "Assistant" in the header opens the panel where details dock. Details cover it and closing them brings it back. Phone: the third item of the bottom bar, full screen, input above the keyboard.
- The form follows a criteria change, as it does for a newer copy of the search. Above the homes: "Narrowed by the assistant: townhouses only. Ask it to show all again, or search again."
- The conversation is a log that reads out finished answers, not each piece. A failed message goes back to the input. While something runs, "Stop" takes the place of "Send".
- First use offers three starting points that only fill the input.

- [ ] Failing tests: pieces join and reset; steps tick off; a question with buttons, one with checkboxes, typing instead; raw HTML, images and foreign links are not rendered; a draft survives switching views and opening details; a failed message returns.
- [ ] Implement; `npm run check`, `npm test`; sample browser tests `e2e/assistant.spec.ts` at both sizes with axe; look at it at 1440 and 390 px; commit.

### Task 9: Details

**Files:** Create `web/src/details/{summary,trips}.tsx`, `web/src/lib/polyline.ts`; modify `details.tsx`, `map/{home-map,google-map}.tsx`, the clients; test beside each.

- "Summary written by AI" stands above "From the listing". It is asked for after a home has been open for one second. Loading, limit and failure each say what to do, and the facts stay.
- "Good to know" lists the highlights, "Worth asking about" the criteria nobody stated.
- The first trip's route is fetched with the same wait, others on "Show route". "Leaving now: 5 min walk, 14 min Expo Line, 3 min walk." Drawn on the Google map only.

- [ ] Failing tests, including Review Focus 5; implement; check, commit.

### Task 10: Saving, export and account on screen

**Files:** Create `web/src/workspace/{save-search,export-menu}.tsx`, `web/src/app/account/page.tsx`, `web/src/account/account-page.tsx`; modify header, results bar, search list, search form, account menu, draft; test beside each.

- "Save search" asks for a name, filled in already; then it reads "Saved" and can rename, unsave or delete. `/search` lists "Saved searches" above "Recent searches".
- "Search again" beside the age of the homes says how many city searches it uses.
- "Save as my defaults" in the search form. Changing Rent or Buy brings up that type's saved budget.
- `/account`: who you are, defaults with "Clear", today's use, "Delete account" with a confirmation that says what goes and what stays.

- [ ] Failing tests, implement, check, sample browser tests, commit.

### Task 11: All of it together

- [ ] Scripted model in `sample_providers`, so `--samples` has a working assistant that answers a few kinds of request and says it is a sample.
- [ ] `web/e2e-service/{assistant,details,account}.spec.ts`, laptop and phone: ask and see the filter change; question answered after a reload; reload during an answer; stop; limit reached; summary made once; save, rename, reopen, search again; export file has the homes on screen; defaults fill a new search; delete account.
- [ ] `docs/architecture.md`, `docs/configuration.md`, `README.md`, the spec's milestone list and "Changes" section.
- [ ] Every check: whole Python suite, `npm run check`, `npm test`, `npm run e2e`, `npm run e2e:service`. Then by hand at 1440 and 390 px on made-up homes.
- [ ] Pull request on top of `refactor/ui-workflows`, code review, fixes.

The user said on 2027-01-01 to build without waiting for approval of this plan, to open the pull request, review it and fix what the review finds. Real searches, model calls and merging still need a yes.
