# UI-Free Workflows Implementation Plan (Milestone 1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the search, chat-result, display and analysis logic out of the Streamlit files into a `workflows/` package that any interface can call, with the Streamlit app behaving as it does today.

**Architecture:** Workflows take a `SearchState` value and return a new one. They never read or write Streamlit's session. Streamlit keeps its session keys and converts them at the edge with two functions, `_read_search_state()` and `_write_search_state()`. End-to-end tests written first, against today's code, show that nothing changed.

**Tech Stack:** Python 3.10+, pytest, Streamlit's `AppTest`. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-31-web-ui-redesign-design.md`, mainly "Extracting logic from Streamlit" in section 6, and sections 7, 10 and 13.

## Global Constraints

- "The workflows take explicit inputs and return results, with no session global."
- "CLI and MCP server keep working throughout." Do not change `server.py`, or the agent loop in `client.py`.
- "Rewriting ranking, proximity or the agent's prompts" is out of scope.
- Nothing in `workflows/` or `listing_display.py` may import `streamlit`, `folium` or `pydeck`, directly or indirectly.
- Workflows never mutate a `SearchState` or a list they were given.
- User-facing wording stays exactly as it is now.
- Limits are still read through the context variables in `session_runtime`. The caller binds them, and a run stays on one thread.
- Run tests with the project's environment: `python -m pytest`, from the repository root.
- Baseline on 2027-01-01: 936 passed, 1 failed. The failure is `test_ui_assets.py::TestAnalysisIconAssets::test_all_declared_icon_files_exist` (an icon over 80 KB). It is unrelated, so leave it alone. "Full suite passes" below means no other failure.

## Review Focus

1. **The user clicks something while a paid search is being ranked.** The fetched homes must be recoverable without paying again. Task 4, `test_checkpoints_save_the_charge_then_the_fetched_homes`.
2. **Two people search at the same moment.** One person's identity or limits must not affect the other. Task 4, `test_two_runs_at_once_keep_their_own_limits`.
3. **The user types a new message while the assistant's question is waiting.** It must be refused clearly, because sending it would leave a tool call unanswered and the model provider would reject the conversation. Task 5, `test_message_is_refused_while_a_question_waits`.
4. **The commute text cannot be understood.** All homes stay visible, with a warning. Task 3, `test_unparsed_commute_keeps_every_home_and_warns`.
5. **A city list has blanks, repeats or too many cities.** Blanks and repeats are dropped, and more than 25 cities is rejected before anything is fetched. Task 7, `test_too_many_cities_is_rejected_before_fetching`.

## File Structure

| File | Responsibility |
|---|---|
| Create `src/rental_search_agent/listing_display.py` | Pure facts about one listing for display: price, rank, match, address, commute |
| Create `src/rental_search_agent/workflows/__init__.py` | Package docstring only |
| Create `src/rental_search_agent/workflows/state.py` | `SearchState` |
| Create `src/rental_search_agent/workflows/display.py` | Which homes to show, in what order |
| Create `src/rental_search_agent/workflows/preference_search.py` | Fetch or re-rank from saved preferences |
| Create `src/rental_search_agent/workflows/agent_results.py` | Messages in, agent results applied |
| Create `src/rental_search_agent/workflows/analysis.py` | Inputs for, and running of, one listing analysis |
| Modify `streamlit_app.py`, `streamlit_results.py` | Call the above |
| Modify `search_regions.py`, `preference_resolution.py` | City lists |
| Modify `docs/architecture.md` | Add a row to "Key modules" for each new module, in the task that creates it |

## Before Task 1

- [ ] Create the branch `refactor/ui-workflows` from `main`. Leave the existing changes to `todo`, `.claude/` and `scripts/test_rental_search_live.py` alone, and never stage them.
- [ ] Commit the design, mockups and this plan to the branch: `git add docs/superpowers && git commit -m "docs: web UI design and milestone 1 plan"`.

---

### Task 1: Safety net around today's app

**Files:**
- Create: `tests/fixtures/app_harness.py`, `tests/integration/test_streamlit_flows.py`

Both are already written and were run against today's code (14 passed). They are in `docs/superpowers/plans/2027-01-01-ui-workflows-safety-net/`. They run the real app and replace only the outer edges: the listing source, model clients, scoring and the preferences file.

**Interfaces:**
- Produces: `running_app(tmp_path, monkeypatch, *, prefs, backend, guest=False, turns=(), summary="", analysis="{}")`, `FakeBackend`, `press(app, label)`, `say(app, text)`, `tool_call(name, args, call_id)`.

- [ ] **Step 1: Move the two files** to the paths above with `git mv`, without editing them.
- [ ] **Step 2: Run** `python -m pytest tests/integration/test_streamlit_flows.py -q`. Expected: 14 passed.
- [ ] **Step 3: Prove the net catches a break.** In `_apply_pipeline_to_session`, temporarily change `result.last_sort_by` to `None` and rerun. Expected: `test_first_search_fetches_and_ranks` fails. Undo the change and rerun: 14 passed.
- [ ] **Step 4: Commit** `test: pin Streamlit search, chat and analysis behaviour end to end`.

**From here on, neither file may be edited in this milestone.** If one fails, the code is wrong.

---

### Task 2: Listing facts without Streamlit

**Files:**
- Create: `src/rental_search_agent/listing_display.py`, `tests/unit/test_ui_free_modules.py`
- Modify: `src/rental_search_agent/streamlit_results.py`, `docs/architecture.md`

**Interfaces:**
- Produces: the functions below, with names, signatures and bodies unchanged. Later tasks use `listing_match_score(listing_or_score) -> float | None`.

- [ ] **Step 1: Write the failing tests**

```python
"""Modules shared with the web app must load without any Streamlit UI library."""

import pkgutil
import subprocess
import sys

import rental_search_agent


def _shared_modules():
    names = ["rental_search_agent.listing_display"]
    for m in pkgutil.walk_packages(rental_search_agent.__path__, "rental_search_agent."):
        if m.name.startswith("rental_search_agent.workflows"):
            names.append(m.name)
    return names


def test_shared_modules_do_not_load_streamlit():
    code = (
        "import importlib, sys\n"
        f"for name in {_shared_modules()!r}: importlib.import_module(name)\n"
        "print(sorted({'streamlit', 'folium', 'pydeck'} & set(sys.modules)))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_streamlit_results_uses_the_shared_helpers():
    from rental_search_agent import listing_display, streamlit_results

    for name in ("listing_match_score", "listing_rank", "parse_proximity_display", "_format_listing_price"):
        assert getattr(streamlit_results, name) is getattr(listing_display, name)
```

If the subprocess cannot find the package because it is not installed, pass `env={**os.environ, "PYTHONPATH": "src"}`.

- [ ] **Step 2: Run** `python -m pytest tests/unit/test_ui_free_modules.py -q`. Expected: both fail, `listing_display` not found.
- [ ] **Step 3: Move these from `streamlit_results.py` to `listing_display.py`** and import them back into `streamlit_results.py`, so existing imports keep working:
  - Constants: `_SORT_BY_LABELS`, `_TRANSIT_LOCATION_ALIASES`, `_MODE_WORDS`, `_UNAVAILABLE_TOKENS`.
  - Values: `_is_finite_number`, `_finite_or_none`, `_plain_display_text`, `format_sort_by_label`, `ordered_by_caption`, `format_map_coverage`.
  - Match and identity: `listing_match_score`, `match_score_display`, `_format_match_score`, `listing_address_parts`, `listing_rank`, `listing_result_identity`.
  - Commute: `ProximityDisplayItem`, `_is_nearest_transit`, `_split_proximity_key`, `_available_proximity_text`, `parse_proximity_display`, `proximity_unavailable_summary`, `format_proximity_caption`, `_format_proximity_display`, `proximity_card_lines`.
  - Facts: `listing_tag_labels`, `_format_tags`, `_format_days_on_market`, `_format_bedrooms`, `format_property_basics`, `_format_listing_price`, `_format_map_price_label`.

  Anything that returns HTML, touches `st`, or names a widget stays where it is.
- [ ] **Step 4: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 5: Commit** `refactor: move listing display facts out of Streamlit`.

---

### Task 3: Search state and what to display

**Files:**
- Create: `workflows/__init__.py`, `workflows/state.py`, `workflows/display.py`, `tests/unit/test_workflow_display.py`
- Modify: `streamlit_app.py`, `tests/unit/test_streamlit_helpers.py`, `docs/architecture.md`

**Interfaces:**
- Consumes: `listing_match_score` from Task 2.
- Produces:

```python
# workflows/state.py
@dataclass(frozen=True)
class SearchState:
    messages: list[dict] = field(default_factory=list)
    display_list: list[dict] = field(default_factory=list)
    master_list: list[dict] = field(default_factory=list)
    search_master: list[dict] = field(default_factory=list)   # homes exactly as fetched
    display_source: str | None = None
    last_sort_by: str | None = None
    warnings: list[str] = field(default_factory=list)
    pending_ask: dict | None = None
    searches_used: int = 0

    def raw_listings(self) -> list[dict]: ...      # search_master, else recovered from messages
    def last_filters(self) -> dict | None: ...     # get_last_rental_search_filters(messages)
    def has_results(self) -> bool: ...             # display_list or search_master is non-empty

# workflows/display.py
ParsedRules = tuple[str, list[ProximityRule]]      # the commute text and what it parsed to

@dataclass(frozen=True)
class DisplayListings:
    listings: list[dict]
    parsed_rules: ParsedRules | None
    warning: str | None = None

def sort_by_match_score(listings: list[dict]) -> list[dict]: ...
def listings_for_display(
    state: SearchState, proximity_text: str, *, parsed_rules: ParsedRules | None = None
) -> DisplayListings: ...

# streamlit_app.py
def _read_search_state() -> SearchState: ...
def _write_search_state(state: SearchState) -> None: ...
```

- [ ] **Step 1: Write the failing tests.** Move `TestApplyDefaultMatchScoreSort` and `test_proximity_safeguard_preserves_rank_across_filter_roundtrip` here from `test_streamlit_helpers.py`. Keep their data and assertions; change only the calls, to `sort_by_match_score(...)` and `listings_for_display(...).listings`, and the patch target, to `rental_search_agent.workflows.display.parse_proximity_preferences`. Then add:

```python
PARSE = "rental_search_agent.workflows.display.parse_proximity_preferences"
RULE = ProximityRule(location="downtown", mode="drive", max_minutes=15)


def home(id, minutes, score=None):
    base = sample_listing(id=id).model_dump()
    return {**base, "rank": int(id), "match_score": score,
            "proximity": {"downtown|drive": {"duration_min": minutes, "distance_km": 5}}}


def enriched(**kwargs):
    return SearchState(display_list=[home("1", 10, 0.5), home("2", 20, 0.9), home("3", 12, 0.8)],
                       display_source="enrich", **kwargs)


def test_commute_limit_applies_and_rules_are_returned_for_reuse():
    with patch(PARSE, return_value=[RULE]) as parse:
        first = listings_for_display(enriched(), "15 min to downtown")
        again = listings_for_display(enriched(), "15 min to downtown", parsed_rules=first.parsed_rules)
    assert [x["id"] for x in first.listings] == [x["id"] for x in again.listings] == ["3", "1"]
    assert parse.call_count == 1


def test_changed_commute_text_is_parsed_again():
    with patch(PARSE, return_value=[RULE]) as parse:
        listings_for_display(enriched(), "new text", parsed_rules=("old text", [RULE]))
    assert parse.call_count == 1


def test_unparsed_commute_keeps_every_home_and_warns():
    with patch(PARSE, side_effect=ValueError("nonsense")):
        shown = listings_for_display(enriched(), "near the good place")
    assert len(shown.listings) == 3
    assert shown.warning == "Could not parse proximity preferences; showing results unfiltered."


def test_explicit_sort_is_left_alone():
    shown = listings_for_display(enriched(last_sort_by="price"), "")
    assert [x["id"] for x in shown.listings] == ["1", "2", "3"]


def test_raw_listings_are_recovered_from_the_conversation():
    messages = make_rental_search_tool_messages({"location": "Vancouver"}, {"listings": [home("1", 10)]})
    assert [x["id"] for x in SearchState(messages=messages).raw_listings()] == ["1"]
```

- [ ] **Step 2: Run** `python -m pytest tests/unit/test_workflow_display.py -q`. Expected: fails, `workflows` not found.
- [ ] **Step 3: Implement the three workflow files.** Rules, all from today's code:
  - The commute limit applies only when there is commute text, `display_source == "enrich"` and there are homes.
  - Saved rules are reused only when their text matches and they are not empty. Otherwise parse, and return the new pair.
  - If filtering itself fails, log a warning and show the unfiltered homes with no user-facing warning.
  - Put each home's `rank` back after filtering, because `filter_listings` drops it.
  - Then sort by match score, only when `last_sort_by` is `None`, `"semantic_score"` or `"match_score"`. Keep the existing comments explaining why.
- [ ] **Step 4: Switch Streamlit.**
  - `_read_search_state` and `_write_search_state` map fields to the session keys of the same name, except `warnings` ↔ `apply_warnings` and `searches_used` ↔ `anon_searches_used`. Reads use `.get` with the field's default, because tests use partial sessions.
  - `_main_body` calls `listings_for_display` with `parsed_rules` from the `proximity_parsed_rules` session key, stores the returned pair there, and shows `warning` with `st.warning`.
  - Replace `_search_master_listings()` with `_read_search_state().raw_listings()`.
  - Delete `_apply_proximity_filter_safeguard`, `_apply_default_match_score_sort` and `_search_master_listings`.
  - Delete the second filter-and-sort block in `_main_body`, just before its `st.rerun()`. Its result is never used.
- [ ] **Step 5: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 6: Commit** `refactor: add SearchState and a UI-free display workflow`.

---

### Task 4: Preference search

**Files:**
- Create: `workflows/preference_search.py`, `tests/unit/test_workflow_preference_search.py`
- Modify: `streamlit_app.py`, `tests/unit/test_streamlit_helpers.py`, `tests/unit/test_streamlit_progress.py`, `docs/architecture.md`

**Interfaces:**
- Consumes: `SearchState` (Task 3).
- Produces:

```python
@dataclass(frozen=True)
class PreferenceSearchOutcome:
    status: Literal["completed", "rejected", "failed"]   # rejected: never ran. failed: the source failed
    kind: Literal["scrape", "rerank"] | None             # None when the form was incomplete
    state: SearchState

def plan_preference_search(
    state: SearchState, new_prefs: Mapping[str, Any], previous_prefs: Mapping[str, Any] | None
) -> SidebarSearchRequest: ...

def run_preference_search(
    state: SearchState,
    new_prefs: Mapping[str, Any],
    previous_prefs: Mapping[str, Any] | None,
    *,
    policy: CapabilityPolicy,
    progress: ProgressCallback | None = None,
    checkpoint: Callable[[SearchState], None] | None = None,
) -> PreferenceSearchOutcome: ...
```

`plan_preference_search` wraps `prepare_sidebar_search`. The web app will also use it to label the button "Search" or "Update ranking".

- [ ] **Step 1: Write the failing tests**

```python
MODULE = "rental_search_agent.workflows.preference_search."
PREFS = {"location": "Vancouver", "min_bedrooms": "1"}


def policy(kind="dev", used=0):
    principal = Principal(kind=kind)
    set_runtime(principal, searches_used=used)
    return CapabilityPolicy(principal=principal, searches_used=used)


def found(n=2):
    return RentalSearchResponse(listings=sample_listings(n), total_count=n)


def run(state=SearchState(), prefs=PREFS, previous=None, **kwargs):
    kwargs.setdefault("policy", policy())
    return run_preference_search(state, prefs, previous or {}, **kwargs)


def test_fetch_then_rerank():
    with patch(MODULE + "search", return_value=found()) as search:
        first = run()
        second = run(first.state, previous=PREFS)
    assert search.call_count == 1
    assert (first.status, first.kind, second.status, second.kind) == ("completed", "scrape", "completed", "rerank")
    assert second.state.search_master == first.state.search_master
    assert len(second.state.messages) == len(first.state.messages) + 2


def test_input_state_is_not_changed():
    before = SearchState(messages=[{"role": "system", "content": "s"}], warnings=["old"])
    copy = deepcopy(before)
    with patch(MODULE + "search", return_value=found()):
        run(before)
    assert before == copy


@pytest.mark.parametrize("prefs, kind, used, text, got_kind", [
    ({"location": "", "min_bedrooms": "1"}, "dev", 0, "Enter a location to search.", None),
    (PREFS, "guest", 3, "You've used all 3 free searches", "scrape"),
    ({**PREFS, "location": "Metro Vancouver"}, "guest", 0, "Multi-city metro search", "scrape"),
])
def test_rejected_before_fetching(prefs, kind, used, text, got_kind):
    old = SearchState(display_list=[{"id": "old"}], searches_used=used)
    events = []
    with patch(MODULE + "search") as search:
        out = run(old, prefs, policy=policy(kind, used), progress=lambda *a, **k: events.append(a[:3]))
    search.assert_not_called()
    assert (out.status, out.kind) == ("rejected", got_kind)
    assert out.state.warnings[0].startswith(text)
    assert out.state.display_list == [{"id": "old"}] and out.state.searches_used == used
    assert events[-1] == (STAGE_PREPARE, PHASE_END, False)


@pytest.mark.parametrize("error, warning", [
    (SearchBackendError("source down"), "source down"),
    (RuntimeError("boom"), "Search failed: boom"),
])
def test_failure_keeps_results_and_still_counts(error, warning):
    with patch(MODULE + "search", side_effect=error):
        out = run(SearchState(display_list=[{"id": "old"}]), policy=policy("guest"))
    assert (out.status, out.kind, out.state.warnings) == ("failed", "scrape", [warning])
    assert out.state.display_list == [{"id": "old"}]
    assert out.state.searches_used == get_searches_used() == 1


def test_checkpoints_save_the_charge_then_the_fetched_homes():
    saved = []
    with (
        patch(MODULE + "search", return_value=found()),
        patch(MODULE + "apply_search_preferences", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        run(policy=policy("guest"), checkpoint=saved.append)
    assert [(s.searches_used, len(s.raw_listings())) for s in saved] == [(1, 0), (1, 2)]


def test_two_runs_at_once_keep_their_own_limits():
    both_searching = Barrier(2, timeout=10)

    def slow_search(_filters):
        both_searching.wait()
        return found()

    def one(kind, used):
        out = run(policy=policy(kind, used), state=SearchState(searches_used=used))
        return out.state.searches_used, get_searches_used(), get_runtime_principal().kind

    with patch(MODULE + "search", side_effect=slow_search), ThreadPoolExecutor(2) as pool:
        guest, dev = pool.submit(one, "guest", 1), pool.submit(one, "dev", 0)
        assert guest.result() == (2, 2, "guest")
        assert dev.result() == (0, 0, "dev")
```

These tests must not call a model, so also add an autouse fixture that patches `rental_search_agent.preference_apply.score_listings_by_preferences` with `fake_scores` from `tests/fixtures/app_harness.py`.

- [ ] **Step 2: Run** `python -m pytest tests/unit/test_workflow_preference_search.py -q`. Expected: fails, module not found.
- [ ] **Step 3: Implement**, moving the body of `_run_sidebar_search`. Keep its log messages, warning texts, progress events and run-id handling. The order matters:
  1. Prepare starts. Reject an incomplete form, then a guest with no searches left.
  2. Fetch path: build the filters, then reject several cities for a guest. Prepare ends, Search starts.
  3. `policy.record_scrape()`, `set_searches_used(...)`, then `checkpoint` with the new count. This comes before the fetch, so a failed fetch still counts.
  4. Fetch. On success, `set_has_results(True)`, append the search messages, then `checkpoint` with **only** messages and count changed.
  5. `apply_search_preferences(..., search_stage="close")`, then return the full state, with `search_master` set to the fetched homes.
  6. Re-rank path: rank `state.raw_listings()` with `search_stage="omit"` and leave `search_master` as it was.
- [ ] **Step 4: Switch Streamlit.** `_run_sidebar_search` keeps its signature and becomes: bind the runtime, build the policy, call the workflow with `checkpoint=_write_search_state`, then write the final state. `_execute_preference_search` calls `plan_preference_search`. Delete `_apply_pipeline_to_session`.
- [ ] **Step 5: Update tests that name the old location.** In `TestRunSidebarSearch`, patch `rental_search_agent.workflows.preference_search.search` instead of `streamlit_app.search`, and change nothing else. In `test_sidebar_and_chat_use_same_central_component`, replace the `STAGE_PREPARE` source check with `assert "run_preference_search" in sidebar_src`.
- [ ] **Step 6: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 7: Commit** `refactor: move preference search into a workflow`.

---

### Task 5: Chat messages and agent results

**Files:**
- Create: `workflows/agent_results.py`, `tests/unit/test_workflow_agent_results.py`
- Modify: `streamlit_app.py`, `docs/architecture.md`

`client.run_agent_step_events` is already free of any UI, so it is not wrapped. This task covers what happens before and after it.

**Interfaces:**
- Consumes: `SearchState` (Task 3).
- Produces:

```python
def build_system_content(prefs: Mapping[str, Any]) -> str: ...
def refresh_system_message(messages: list[dict], prefs: Mapping[str, Any]) -> list[dict]: ...
def append_user_message(state: SearchState, text: str) -> SearchState: ...
def answer_question(state: SearchState, answer: str | list[str] | None) -> SearchState: ...
def apply_agent_result(
    state: SearchState, *, messages: list[dict], listing_state: dict | None, ask_user_payload: dict | None
) -> SearchState: ...
```

- [ ] **Step 1: Write the failing tests**

```python
ASK = {"tool_call_id": "ask-1", "prompt": "Which?", "choices": ["A", "B"]}
OLD = SearchState(display_list=[{"id": "old"}], master_list=[{"id": "old"}], search_master=[{"id": "raw"}],
                  display_source="score", last_sort_by="match_score")


def test_system_message_is_replaced_not_added():
    messages = [{"role": "system", "content": "x"}, {"role": "user", "content": "hi"}]
    out = refresh_system_message(messages, {"location": "Burnaby"})
    assert [m["role"] for m in out] == ["system", "user"]
    assert "location = 'Burnaby'" in out[0]["content"]
    assert messages[0]["content"] == "x"
    assert refresh_system_message([], {})[0]["role"] == "system"


@pytest.mark.parametrize("multiple, answer, content", [
    (False, "A", {"answer": "A"}), (False, None, {"answer": ""}),
    (True, ["A", "B"], {"selected": ["A", "B"]}), (True, "A", {"selected": ["A"]}), (True, None, {"selected": []}),
])
def test_answer_becomes_the_tool_result(multiple, answer, content):
    out = answer_question(SearchState(pending_ask={**ASK, "allow_multiple": multiple}), answer)
    assert out.pending_ask is None
    assert (out.messages[-1]["role"], out.messages[-1]["tool_call_id"]) == ("tool", "ask-1")
    assert json.loads(out.messages[-1]["content"]) == content


def test_message_is_refused_while_a_question_waits():
    with pytest.raises(ValueError, match="Answer the question first"):
        append_user_message(SearchState(pending_ask=ASK), "hello")


def test_answer_needs_a_question():
    with pytest.raises(ValueError, match="no question"):
        answer_question(SearchState(), "A")


def test_turn_without_listing_changes_keeps_the_results():
    messages = [{"role": "assistant", "content": "Hi"}]
    for listing_state in (None, {"display_source": None, "display_list": []}):
        out = apply_agent_result(OLD, messages=messages, listing_state=listing_state, ask_user_payload=None)
        assert out.messages == messages
        assert (out.display_list, out.search_master, out.last_sort_by) == ([{"id": "old"}], [{"id": "raw"}], "match_score")


def test_new_results_replace_the_old_ones_even_when_empty():
    new = {"display_list": [], "master_list": None, "search_master": [{"id": "n"}],
           "display_source": "filter", "last_sort_by": None}
    out = apply_agent_result(OLD, messages=[], listing_state=new, ask_user_payload=ASK)
    assert (out.display_list, out.master_list, out.search_master) == ([], [], [{"id": "n"}])
    assert (out.display_source, out.last_sort_by, out.pending_ask) == ("filter", None, ASK)
```

- [ ] **Step 2: Run** `python -m pytest tests/unit/test_workflow_agent_results.py -q`. Expected: fails, module not found.
- [ ] **Step 3: Implement**, moving the rules from `_apply_listing_state`, `_build_answer_json` and `_build_system_content`. When `listing_state` has no `search_master` key and the state has none, recover it from `messages` with `_get_master_listings_from_messages`. A `None` payload leaves `pending_ask` as it was.
- [ ] **Step 4: Switch Streamlit.**
  - Add `_finish_agent_step(payload, listing_state) -> None`. It applies the result through `_read_search_state` and `_write_search_state`, then calls `_sync_preferences_from_file()` only when `listing_state` is not `None`. Use it in both places that run an agent step, after `_sync_searches_from_runtime()`.
  - `_run_user_prompt` uses `append_user_message`, and `_render_ask_form` uses `answer_question`.
  - `_build_system_content()` stays as a one-line wrapper, because tests replace it by name.
  - Delete `_apply_listing_state` and `_build_answer_json`.
- [ ] **Step 5: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 6: Commit** `refactor: move chat message and result handling into a workflow`.

---

### Task 6: Listing analysis

**Files:**
- Create: `workflows/analysis.py`, `tests/unit/test_workflow_analysis.py`
- Modify: `streamlit_app.py`, `docs/architecture.md`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class AnalysisInputs:
    preferences_text: str
    stored_prefs: dict
    chat_criteria: dict
    proximity_rules: list[dict]
    effective_prefs: EffectiveSearchPreferences

def prepare_analysis(prefs: Mapping[str, Any], messages: list[dict]) -> AnalysisInputs | None: ...
def run_analysis(listing: dict, inputs: AnalysisInputs, *, conversation_context: str = "") -> dict: ...
```

`prepare_analysis` returns `None` when there are no preferences to compare with. `run_analysis` returns `{"error": str}` on failure and never raises. Permission checks (`can_analyze`) and caching stay with the caller.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("prefs, text", [
    ({"qualitative_preferences": "balcony"}, "balcony"),
    ({"proximity_preferences": "15 min to work"}, "Proximity: 15 min to work"),
    ({"preferred_directions": "west"}, "Facing: West"),
    ({"qualitative_preferences": "balcony", "proximity_preferences": "15 min to work", "preferred_directions": "west"},
     "balcony\n\nProximity: 15 min to work\n\nFacing: West"),
    ({"budget_max": "3000"}, "Match my search preferences"),
])
def test_preference_text(prefs, text):
    assert prepare_analysis(prefs, []).preferences_text == text


def test_nothing_to_compare():
    assert prepare_analysis({"location": "Vancouver", "listing_type": "for_rent"}, []) is None


def test_chat_criteria_win_and_placeholder_text_is_not_scored():
    messages = make_rental_search_tool_messages({"location": "Vancouver", "price_max": 2500}, {"listings": []})
    prefs = {"budget_max": "3000", "qualitative_preferences": "Match my search preferences"}
    effective = prepare_analysis(prefs, messages).effective_prefs
    assert effective.budget_max == 2500
    assert effective.qualitative_preferences == ""


def test_run_passes_inputs_through_and_reports_failure():
    inputs = prepare_analysis({"qualitative_preferences": "balcony"}, [])
    target = "rental_search_agent.workflows.analysis.analyze_listing_against_preferences"
    with patch(target, return_value={"match_score_pct": 80}) as analyze:
        assert run_analysis({"id": "1"}, inputs) == {"match_score_pct": 80}
    assert analyze.call_args.args == ({"id": "1"}, "balcony")
    assert analyze.call_args.kwargs["conversation_context"] is None
    assert analyze.call_args.kwargs["effective_prefs"] is inputs.effective_prefs
    with patch(target, side_effect=ValueError("no score")):
        assert run_analysis({"id": "1"}, inputs) == {"error": "no score"}
```

- [ ] **Step 2: Run** `python -m pytest tests/unit/test_workflow_analysis.py -q`. Expected: fails, module not found.
- [ ] **Step 3: Implement**, moving the analysis block of `_main_body`. Qualitative text is added to `chat_criteria` only when it is not empty and not a placeholder, as now.
- [ ] **Step 4: Switch Streamlit.** `_main_body` keeps the permission message, the "Set Search Preferences…" message, the conversation-summary cache keyed on message count, the result cache and all rendering. Everything between those calls `prepare_analysis` and `run_analysis`. Pass `inputs.effective_prefs.preferred_directions` to `render_listing_analysis`.
- [ ] **Step 5: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 6: Commit** `refactor: move listing analysis preparation into a workflow`.

---

### Task 7: Search a chosen list of cities

**Files:**
- Modify: `search_regions.py`, `preference_resolution.py` (the list branch for `location` in `chat_criteria_to_partial`)
- Test: `tests/unit/test_search_regions.py`, `tests/unit/test_preference_apply.py`, `tests/unit/test_workflow_preference_search.py`

The saved `location` stays one piece of text, so the file, SQLite and the assistant's prompt need no new field. Several cities are joined with `"; "`. City labels contain commas but never semicolons.

This also fixes a bug found while planning. Cities chosen in chat are saved joined with commas ("Vancouver, BC, Burnaby, BC"), and the next sidebar search then treats that as one city. Besides this fix, the only visible change is that the sidebar's Location box now accepts "Vancouver; Burnaby". A value already saved in the broken form is not repaired, so the user retypes it.

**Interfaces:**
- Produces: `format_search_locations(cities: Iterable[str]) -> str`. `resolve_search_location_input(text: str) -> str | list[str]` keeps its signature.

- [ ] **Step 1: Write the failing tests**

```python
# test_search_regions.py
def test_format_drops_blanks_and_repeats_and_ignores_order():
    a = format_search_locations(["Vancouver, BC", " ", "Burnaby, BC", "vancouver, bc"])
    assert a == format_search_locations(["Burnaby, BC", "Vancouver, BC"]) == "Burnaby, BC; Vancouver, BC"

def test_resolve_city_list():
    assert resolve_search_location_input("Burnaby, BC; ; Vancouver, BC") == ["Burnaby, BC", "Vancouver, BC"]
    assert resolve_search_location_input("Vancouver, BC;") == "Vancouver, BC"
    assert resolve_search_location_input(" ; ") == ""

def test_resolve_list_containing_a_metro():
    out = resolve_search_location_input("Metro Vancouver; Burnaby, BC; Victoria, BC")
    assert out.count("Burnaby, BC") == 1 and out[-1] == "Victoria, BC" and len(out) > 3

# test_preference_apply.py
def test_cities_chosen_in_chat_survive_into_the_next_form_search():
    saved = fill_empty_stored_from_chat({}, {"location": ["Vancouver, BC", "Burnaby, BC"], "min_bedrooms": 1})
    assert filters_from_sidebar_prefs(saved)["location"] == ["Burnaby, BC", "Vancouver, BC"]

# test_workflow_preference_search.py
def test_too_many_cities_is_rejected_before_fetching():
    many = format_search_locations(f"City {i}, BC" for i in range(26))
    with patch(MODULE + "search") as search:
        out = run(prefs={**PREFS, "location": many})
    search.assert_not_called()
    assert out.status == "rejected"
    assert "at most 25 cities" in out.state.warnings[0]
```

- [ ] **Step 2: Run** the three files with `python -m pytest -q`. Expected: the new tests fail, `format_search_locations` not found.
- [ ] **Step 3: Implement.** `format_search_locations` strips, drops blanks, drops repeats ignoring case (first spelling wins) and sorts ignoring case. Sorting means the same cities in another order do not count as a change and trigger a paid search. `resolve_search_location_input` splits on `;` when present, resolves each part as it does today, and flattens without repeats, keeping order. One city returns a string. `chat_criteria_to_partial` joins lists with `format_search_locations`.
- [ ] **Step 4: Run** `python -m pytest -q`. Expected: full suite passes.
- [ ] **Step 5: Commit** `feat: support a chosen list of cities in saved preferences`.

---

## Finish

- [ ] `git diff main --stat` shows no change to `server.py`, `client.py` or `agent.py`, and the two Task 1 files match the copies first committed.
- [ ] `python -m pytest -q` passes, apart from the known icon failure.
- [ ] `python -c "import rental_search_agent.server, rental_search_agent.client"` succeeds.
- [ ] Start the app, load the page and open the preferences form, without searching. A real search costs money, so ask the user before running one. If they agree: one city, one search, one re-rank, one chat message and one analysis.

## Not in this milestone

- Separate rent and purchase budgets, the view choice and the pin-label choice. They need the new account storage (milestone 3).
- Showing which cities failed in a partly successful search. The data is already in the search message, and the web app will show it (milestone 4).
- Usage limits for signed-in users (milestone 3).
- Streamlit's progress panel is shared by everyone using one server. It is an existing flaw that goes away with Streamlit, and the workflows do not use it.
