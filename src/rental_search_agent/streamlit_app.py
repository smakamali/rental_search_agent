"""Streamlit chat UI for the rental search agent. Uses run_agent_step_events from client."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import streamlit as st

from rental_search_agent.api_config import has_api_credentials
from rental_search_agent.client import (
    _load_env_file,
    _make_llm_client,
    get_last_rental_search_filters,
    run_agent_step_events,
)
from rental_search_agent.chat_summary import summarize_conversation_for_preferences
from rental_search_agent.display_format import (
    escape_markdown_link_text as _escape_markdown_link_text,
    format_budget_input,
    listing_preference_chips,
    parse_budget_input,
    proximity_chips_from_rules,
    proximity_chips_from_text,
    safe_http_url as _safe_http_url,
)
from rental_search_agent.search_progress import (
    PHASE_END,
    PHASE_START,
    PROGRESS_CSS,
    STAGE_PREPARE,
    STAGE_SEARCH,
)
from rental_search_agent.streamlit_progress import (
    SearchProgressPanel,
    bind_search_progress_panel,
    bound_progress_callback,
    get_bound_search_progress_panel,
    search_workflow_pending,
)
from rental_search_agent.preferred_directions import (
    CANONICAL_DIRECTIONS,
    DIRECTION_LABELS,
    parse_preferred_directions,
    serialize_preferred_directions,
)
from rental_search_agent.preference_resolution import (
    PREF_KEYS,
    preferences_block as _shared_preferences_block,
)
from rental_search_agent.preference_store import (
    LOCAL_USER_ID,
    FilePreferenceStore,
    default_preferences_file_path,
    normalize_preferences,
)
from rental_search_agent.auth_principal import Principal, current_principal
from rental_search_agent.capability_policy import CapabilityPolicy
from rental_search_agent.session_runtime import (
    clear_runtime,
    get_searches_used,
    load_active_preferences,
    merge_guest_prefs_on_login,
    save_active_preferences,
    set_runtime,
)
from rental_search_agent.streamlit_analysis import render_listing_analysis
from rental_search_agent.streamlit_landing import (
    center_panel_kind,
    inject_landing_css,
    render_chat_empty_state,
    render_landing_page,
    render_zero_results,
    should_render_chat_empty_state,
)
from rental_search_agent.streamlit_results import (
    _analyze_button_key,
    _build_map_data,
    _format_bedrooms,
    _format_days_on_market,
    _format_listing_price,
    _format_map_price_label,
    _format_match_score,
    _listings_to_table_rows,
    consume_analyze_query_param,
    normalize_map_label_mode,
    normalize_results_view,
    render_search_results,
)
from rental_search_agent.streamlit_running_search import RunningSearch, ends_fetch
from rental_search_agent.workflows.agent_results import (
    answer_question,
    append_user_message,
    apply_agent_result,
    build_system_content,
)
from rental_search_agent.workflows.analysis import prepare_analysis, run_analysis
from rental_search_agent.workflows.display import listings_for_display
from rental_search_agent.workflows.preference_search import (
    plan_preference_search,
    run_preference_search,
)
from rental_search_agent.workflows.state import SearchState

logger = logging.getLogger(__name__)

INTERRUPTED_SEARCH_WARNING = (
    "That search was interrupted, so these homes may not be ranked yet. "
    "Press Search to rank them."
)


def _preferences_block(prefs: dict) -> str:
    """Build the search-relevant preferences block to inject into the system message."""
    return _shared_preferences_block(prefs)


def _preferences_file() -> Path:
    """Path to optional JSON file for persisting preferences across sessions."""
    return default_preferences_file_path()


def _load_preferences_from_file() -> dict:
    """Load preferences for tests / local file path injection."""
    return FilePreferenceStore(_preferences_file()).load(LOCAL_USER_ID)


def _save_preferences_to_file(prefs: dict) -> None:
    """Save preferences for tests / local file path injection."""
    FilePreferenceStore(_preferences_file()).save(LOCAL_USER_ID, prefs)


def _ensure_prefs_dict() -> dict:
    prefs = st.session_state.get("user_preferences")
    if not isinstance(prefs, dict):
        prefs = {k: "" for k in PREF_KEYS}
        st.session_state["user_preferences"] = prefs
    return prefs


def _read_search_state() -> SearchState:
    """The current search as a plain value. Tolerates a session that is only partly set up."""
    session = st.session_state
    return SearchState(
        messages=session.get("messages") or [],
        display_list=session.get("display_list") or [],
        master_list=session.get("master_list") or [],
        search_master=session.get("search_master") or [],
        display_source=session.get("display_source"),
        last_sort_by=session.get("last_sort_by"),
        warnings=session.get("apply_warnings") or [],
        pending_ask=session.get("pending_ask"),
        searches_used=int(session.get("anon_searches_used") or 0),
        fetched_prefs=session.get("fetched_prefs"),
    )


def _write_search_state(state: SearchState) -> None:
    """Store a workflow's result in the session keys the rest of this file reads."""
    st.session_state["messages"] = state.messages
    st.session_state["display_list"] = state.display_list
    st.session_state["master_list"] = state.master_list
    st.session_state["search_master"] = state.search_master
    st.session_state["display_source"] = state.display_source
    st.session_state["last_sort_by"] = state.last_sort_by
    st.session_state["apply_warnings"] = state.warnings
    st.session_state["pending_ask"] = state.pending_ask
    st.session_state["anon_searches_used"] = state.searches_used
    st.session_state["fetched_prefs"] = state.fetched_prefs


@contextmanager
def _running_search() -> Iterator[RunningSearch]:
    """Hold a search's results where a click that stops this script cannot lose them."""
    running = RunningSearch(st.session_state.get("apply_warnings") or [])
    st.session_state["_running_search"] = running
    with ends_fetch(running):
        yield running


@contextmanager
def _fetching(running: RunningSearch) -> Iterator[None]:
    """Later runs wait while this block runs. Skipped if one has already taken over."""
    if not running.begin_fetch():
        st.stop()
    with ends_fetch(running):
        yield


def _store_finished(running: RunningSearch, state: SearchState) -> None:
    running.finish(state)  # first: storing it in the session can itself be interrupted
    _write_search_state(state)
    st.session_state["_running_search"] = None


def _recover_interrupted_search() -> bool:
    """Store what an earlier run found before a click stopped it.

    Returns False if that run is still fetching homes. This run can then draw the page and
    note what was clicked, but must not start or change a search: its results are on their way.
    """
    running = st.session_state.get("_running_search")
    if running is None:
        return True
    if not running.take_over():
        return False
    state = running.state
    if state is not None:
        current = _read_search_state()
        warnings = list(state.warnings)
        unranked = state.display_source == "search"
        if not running.complete and unranked and state.search_master != current.search_master:
            warnings = [INTERRUPTED_SEARCH_WARNING]
        # Something clicked since may have left a warning of its own.
        warnings += [w for w in current.warnings if w not in (*running.warnings, *warnings)]
        _write_search_state(replace(state, warnings=warnings))
        st.session_state["messages"][0] = {"role": "system", "content": _build_system_content()}
    st.session_state["_running_search"] = None
    return True


def _wait_for_running_fetch() -> None:
    """Wait for homes an earlier run is fetching, then rerun to show them.

    Call this last, with the page drawn and any click already noted in the session, so that
    another click, which ends this wait and starts a new one, loses nothing.
    """
    running = st.session_state["_running_search"]
    while not running.wait_for_fetch(0.25):
        st.session_state.get("_running_search")  # lets a click stop this script
    st.rerun()


def _take_pending_answer() -> None:
    """Record an answer that was given to the assistant's question."""
    given = st.session_state.get("_pending_answer")
    if given is None:
        return
    pending = st.session_state.get("pending_ask")
    if pending is not None and pending.get("tool_call_id") == given["tool_call_id"]:
        st.session_state["_pending_agent_step"] = True
        _write_search_state(answer_question(_read_search_state(), given["answer"]))
    st.session_state["_pending_answer"] = None


def _bind_runtime() -> Principal:
    """Set session_runtime from Streamlit session + current principal."""
    principal = current_principal()
    prefs = _ensure_prefs_dict()
    searches_used = int(st.session_state.get("anon_searches_used") or 0)
    has_results = bool(st.session_state.get("display_list") or st.session_state.get("search_master"))
    set_runtime(
        principal,
        searches_used=searches_used,
        has_results=has_results,
        prefs_holder=prefs,
    )
    return principal


def _sync_searches_from_runtime() -> None:
    st.session_state["anon_searches_used"] = get_searches_used()


def _oidc_logged_in() -> bool:
    try:
        import streamlit as st

        user = getattr(st, "user", None)
        return bool(getattr(user, "is_logged_in", False)) if user is not None else False
    except Exception:
        return False


def _reset_session_for_identity_change() -> None:
    """Clear prefs/listings/chat when leaving an authenticated identity (e.g. sign-out)."""
    st.session_state["user_preferences"] = {k: "" for k in PREF_KEYS}
    st.session_state["display_list"] = []
    st.session_state["master_list"] = []
    st.session_state["search_master"] = []
    st.session_state["fetched_prefs"] = None
    st.session_state["display_source"] = None
    st.session_state["last_sort_by"] = None
    st.session_state["apply_warnings"] = []
    st.session_state["analyze_listing_id"] = None
    st.session_state["analyze_listing"] = None
    st.session_state["analysis_result"] = {}
    st.session_state["chat_summary"] = ""
    st.session_state["chat_summary_message_count"] = None
    st.session_state["anon_searches_used"] = 0
    st.session_state["_guest_prefs_hint_shown"] = False
    st.session_state["messages"] = [
        {"role": "system", "content": _build_system_content()},
    ]
    st.session_state["pending_ask"] = None
    st.session_state["pending_chat_prompt"] = None
    st.session_state["_pending_pref_search"] = None
    st.session_state["_pending_agent_step"] = False
    # A search still running belongs to whoever left.
    st.session_state["_running_search"] = None
    st.session_state["_pending_answer"] = None
    st.session_state["_prefs_in_form"] = None  # refill every box from the cleared preferences


def _handle_auth_transition(principal: Principal) -> None:
    """On login merge guest prefs; on leaving an authenticated user, clear session data."""
    prev = st.session_state.get("_auth_user_id")
    if principal.is_authenticated:
        if prev != principal.user_id:
            # Switching accounts: nothing of the previous user's may carry over.
            if prev and prev not in ("local", None) and prev != principal.user_id:
                _reset_session_for_identity_change()
                guest_prefs = {k: "" for k in PREF_KEYS}
            else:
                guest_prefs = dict(_ensure_prefs_dict())
            merged = merge_guest_prefs_on_login(principal, guest_prefs)
            st.session_state["user_preferences"] = dict(merged)
            st.session_state["_auth_user_id"] = principal.user_id
            if st.session_state.get("messages"):
                st.session_state["messages"][0] = {
                    "role": "system",
                    "content": _build_system_content(),
                }
    elif principal.is_dev:
        st.session_state["_auth_user_id"] = "local"
    else:
        # Guest (including after logout / allowlist deny). If we just left an
        # authenticated identity, wipe session so the next user cannot see it.
        if prev and prev not in ("local", None):
            _reset_session_for_identity_change()
        st.session_state["_auth_user_id"] = None


def _account_initials(principal: Principal) -> str:
    name = (principal.name or "").strip()
    if name:
        parts = [p for p in name.split() if p]
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return name[:2].upper()
    email = (principal.email or "").strip()
    if email:
        local = email.split("@", 1)[0]
        return (local[:2] or "?").upper()
    return "?"


def render_app_header(principal: Principal) -> None:
    """Full-width fixed app header: brand left, account controls far right."""
    import html as _html

    def _chip(label: str, initials: str, *, title: str | None = None) -> None:
        tip = _html.escape(title or label)
        st.markdown(
            f'<div class="rsa-account-chip" title="{tip}">'
            f'<span class="rsa-account-avatar">{_html.escape(initials)}</span>'
            f'<span class="rsa-account-name">{_html.escape(label)}</span></div>',
            unsafe_allow_html=True,
        )

    def _account_controls() -> None:
        if principal.is_dev:
            _chip("Local mode", "LOC")
            return
        if principal.is_authenticated:
            label = principal.name or principal.email or "Signed in"
            chip_col, btn_col = st.columns([1.55, 1.0], gap="small")
            with chip_col:
                _chip(label, _account_initials(principal))
            with btn_col:
                if st.button("Sign out", key="auth_sign_out", use_container_width=True):
                    st.logout()
            return
        if principal.allowlist_denied:
            denied_label = principal.name or principal.email or "Guest"
            if _oidc_logged_in():
                chip_col, btn_col = st.columns([1.7, 1.0], gap="small")
                with chip_col:
                    _chip(
                        f"{denied_label} · guest",
                        _account_initials(principal),
                        title="Not on beta allowlist",
                    )
                with btn_col:
                    if st.button(
                        "Sign out",
                        key="auth_sign_out_denied",
                        use_container_width=True,
                    ):
                        st.logout()
            else:
                _chip(
                    f"{denied_label} · guest",
                    _account_initials(principal),
                    title="Not on beta allowlist",
                )
            return
        if st.button("Sign in with Google", key="auth_sign_in"):
            st.login("google")

    with st.container(key="rsa_app_header"):
        brand_col, account_col = st.columns([3.2, 1.35], vertical_alignment="center")
        with brand_col:
            st.markdown(
                '<div class="rsa-header-brand">'
                '<span class="rsa-header-icon" aria-hidden="true">'
                '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">'
                '<path d="M12 3l9 8h-3v9h-5v-6H11v6H6v-9H3l9-8z"/></svg>'
                "</span>"
                '<span class="rsa-header-title">Property Search Assistant</span>'
                "</div>",
                unsafe_allow_html=True,
            )
        with account_col:
            _account_controls()


def _inject_sidebar_restore_control() -> None:
    """Ensure a visible control exists to reopen the left sidebar.

    Hiding Streamlit's Deploy/Stop chrome can also swallow the native expand
    control. Inject a parent-document button that clicks Streamlit's open
    control when present, otherwise clears the collapsed localStorage flag.
    """
    import streamlit.components.v1 as components

    # Keep the iframe out of both the main column and the preference form.
    with st.container(key="rsa_sidebar_restore"):
        components.html(
        """
<script>
(function () {
  const doc = window.parent.document;
  const win = window.parent;
  if (!doc || !doc.body) return;
  if (doc.getElementById("rsa-sidebar-restore")) return;

  const btn = doc.createElement("button");
  btn.id = "rsa-sidebar-restore";
  btn.type = "button";
  btn.title = "Show Search Preferences";
  btn.setAttribute("aria-label", "Show Search Preferences");
  btn.textContent = "☰";
  btn.style.cssText = [
    "position:fixed",
    "top:0.55rem",
    "left:0.55rem",
    "z-index:10080",
    "width:2.15rem",
    "height:2.15rem",
    "border-radius:8px",
    "border:1px solid rgba(128,128,128,0.45)",
    "background:rgba(20,24,28,0.96)",
    "color:#eee",
    "cursor:pointer",
    "font-size:1.05rem",
    "line-height:1",
    "display:none",
    "align-items:center",
    "justify-content:center",
    "padding:0",
    "box-shadow:0 4px 12px rgba(0,0,0,0.25)",
  ].join(";");

  function sidebarCollapsed() {
    const sb = doc.querySelector('section[data-testid="stSidebar"]');
    if (!sb) return true;
    if (sb.getAttribute("aria-expanded") === "false") return true;
    const style = win.getComputedStyle(sb);
    if (style.display === "none" || style.visibility === "hidden") return true;
    const rect = sb.getBoundingClientRect();
    return rect.width < 48 || rect.right < 24;
  }

  function clearCollapsedFlag() {
    try {
      Object.keys(win.localStorage)
        .filter((k) => k.indexOf("stSidebarCollapsed-") === 0)
        .forEach((k) => win.localStorage.removeItem(k));
    } catch (e) {}
    try {
      Object.keys(win.sessionStorage)
        .filter((k) => k.indexOf("stSidebarCollapsed-") === 0)
        .forEach((k) => win.sessionStorage.removeItem(k));
    } catch (e) {}
  }

  function openSidebar() {
    // Prefer Streamlit's dedicated open-sidebar control only — never click all
    // header buttons (that also opens the Main Menu: Rerun / Settings / …).
    const labeled = Array.from(
      doc.querySelectorAll(
        'header[data-testid="stHeader"] button, [data-testid="stSidebarCollapsedControl"] button'
      )
    );
    let clicked = false;
    for (const node of labeled) {
      const label = (
        (node.getAttribute("aria-label") || "") +
        " " +
        (node.getAttribute("title") || "") +
        " " +
        (node.textContent || "")
      ).toLowerCase();
      if (
        label.indexOf("menu") >= 0 ||
        label.indexOf("settings") >= 0 ||
        label.indexOf("deploy") >= 0
      ) {
        continue;
      }
      if (
        label.indexOf("sidebar") >= 0 ||
        label.indexOf("navigation") >= 0 ||
        label.indexOf("expand") >= 0 ||
        label.indexOf("keyboard_double_arrow") >= 0
      ) {
        try {
          node.click();
          clicked = true;
        } catch (e) {}
        break;
      }
    }
    const collapsedControl = doc.querySelector(
      '[data-testid="stSidebarCollapsedControl"] button'
    );
    if (!clicked && collapsedControl) {
      try {
        collapsedControl.click();
        clicked = true;
      } catch (e) {}
    }
    // Reliable fallback: clear Streamlit's collapsed flag and reload.
    if (!clicked) {
      clearCollapsedFlag();
      win.location.reload();
      return;
    }
    setTimeout(function () {
      if (!sidebarCollapsed()) return;
      clearCollapsedFlag();
      win.location.reload();
    }, 150);
  }

  btn.addEventListener("click", function (ev) {
    ev.preventDefault();
    ev.stopPropagation();
    openSidebar();
  });
  doc.body.appendChild(btn);

  function sync() {
    btn.style.display = sidebarCollapsed() ? "inline-flex" : "none";
  }
  sync();
  setInterval(sync, 700);
})();
</script>
        """,
        height=0,
        width=0,
    )


def _clear_analysis_selection(*, wipe_cache: bool = False) -> None:
    """Centralized Close analysis state cleanup (owned by streamlit_app)."""
    st.session_state["analyze_listing_id"] = None
    st.session_state["analyze_listing"] = None
    if wipe_cache:
        st.session_state["analysis_result"] = {}


def _inject_app_chrome_css() -> None:
    """Full-width fixed header + preference sidebar chips."""
    # Header sits under Streamlit's thin toolbar strip (~0) at the top of the app
    # canvas. Leave right padding so Deploy/menu remain clickable.
    with st.container(key="rsa_hidden_css_chrome"):
        st.markdown(
        """
        <style>
        /* Full-width app header spanning sidebar + main + chat. */
        [class*="st-key-rsa_app_header"] {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            right: 0 !important;
            width: 100vw !important;
            max-width: 100vw !important;
            height: 3.5rem !important;
            /* Below collapsed-sidebar control; above Streamlit shell after PE none. */
            z-index: 10065 !important;
            margin: 0 !important;
            padding: 0 1.1rem 0 2.85rem !important;
            border: none !important;
            border-bottom: 1px solid rgba(128, 128, 128, 0.28) !important;
            border-radius: 0 !important;
            background: rgba(14, 17, 22, 0.97) !important;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18) !important;
            backdrop-filter: blur(10px);
            overflow: hidden !important;
            pointer-events: auto !important;
        }
        /* Keep Streamlit header shell for the native open-sidebar control, but
           hide Deploy / Stop / ⋮. Pass clicks through the transparent shell so
           Sign out remains clickable; re-enable only the expand control. */
        header[data-testid="stHeader"] {
            display: block !important;
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            right: 0 !important;
            width: 100% !important;
            background: transparent !important;
            color: inherit !important;
            height: 3.5rem !important;
            z-index: 10060 !important;
            pointer-events: none !important;
        }
        header[data-testid="stHeader"] [data-testid="stToolbar"],
        header[data-testid="stHeader"] [data-testid="stDecoration"],
        header[data-testid="stHeader"] [data-testid="stStatusWidget"],
        header[data-testid="stHeader"] [data-testid="stToolbarActions"],
        header[data-testid="stHeader"] .stAppDeployButton,
        header[data-testid="stHeader"] .stDeployButton,
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        .stAppDeployButton,
        .stDeployButton,
        div[data-testid="stToolbarActions"] {
            display: none !important;
            visibility: hidden !important;
            pointer-events: none !important;
        }
        #MainMenu,
        #MainMenu > button,
        [data-testid="stMainMenu"] {
            display: none !important;
            visibility: hidden !important;
            pointer-events: none !important;
        }
        /* Native collapsed-sidebar open control only (not every header button). */
        [data-testid="stSidebarCollapsedControl"] {
            position: fixed !important;
            top: 0.55rem !important;
            left: 0.55rem !important;
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
            z-index: 10070 !important;
        }
        [data-testid="stSidebarCollapsedControl"] button {
            visibility: visible !important;
            pointer-events: auto !important;
        }
        [class*="st-key-rsa_app_header"] > div[data-testid="stVerticalBlock"],
        [class*="st-key-rsa_app_header"] [data-testid="stVerticalBlockBorderWrapper"]
            > div[data-testid="stVerticalBlock"] {
            height: 3.5rem !important;
            justify-content: center !important;
            gap: 0 !important;
        }
        [class*="st-key-rsa_app_header"] div[data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            justify-content: space-between !important;
            gap: 0.75rem !important;
            width: 100% !important;
            max-width: 100% !important;
            margin: 0 !important;
            min-height: 3.5rem !important;
        }
        [class*="st-key-rsa_app_header"] div[data-testid="stHorizontalBlock"]
            > div[data-testid="stColumn"]:first-child {
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }
        [class*="st-key-rsa_app_header"] div[data-testid="stHorizontalBlock"]
            > div[data-testid="stColumn"]:last-child {
            flex: 0 0 auto !important;
            width: auto !important;
            display: flex !important;
            justify-content: flex-end !important;
            align-items: center !important;
        }
        /* Nested account chip | button row */
        [class*="st-key-rsa_app_header"] div[data-testid="stHorizontalBlock"]
            div[data-testid="stHorizontalBlock"] {
            width: max-content !important;
            max-width: 100% !important;
            justify-content: flex-end !important;
            gap: 0.4rem !important;
            min-height: 0 !important;
        }
        [class*="st-key-rsa_app_header"] div[data-testid="stHorizontalBlock"]
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
            width: auto !important;
            flex: 0 0 auto !important;
            display: flex !important;
            align-items: center !important;
        }
        [class*="st-key-rsa_app_header"] [data-testid="element-container"],
        [class*="st-key-rsa_app_header"] [data-testid="stMarkdownContainer"],
        [class*="st-key-rsa_app_header"] .stMarkdown,
        [class*="st-key-rsa_app_header"] .stButton {
            margin: 0 !important;
            padding: 0 !important;
            width: auto !important;
        }
        [class*="st-key-rsa_app_header"] [data-testid="stMarkdownContainer"] p {
            margin: 0 !important;
            padding: 0 !important;
            line-height: 1 !important;
        }
        [class*="st-key-rsa_app_header"] .stButton > button {
            white-space: nowrap;
            height: 1.85rem !important;
            min-height: 1.85rem !important;
            max-height: 1.85rem !important;
            padding: 0 0.7rem !important;
            margin: 0 !important;
            line-height: 1 !important;
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
        }
        .rsa-header-brand {
            display: inline-flex;
            align-items: center;
            gap: 0.55rem;
            height: 3.5rem;
            white-space: nowrap;
        }
        .rsa-header-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            color: #5b9fd4;
            flex-shrink: 0;
        }
        .rsa-header-title {
            font-size: 1.05rem;
            font-weight: 650;
            letter-spacing: 0.01em;
            line-height: 1;
        }
        .rsa-account-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            height: 1.85rem;
            font-size: 0.88rem;
            opacity: 0.95;
            white-space: nowrap;
            padding: 0 0.1rem;
            line-height: 1;
            box-sizing: border-box;
        }
        .rsa-account-avatar {
            width: 1.45rem; height: 1.45rem; border-radius: 50%;
            display: inline-flex; align-items: center; justify-content: center;
            font-size: 0.62rem; font-weight: 700;
            border: 1px solid rgba(128,128,128,0.45);
            background: rgba(91, 159, 212, 0.28);
            color: #dcecff;
            flex-shrink: 0;
            line-height: 1;
        }
        .rsa-account-name {
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
            max-width: 9rem;
            line-height: 1;
            display: inline-flex;
            align-items: center;
        }
        /* Push sidebar flush under the fixed header (no gap between panels). */
        section[data-testid="stSidebar"] {
            top: 3.5rem !important;
            height: calc(100vh - 3.5rem) !important;
        }
        section[data-testid="stSidebar"] > div:first-child {
            height: 100% !important;
            padding-top: 0 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 0 !important;
        }
        /* Collapse-arrow + title on one line, with internal top padding so
           the text is not flush against the app header. */
        [data-testid="stSidebarHeader"] {
            height: 3.05rem !important;
            min-height: 3.05rem !important;
            margin-bottom: 0 !important;
            padding: 0.7rem 0 0 0 !important;
            box-sizing: border-box !important;
            justify-content: flex-start !important;
            align-items: center !important;
        }
        [data-testid="stSidebarCollapseButton"] {
            margin-left: 0 !important;
            z-index: 3 !important;
        }
        [data-testid="stSidebarUserContent"] {
            padding-top: 0 !important;
        }
        [class*="st-key-rsa_sidebar_title_row"] {
            margin-top: -1.8rem !important;
            margin-bottom: 0 !important;
            padding-left: 2.15rem !important;
            height: 2.35rem !important;
            min-height: 2.35rem !important;
            display: flex !important;
            align-items: center !important;
        }
        [class*="st-key-rsa_sidebar_title_row"] [data-testid="stMarkdownContainer"],
        [class*="st-key-rsa_sidebar_title_row"] [data-testid="stMarkdownContainer"] p,
        [class*="st-key-rsa_sidebar_title_row"] .stMarkdown {
            margin: 0 !important;
            padding: 0 !important;
            line-height: 1 !important;
        }
        .rsa-sidebar-title {
            font-size: 1.15rem;
            font-weight: 650;
            line-height: 1;
            letter-spacing: 0.01em;
        }
        /* Streamlit 1.54 uses .stMain / stMainBlockContainer (not .main).
           Default padding-top is 6rem, which opens a blank strip under the
           3.5rem fixed header. Override every current container class. */
        [data-testid="stMainBlockContainer"],
        .stMainBlockContainer,
        .block-container {
            padding-top: 3.85rem !important;
            position: relative !important;
        }
        [data-testid="stMain"],
        .stAppViewContainer .stMain,
        .stAppViewContainer .main {
            padding-top: 0 !important;
        }
        /* Fixed header leaves an empty in-flow box in the main column. Collapse
           wrappers 1-3 levels out — not the whole main vertical block. */
        [data-testid="stVerticalBlockBorderWrapper"]:has(> [class*="st-key-rsa_app_header"]),
        [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [class*="st-key-rsa_app_header"]),
        [data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [class*="st-key-rsa_app_header"]),
        [data-testid="stElementContainer"]:has(> [class*="st-key-rsa_app_header"]),
        [data-testid="stElementContainer"]:has(> div > [class*="st-key-rsa_app_header"]),
        [data-testid="element-container"]:has(> [class*="st-key-rsa_app_header"]),
        [data-testid="element-container"]:has(> div > [class*="st-key-rsa_app_header"]) {
            height: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            border: none !important;
            overflow: visible !important;
        }
        /* Style-only markdown and the sidebar-restore iframe must not reserve
           a main-column strip. */
        [class*="st-key-rsa_hidden_"] {
            position: absolute !important;
            display: none !important;
            width: 0 !important;
            height: 0 !important;
            overflow: hidden !important;
            border: none !important;
        }
        [class*="st-key-rsa_sidebar_restore"],
        [class*="st-key-rsa_sidebar_restore"] iframe,
        [class*="st-key-rsa_sidebar_restore"] [data-testid="stIFrame"] {
            position: absolute !important;
            display: none !important;
            width: 0 !important;
            height: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: hidden !important;
            border: none !important;
            pointer-events: none !important;
        }
        /* Do not use descendant :has(style) on stElementContainer — that also
           matches chat_blob / chat messages and stacks bubbles on top of each other. */
        .rsa-pref-help { font-size: 0.85rem; opacity: 0.82; margin-bottom: 0.35rem; }
        .rsa-chip-row {
            display: flex; flex-wrap: wrap; gap: 0.3rem; margin: 0.25rem 0 0.15rem;
        }
        .rsa-chip {
            display: inline-flex; align-items: center;
            font-size: 0.75rem; font-weight: 550;
            border: 1px solid rgba(128,128,128,0.35); border-radius: 999px;
            padding: 0.12rem 0.55rem; opacity: 0.9; max-width: 100%;
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .rsa-chip-label {
            font-size: 0.72rem; font-weight: 650; letter-spacing: 0.03em;
            text-transform: uppercase; opacity: 0.65; margin-top: 0.2rem;
        }
        .rsa-guest-hint {
            font-size: 0.8rem; opacity: 0.85; margin: 0.15rem 0 0.45rem;
            line-height: 1.35;
        }
        @media (max-width: 900px) {
            .rsa-account-name { max-width: 5rem; }
            .rsa-header-title { font-size: 0.95rem; }
            [class*="st-key-rsa_app_header"] {
                padding: 0 0.75rem 0 2.6rem !important;
            }
        }
        [data-theme="light"] [class*="st-key-rsa_app_header"],
        .stApp[data-theme="light"] [class*="st-key-rsa_app_header"] {
            background: rgba(250, 250, 250, 0.97) !important;
        }
        /* Immediate element wrappers of keyed style injects only — never a
           VerticalBlockBorderWrapper, which can be the whole sidebar or main column. */
        [data-testid="stElementContainer"]:has(> [class*="st-key-rsa_hidden_"]),
        [data-testid="stElementContainer"]:has(> div > [class*="st-key-rsa_hidden_"]) {
            display: none !important;
            height: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: hidden !important;
            border: none !important;
        }
        /* Slot takes no layout space. Visual overlay is .rsa-progress-overlay. */
        [data-testid="stElementContainer"]:has(> [class*="st-key-rsa_search_progress_slot"]),
        [data-testid="stElementContainer"]:has(> div > [class*="st-key-rsa_search_progress_slot"]) {
            height: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: visible !important;
            border: none !important;
        }
        [class*="st-key-rsa_search_progress_slot"]:not(:has(.rsa-progress-overlay)) {
            display: none !important;
        }
        [class*="st-key-rsa_search_progress_slot"],
        [class*="st-key-rsa_search_progress_slot"] [data-testid="stMarkdownContainer"],
        [class*="st-key-rsa_search_progress_slot"] [data-testid="stVerticalBlock"],
        [class*="st-key-rsa_search_progress_slot"] .stMarkdown {
            overflow: visible !important;
            transform: none !important;
            filter: none !important;
        }
        """
        + PROGRESS_CSS
        + """
        .rsa-progress-overlay {
            position: fixed !important;
            top: 3.5rem !important;
            bottom: 0 !important;
            left: min(21rem, 28vw) !important;
            right: min(calc(0.75rem + 420px), 32vw) !important;
            z-index: 9990 !important;
            display: flex !important;
            justify-content: center !important;
            align-items: flex-start !important;
            padding: 3.25rem 1.5rem 2rem !important;
            background: #0e1116 !important;
            opacity: 1 !important;
            overflow: auto !important;
        }
        .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"])
            .rsa-progress-overlay {
            left: 0 !important;
        }
        .stApp:not(:has([class*="st-key-chat_blob"])) .rsa-progress-overlay {
            right: 0 !important;
        }
        .rsa-progress-panel {
            background: #151c28 !important;
            opacity: 1 !important;
            width: min(52rem, 100%) !important;
            max-width: 100% !important;
            margin: 0 auto !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )



def _render_pref_chips(labels: list[str], *, section: str) -> None:
    if not labels:
        return
    import html as _html

    chips = "".join(
        f'<span class="rsa-chip">{_html.escape(label)}</span>' for label in labels
    )
    st.markdown(
        f'<div class="rsa-chip-label">{_html.escape(section)}</div>'
        f'<div class="rsa-chip-row">{chips}</div>',
        unsafe_allow_html=True,
    )


def _proximity_display_chips(proximity_text: str) -> list[str]:
    """Display-only proximity chips: prefer cached parsed rules, else local heuristic."""
    text = (proximity_text or "").strip()
    if not text:
        return []
    cache = st.session_state.get("proximity_parsed_rules")
    try:
        if cache is not None and cache[0] == text and cache[1]:
            chips = proximity_chips_from_rules(cache[1])
            if chips:
                return chips
    except Exception:
        pass
    try:
        return proximity_chips_from_text(text)
    except Exception:
        return []


def _build_system_content() -> str:
    """System message content: current date + flow instructions + current preferences block."""
    return build_system_content(st.session_state.get("user_preferences") or {})


def _sync_preferences_from_file() -> dict:
    """Reload durable/session prefs into session so chat fill-in is visible to UI/Analyze."""
    _bind_runtime()
    loaded = load_active_preferences()
    st.session_state["user_preferences"] = dict(loaded)
    if st.session_state.get("messages"):
        st.session_state["messages"][0] = {"role": "system", "content": _build_system_content()}
    return loaded


def _escape_markdown_plain(text: str) -> str:
    """Escape markdown metacharacters in scraped/LLM text rendered via st.markdown."""
    out = str(text)
    for ch in ("\\", "`", "*", "_", "{", "}", "[", "]", "(", ")", "#", "+", "-", ".", "!", "|"):
        out = out.replace(ch, "\\" + ch)
    return out


def _ensure_env_loaded() -> None:
    """Load .env and configure package logging (idempotent)."""
    project_root = Path(__file__).resolve().parent.parent.parent
    _load_env_file(project_root / ".env")


def _get_client_and_model():
    """Return (client, model), cached in session state. Ensures env is loaded first."""
    if "llm_client" in st.session_state and "llm_model" in st.session_state:
        return st.session_state["llm_client"], st.session_state["llm_model"]
    _ensure_env_loaded()
    if not has_api_credentials():
        return None, None
    client, model = _make_llm_client()
    st.session_state["llm_client"] = client
    st.session_state["llm_model"] = model
    return client, model


def _init_session_state() -> None:
    _ensure_env_loaded()
    if "anon_searches_used" not in st.session_state:
        st.session_state["anon_searches_used"] = 0
    if "_auth_user_id" not in st.session_state:
        st.session_state["_auth_user_id"] = None
    if "user_preferences" not in st.session_state:
        # Placeholder until principal is bound; filled in run_ui after auth transition.
        st.session_state["user_preferences"] = {k: "" for k in PREF_KEYS}
    if "messages" not in st.session_state:
        st.session_state["messages"] = [
            {"role": "system", "content": _build_system_content()},
        ]
    else:
        # Keep system message in sync with current preferences
        st.session_state["messages"][0] = {"role": "system", "content": _build_system_content()}
    if "pending_ask" not in st.session_state:
        st.session_state["pending_ask"] = None
    if "analyze_listing_id" not in st.session_state:
        st.session_state["analyze_listing_id"] = None
    if "analyze_listing" not in st.session_state:
        st.session_state["analyze_listing"] = None
    if "analysis_result" not in st.session_state:
        st.session_state["analysis_result"] = {}
    if "chat_summary" not in st.session_state:
        st.session_state["chat_summary"] = ""
    if "chat_summary_message_count" not in st.session_state:
        st.session_state["chat_summary_message_count"] = None
    if "display_list" not in st.session_state:
        st.session_state["display_list"] = []
    if "master_list" not in st.session_state:
        st.session_state["master_list"] = []
    if "search_master" not in st.session_state:
        st.session_state["search_master"] = []
    if "apply_warnings" not in st.session_state:
        st.session_state["apply_warnings"] = []
    if "display_source" not in st.session_state:
        st.session_state["display_source"] = None
    if "last_sort_by" not in st.session_state:
        st.session_state["last_sort_by"] = None
    if "chat_open" not in st.session_state:
        st.session_state["chat_open"] = True
    if "results_view" not in st.session_state:
        st.session_state["results_view"] = "grid"
    else:
        st.session_state["results_view"] = normalize_results_view(
            st.session_state.get("results_view")
        )
    if "map_label_mode" not in st.session_state:
        st.session_state["map_label_mode"] = "price"
    else:
        st.session_state["map_label_mode"] = normalize_map_label_mode(
            st.session_state.get("map_label_mode")
        )
    if "_pending_pref_search" not in st.session_state:
        st.session_state["_pending_pref_search"] = None
    if "_pending_agent_step" not in st.session_state:
        st.session_state["_pending_agent_step"] = False


def _inject_chat_blob_css() -> None:
    """Dock the chat launcher/panel to the viewport.

    Use attribute selectors — Streamlit's st-key-* class may sit on a wrapper.
    Do not paint an opaque fill: results already reserve space, so the panel
    should inherit the app theme background (light and dark).
    When the panel is open, reserve right padding so results are not covered.
    """
    chat_open = st.session_state.get("chat_open", True)
    # Keep results clear of the fixed ~420px panel while chat is open.
    pad_right = "min(440px, calc(100vw - 1.5rem))" if chat_open else "1rem"
    with st.container(key="rsa_hidden_css_chat"):
        st.markdown(
        f"""
        <style>
        /* Chat is viewport-fixed. Collapse its in-flow box so progress/results
           cannot reflow the panel and stack message bubbles. */
        [data-testid="stMain"] [data-testid="stElementContainer"]:has(
            > [class*="st-key-chat_blob"]
        ),
        [data-testid="stMain"] [data-testid="stElementContainer"]:has(
            > div > [class*="st-key-chat_blob"]
        ) {{
            height: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: visible !important;
            border: none !important;
        }}
        [class*="st-key-chat_blob"] {{
            position: fixed !important;
            /* Sit under the full-width app header (3.5rem). */
            top: 3.85rem !important;
            right: 0.75rem !important;
            bottom: 0.75rem !important;
            left: auto !important;
            height: auto !important;
            max-height: none !important;
            width: min(420px, calc(100vw - 1.5rem)) !important;
            z-index: 10000 !important;
            isolation: isolate !important;
            background: #0e1117 !important;
            opacity: 1 !important;
            border: 1px solid rgba(128, 128, 128, 0.28) !important;
            border-radius: 12px !important;
            box-shadow: 0 8px 28px rgba(0, 0, 0, 0.12) !important;
            padding: 0.6rem 0.75rem 0.75rem !important;
            overflow: hidden !important;
            display: flex !important;
            flex-direction: column !important;
        }}
        .stApp[data-theme="light"] [class*="st-key-chat_blob"] {{
            background: #ffffff !important;
        }}
        [class*="st-key-chat_blob"] > div[data-testid="stVerticalBlock"],
        [class*="st-key-chat_blob"] [data-testid="stVerticalBlockBorderWrapper"]
            > div[data-testid="stVerticalBlock"] {{
            display: flex !important;
            flex-direction: column !important;
            height: 100% !important;
            min-height: 0 !important;
            gap: 0.35rem !important;
        }}
        /* The history takes whatever height the panel has left after the footer
           (chat input / ask_user form), so a tall footer is never pushed out of
           the overflow-hidden panel. Streamlit wraps the history in a
           stLayoutWrapper, which must be the flex item (not the history). */
        [data-testid="stLayoutWrapper"]:has(> [class*="st-key-chat_history"]) {{
            flex: 1 1 0 !important;
            min-height: 0 !important;
            height: auto !important;
        }}
        [class*="st-key-chat_history"] {{
            flex: 1 1 auto !important;
            height: 100% !important;
            max-height: 100% !important;
            min-height: 0 !important;
            overflow: auto !important;
        }}
        /* The ask_user question text is a direct child of the panel (above the
           answer form). Let it shrink and scroll on short windows instead of
           pushing the form out of the overflow-hidden panel. */
        [class*="st-key-chat_blob"] > [data-testid="stElementContainer"] {{
            min-height: 0 !important;
            overflow-y: auto !important;
        }}
        [class*="st-key-chat_history"] [data-testid="stVerticalBlock"] {{
            height: auto !important;
            min-height: min-content !important;
            justify-content: flex-start !important;
        }}
        [class*="st-key-chat_history"] [data-testid="stElementContainer"],
        [class*="st-key-chat_history"] [data-testid="stChatMessage"] {{
            position: relative !important;
            top: auto !important;
            left: auto !important;
            inset: auto !important;
            height: auto !important;
            min-height: 0 !important;
            flex: 0 0 auto !important;
            overflow: visible !important;
        }}
        [data-baseweb="popover"],
        [data-baseweb="menu"],
        [data-testid="stSelectboxVirtualDropdown"],
        [data-testid="stMultiSelect"] [data-baseweb="popover"] {{
            z-index: 2147483647 !important;
        }}
        /* Exact launcher container only — do not match chat_open_btn / chat_close_btn. */
        [class*="st-key-chat_launcher"] {{
            position: fixed !important;
            bottom: 1.25rem !important;
            right: 1.25rem !important;
            z-index: 10000 !important;
            width: auto !important;
            border: 1px solid rgba(128, 128, 128, 0.28) !important;
            border-radius: 24px !important;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12) !important;
            padding: 0.35rem 0.5rem !important;
        }}
        .block-container {{
            padding-bottom: 6rem;
            padding-right: {pad_right} !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _inject_offscreen_chrome() -> None:
    """Park style tags and the restore iframe in the sidebar.

    They must not occupy the main column (blank band under the header) or the
    header row itself (that pushes the title and Sign out down).
    """
    with st.sidebar:
        _inject_app_chrome_css()
        _inject_chat_blob_css()
        inject_landing_css()
        _inject_sidebar_restore_control()


def _finish_agent_step(
    running: RunningSearch, payload: dict | None, listing_state: dict | None
) -> None:
    """Store a finished assistant turn: new results, and any question it asked."""
    _store_finished(
        running,
        apply_agent_result(
            _read_search_state(),
            messages=st.session_state["messages"],
            listing_state=listing_state,
            ask_user_payload=payload,
            saved_prefs=load_active_preferences(),
        ),
    )
    if listing_state is not None:
        # Chat fill-in writes preferences.json; keep session + system prompt in sync.
        _sync_preferences_from_file()


def _run_user_prompt(client, model, prompt: str) -> None:
    """Append a user message, run one agent step, and rerun."""
    _bind_runtime()
    _write_search_state(append_user_message(_read_search_state(), prompt))
    _run_assistant_turn(client, model)


def _run_assistant_turn(client, model) -> None:
    """Let the assistant respond to the conversation as it stands, store the result, and rerun."""
    try:
        with _running_search() as running:
            payload, listing_state = _run_agent_step_with_ui(client, model, running)
            _sync_searches_from_runtime()
            _finish_agent_step(running, payload, listing_state)
    finally:
        panel = get_bound_search_progress_panel()
        if panel is not None:
            panel.finish()
        bind_search_progress_panel(None)
    st.rerun()


def _render_chat_history() -> None:
    """Render user and assistant messages (skip system and tool)."""
    for msg in st.session_state["messages"]:
        role = msg.get("role")
        if role == "system" or role == "tool":
            continue
        if role == "user":
            with st.chat_message("user"):
                st.markdown(msg.get("content", ""))
        elif role == "assistant":
            content = msg.get("content", "")
            if content:
                with st.chat_message("assistant"):
                    st.markdown(content)


def _run_agent_step_with_ui(
    client, model, running: RunningSearch
) -> tuple[dict | None, dict | None]:
    """Run one agent step against st.session_state['messages'] with live UI feedback: an
    expandable checklist of tool calls as they run (e.g. "Searching for listings...") and the
    assistant's final text streamed in as it arrives. Updates st.session_state['messages'] in
    place. Returns (ask_user_payload, listing_state) — same info run_agent_step returns besides
    messages, which is already applied to session state. Whatever the step has found so far is
    kept in ``running``, in case a click stops this script."""
    _bind_runtime()
    before = _read_search_state()

    def _keep(messages: list[dict], listing_state: dict | None) -> None:
        state = apply_agent_result(
            running.state or before,  # build on what earlier searches in this turn found
            messages=messages,
            listing_state=listing_state,
            ask_user_payload=None,
            saved_prefs=load_active_preferences(),
        )
        running.save(replace(state, searches_used=get_searches_used()))
        running.end_fetch()

    step_placeholders: dict[int, "st.delta_generator.DeltaGenerator"] = {}
    final_event: dict | None = None
    with st.chat_message("assistant"):
        status_box = st.status("Working...", expanded=True)
        text_placeholder = st.empty()
        acc_text = ""
        try:
            for event in run_agent_step_events(
                client,
                model,
                st.session_state["messages"],
                stream=True,
                progress=bound_progress_callback(),
                checkpoint=_keep,
            ):
                etype = event["type"]
                if etype in ("round_start", "text_reset"):
                    # round_start: a new LLM round is starting; any text streamed so far belongs to
                    # a distinct, separately-persisted assistant message (e.g. rare preamble
                    # alongside a tool call).
                    # text_reset: a malformed streamed tool call triggered a non-streaming fallback
                    # retry within the *same* round; the fallback's text_delta is the full,
                    # authoritative reply and must replace (not append to) the partial text already
                    # streamed from the failed attempt.
                    # Either way, reset so stale/partial text isn't concatenated with what follows.
                    acc_text = ""
                    text_placeholder.empty()
                elif etype == "tool_start":
                    ph = status_box.empty()
                    ph.markdown(f"- \u23f3 {event['label']}")
                    step_placeholders[event["seq"]] = ph
                    status_box.update(label=event["label"])
                    # The search starts as soon as this loop asks for the next event, and
                    # ends with a call to _keep.
                    if event["name"] == "rental_search" and not running.begin_fetch():
                        st.stop()
                elif etype == "tool_end":
                    ph = step_placeholders.get(event["seq"])
                    if ph is not None:
                        icon = "\u2705" if event["ok"] else "\u26a0\ufe0f"
                        ph.markdown(f"- {icon} {event['label']}")
                    # Keep guest search counter in sync after rental_search.
                    _sync_searches_from_runtime()
                    _bind_runtime()
                elif etype == "text_delta":
                    acc_text += event["delta"]
                    text_placeholder.markdown(acc_text)
                elif etype == "done":
                    final_event = event
        except Exception:
            logger.exception("Agent step failed")
            status_box.update(label="Error", state="error", expanded=True)
            raise
        status_box.update(label="Done", state="complete", expanded=False)
        if not acc_text:
            # No streamed text (e.g. the turn ended on ask_user) — nothing more to show here.
            text_placeholder.empty()
    assert final_event is not None  # run_agent_step_events always ends with a "done" event
    st.session_state["messages"] = final_event["messages"]
    return final_event.get("ask_user_payload"), final_event.get("listing_state")


def _commit_preferences(new_prefs: dict) -> None:
    """Persist sidebar prefs (durable for auth/dev; session-only for guests) and refresh system prompt."""
    principal = _bind_runtime()
    normalized = normalize_preferences(new_prefs)
    st.session_state["user_preferences"] = normalized
    # Point this run at the new preferences first. Saving changes the ones it points at, and a
    # chat search that is still fetching reads the old ones to record what it fetched with.
    _bind_runtime()
    save_active_preferences(normalized)
    if principal.is_guest:
        st.session_state.setdefault("apply_warnings", [])
        # Soft hint once per save — keep short.
        hint = "Guest mode: preferences are saved for this browser session only. Sign in to keep them."
        if hint not in (st.session_state.get("apply_warnings") or []):
            # Don't spam warnings list on every save; use a session flag.
            if not st.session_state.get("_guest_prefs_hint_shown"):
                st.session_state["_guest_prefs_hint_shown"] = True
                st.session_state["apply_warnings"] = list(
                    st.session_state.get("apply_warnings") or []
                ) + [hint]
    messages = st.session_state.get("messages") or []
    if messages:
        messages[0] = {"role": "system", "content": _build_system_content()}
        st.session_state["messages"] = messages


def _execute_preference_search(new_prefs: dict, previous_prefs: dict) -> None:
    """Shared Search entry for the sidebar button and the landing hero action.

    Queues work so the main-column progress panel exists before the pipeline runs.
    """
    request = plan_preference_search(_read_search_state(), new_prefs, previous_prefs)
    if request.kind == "error":
        st.session_state["apply_warnings"] = request.warnings
        return
    st.session_state["_pending_pref_search"] = {
        "new_prefs": dict(new_prefs),
        "previous_prefs": dict(previous_prefs),
        "spinner": request.spinner,
    }


def _queue_chat_prompt(prompt: str) -> None:
    """Open Chat and run prompt through the existing pending_chat_prompt path."""
    st.session_state["chat_open"] = True
    st.session_state["pending_chat_prompt"] = prompt
    st.rerun()


def _open_chat_panel() -> None:
    st.session_state["chat_open"] = True
    st.rerun()


def _landing_search_from_saved_prefs() -> None:
    """Landing 'Search with preferences' — same pipeline as sidebar Search."""
    prefs = dict(st.session_state.get("user_preferences") or {})
    _execute_preference_search(prefs, prefs)
    st.rerun()


def _run_sidebar_search(
    new_prefs: dict, previous_prefs: dict, *, progress=None
) -> None:
    """Save already done. Scrape when needed, otherwise re-rank the current master list."""
    principal = _bind_runtime()
    state = _read_search_state()
    policy = CapabilityPolicy(
        principal=principal,
        searches_used=state.searches_used,
        has_results=state.has_results(),
    )
    with _running_search() as running:
        outcome = run_preference_search(
            state,
            new_prefs,
            previous_prefs,
            policy=policy,
            progress=progress,
            checkpoint=running.save,
            fetching=lambda: _fetching(running),
        )
        _store_finished(running, outcome.state)


# Each form box: its preference, and how the saved text is shown in it.
_FORM_BOXES: dict[str, tuple[str, Callable[[str], Any]]] = {
    "pref_location": ("location", str),
    "pref_listing_mode": ("listing_type", lambda v: "Buy" if v == "for_sale" else "Rent"),
    "pref_budget_max": ("budget_max", format_budget_input),
    "pref_min_bedrooms": ("min_bedrooms", str),
    "pref_max_bedrooms": ("max_bedrooms", str),
    "pref_min_bathrooms": ("min_bathrooms", str),
    "pref_require_den": ("require_den", lambda v: v.lower() in ("1", "true", "yes", "y", "on")),
    "pref_min_sqft": ("min_sqft", str),
    "pref_proximity": ("proximity_preferences", str),
    "pref_preferred_directions": ("preferred_directions", parse_preferred_directions),
    "pref_qualitative": ("qualitative_preferences", str),
}


_CHOICE_BOXES = ("pref_listing_mode", "pref_require_den", "pref_preferred_directions")


def _saved_text(prefs: dict, key: str) -> str:
    return str(prefs.get(key) or "").strip()


def _box_is_behind(box: str, prefs: dict) -> bool:
    """True if the box's preference was saved outside the form, for example by the assistant,
    and the user has not edited the box since it was last filled."""
    last_saved, last_value = st.session_state["_prefs_in_form"][box]
    return (
        _saved_text(prefs, _FORM_BOXES[box][0]) != last_saved
        and st.session_state[box] == last_value
    )


def _sync_preferences_form(prefs: dict) -> None:
    """Fill the boxes from the saved preferences. Must run before they are drawn.

    A text box may hold typing that the browser only sends when the form is submitted, and
    filling the box would silently replace it. So a text box that is behind is filled only
    right after a submit. Until then the saved value is its hint, and a submit uses it.
    """
    submitted = st.session_state.pop("_form_submitted", False)
    in_form = st.session_state["_prefs_in_form"] = dict(st.session_state.get("_prefs_in_form") or {})
    for box, (key, to_box) in _FORM_BOXES.items():
        if (
            box not in st.session_state
            or box not in in_form
            or (_box_is_behind(box, prefs) and (submitted or box in _CHOICE_BOXES))
        ):
            st.session_state[box] = to_box(_saved_text(prefs, key))
            in_form[box] = (_saved_text(prefs, key), st.session_state[box])


def _mark_form_submitted(prefs: dict) -> None:
    """Remember what each box showed for the preferences just saved from the form."""
    for box, (key, _) in _FORM_BOXES.items():
        if not _box_is_behind(box, prefs):  # those are filled on the next run
            st.session_state["_prefs_in_form"][box] = (_saved_text(prefs, key), st.session_state[box])
    st.session_state["_form_submitted"] = True


def _box_hint(box: str, prefs: dict, example: str) -> str:
    if not _box_is_behind(box, prefs):
        return example
    key, to_box = _FORM_BOXES[box]
    return f"{to_box(_saved_text(prefs, key))} (from chat)"


def _render_preferences_sidebar() -> None:
    """Sidebar Search Preferences form. Contact/viewing fields stay persisted but hidden."""
    prefs = st.session_state.get("user_preferences") or {k: "" for k in PREF_KEYS}
    principal = current_principal()
    _sync_preferences_form(prefs)
    pref_help = (
        "Preferences are defaults for search, filtering, and match scoring. "
        "Criteria stated in chat override these for the current search. "
        "Empty fields may be filled from chat when you search. "
        "Search scrapes again when location, buy/rent, or structural fields change, "
        "or when there are no results yet; otherwise the existing result corpus may be re-ranked."
    )
    with st.sidebar:
        with st.container(key="rsa_sidebar_title_row"):
            st.markdown(
                '<div class="rsa-sidebar-title">Search Preferences</div>',
                unsafe_allow_html=True,
            )
        st.caption(
            "Saved as defaults. Chat criteria override these for the current search.",
            help=pref_help,
        )
        if principal.is_guest:
            rem = CapabilityPolicy(
                principal=principal,
                searches_used=int(st.session_state.get("anon_searches_used") or 0),
            ).remaining_searches()
            guest_bits = [
                "Guest preferences are session-only.",
                "Sign in to save preferences and unlock multi-city search.",
            ]
            if rem is not None:
                guest_bits.append(f"Free searches remaining: {rem}.")
            st.markdown(
                f'<div class="rsa-guest-hint">{" ".join(guest_bits)}</div>',
                unsafe_allow_html=True,
            )
            if principal.allowlist_denied:
                st.caption("Your Google account is not on the beta allowlist.")
        for warning in st.session_state.get("apply_warnings") or []:
            st.warning(warning)
        pending_pref = st.session_state.get("_pending_pref_search")
        if isinstance(pending_pref, dict) and pending_pref.get("spinner"):
            st.caption(pending_pref["spinner"])
        elif st.session_state.get("pending_chat_prompt") or st.session_state.get(
            "_pending_agent_step"
        ):
            st.caption("Working...")
        with st.form("preferences_form"):
            with st.container(border=True):
                st.markdown("**Location & Type**")
                location = st.text_input(
                    "Location",
                    placeholder=_box_hint(
                        "pref_location",
                        prefs,
                        "e.g. Vancouver, BC" + ("" if principal.is_guest else " or Metro Vancouver"),
                    ),
                    key="pref_location",
                )
                if principal.is_guest:
                    st.caption("Tip: use a single city. Metro multi-city search unlocks after sign-in.")
                listing_choice = st.segmented_control(
                    "Buy / Rent",
                    options=["Rent", "Buy"],
                    key="pref_listing_mode",
                    label_visibility="collapsed",
                    width="stretch",
                )

            with st.container(border=True):
                st.markdown("**Property**")
                budget = st.text_input(
                    "Budget max (CAD)",
                    placeholder=_box_hint("pref_budget_max", prefs, "e.g. $1,000,000"),
                    key="pref_budget_max",
                )
                col_beds = st.columns(2)
                with col_beds[0]:
                    min_beds = st.text_input(
                        "Beds min",
                        placeholder=_box_hint("pref_min_bedrooms", prefs, "e.g. 2"),
                        key="pref_min_bedrooms",
                    )
                with col_beds[1]:
                    max_beds = st.text_input(
                        "Beds max",
                        placeholder=_box_hint("pref_max_bedrooms", prefs, "optional"),
                        key="pref_max_bedrooms",
                    )
                min_baths = st.text_input(
                    "Baths min",
                    placeholder=_box_hint("pref_min_bathrooms", prefs, "e.g. 1.5"),
                    key="pref_min_bathrooms",
                )
                require_den = st.checkbox(
                    "Require den",
                    key="pref_require_den",
                )
                min_sqft = st.text_input(
                    "Size min (sq ft)",
                    placeholder=_box_hint("pref_min_sqft", prefs, "e.g. 700"),
                    key="pref_min_sqft",
                )

            with st.container(border=True):
                st.markdown("**Proximity**")
                proximity = st.text_area(
                    "Proximity preferences",
                    placeholder=_box_hint("pref_proximity", prefs, "e.g. 5 min to transit station\n30 min drive to 800 Burrard St"),
                    key="pref_proximity",
                    label_visibility="collapsed",
                )
                _render_pref_chips(
                    _proximity_display_chips(proximity or prefs.get("proximity_preferences", "")),
                    section="Parsed criteria",
                )

            with st.container(border=True):
                st.markdown("**Preferred direction(s)**")
                preferred_dirs = st.multiselect(
                    "Preferred direction(s)",
                    options=list(CANONICAL_DIRECTIONS),
                    format_func=lambda code: DIRECTION_LABELS.get(code, code),
                    key="pref_preferred_directions",
                    label_visibility="collapsed",
                    help="Rank listings whose remarks mention facing or exposure. Not a hard filter; listings that do not mention facing are left unpenalized.",
                )
                _render_pref_chips(
                    [DIRECTION_LABELS.get(c, c) for c in preferred_dirs],
                    section="Facing",
                )

            with st.container(border=True):
                st.markdown("**Amenities**")
                qualitative = st.text_area(
                    "Amenities",
                    placeholder=_box_hint("pref_qualitative", prefs, "e.g. balcony, storage, parking, gym, pet-friendly"),
                    key="pref_qualitative",
                    label_visibility="collapsed",
                )
                _render_pref_chips(
                    listing_preference_chips(qualitative or prefs.get("qualitative_preferences", "")),
                    section="Preferences",
                )

            searched = st.form_submit_button(
                "Search", type="primary", use_container_width=True
            )
            saved = st.form_submit_button("Save preferences", use_container_width=True)
            if saved or searched:
                parsed_budget = parse_budget_input(budget)
                if (budget or "").strip() and parsed_budget is None:
                    st.session_state["apply_warnings"] = [
                        "Budget max could not be parsed. Use a number like 1000000 or $1,000,000."
                    ]
                    st.rerun()
                new_prefs = {k: str(prefs.get(k, "") or "") for k in PREF_KEYS}
                new_prefs.update(
                    {
                        "location": (location or "").strip(),
                        "listing_type": (
                            "for_sale" if listing_choice == "Buy" else "for_rent"
                        ),
                        "budget_max": parsed_budget or "",
                        "min_bedrooms": (min_beds or "").strip(),
                        "max_bedrooms": (max_beds or "").strip(),
                        "min_bathrooms": (min_baths or "").strip(),
                        "require_den": "true" if require_den else "",
                        "min_sqft": (min_sqft or "").strip(),
                        "proximity_preferences": (proximity or "").strip(),
                        "preferred_directions": serialize_preferred_directions(preferred_dirs),
                        "qualitative_preferences": (qualitative or "").strip(),
                    }
                )
                new_prefs.update(
                    {
                        key: _saved_text(prefs, key)
                        for box, (key, _) in _FORM_BOXES.items()
                        if _box_is_behind(box, prefs)
                    }
                )
                previous = dict(prefs)
                _commit_preferences(new_prefs)
                _mark_form_submitted(st.session_state["user_preferences"])
                if searched:
                    _execute_preference_search(new_prefs, previous)
                else:
                    # Keep guest hint if present; clear other scrape warnings.
                    if not principal.is_guest:
                        st.session_state["apply_warnings"] = []
                st.rerun()
        if not st.session_state.get("chat_open", True):
            if st.button("Open chat", key="sidebar_chat_open"):
                st.session_state["chat_open"] = True
                st.rerun()


def _render_ask_form(pending: dict) -> None:
    """Show form for ask_user: prompt + input/selectbox/multiselect. On submit, append tool result and run step."""
    st.markdown(f"**{pending['prompt']}**")
    choices = pending.get("choices") or []
    allow_multiple = pending.get("allow_multiple", False)
    # Include tool_call_id so widget state does not leak across different ask_user prompts.
    ask_key = pending.get("tool_call_id") or "ask"

    with st.form("ask_user_form", clear_on_submit=True):
        if choices:
            if allow_multiple:
                selected = st.multiselect(
                    "Select one or more", choices, key=f"ask_multiselect_{ask_key}"
                )
                submit_val = selected
            else:
                selected = st.selectbox(
                    "Choose one", [""] + choices, key=f"ask_selectbox_{ask_key}"
                )
                submit_val = selected if selected else None
        else:
            submit_val = st.text_input("Your answer", key=f"ask_text_{ask_key}")

        submitted = st.form_submit_button("Submit")
        if submitted:
            st.session_state["_pending_answer"] = {
                "tool_call_id": pending.get("tool_call_id"),
                "answer": submit_val,
            }
            st.rerun()


def _render_chat_panel(client, model, *, busy: bool) -> None:
    """Collapsed FAB or open bottom-right chat panel (history + ask_user + send form).

    While ``busy``, what the user sends is kept for a later run.
    """
    if not st.session_state.get("chat_open", True):
        with st.container(key="chat_launcher"):
            label = "Chat •" if st.session_state.get("pending_ask") else "Open chat"
            if st.button(label, key="chat_open_btn", type="primary"):
                st.session_state["chat_open"] = True
                st.rerun()
        # A message sent just before collapsing the chat still gets its reply.
        _run_pending_chat_work(client, model, st.empty(), busy=busy)
        return

    pending_prompt = st.session_state.get("pending_chat_prompt")
    pending = st.session_state.get("pending_ask")
    live_slot = None
    with st.container(key="chat_blob"):
        head_col, collapse_col = st.columns([4, 1])
        with head_col:
            st.markdown("**Chat**")
        with collapse_col:
            if st.button("–", key="chat_close_btn", help="Collapse chat"):
                st.session_state["chat_open"] = False
                st.rerun()
        # Height is driven by CSS on st-key-chat_history so short viewports do not fight
        # a fixed 720px Python height against the full-height dock.
        with st.container(key="chat_history"):
            if should_render_chat_empty_state(
                st.session_state.get("messages"),
                pending_ask=pending,
                pending_chat_prompt=pending_prompt,
            ):
                render_chat_empty_state(on_prompt=_queue_chat_prompt)
            else:
                _render_chat_history()
            # Reserve the in-flight assistant slot so the send form is still
            # declared before a long search blocks this run.
            live_slot = st.empty()
        if busy and (pending_prompt or st.session_state.get("_pending_answer")):
            st.caption("This will be sent when the search finishes.")
        elif pending is not None:
            _render_ask_form(pending)
        else:
            with st.form("chat_send_form", clear_on_submit=True):
                prompt = st.text_input(
                    "Message",
                    label_visibility="collapsed",
                    placeholder="e.g. 2 bed condo in Vancouver under 3000",
                )
                submitted = st.form_submit_button("Send")
                if submitted and (prompt or "").strip():
                    st.session_state["pending_chat_prompt"] = prompt.strip()
                    st.rerun()

    _run_pending_chat_work(client, model, live_slot, busy=busy)


def _run_pending_chat_work(client, model, slot, *, busy: bool) -> None:
    """Run the assistant on a new message or answer, showing its progress in ``slot``."""
    if busy:
        return
    # A message cannot be added while a question waits, so it stays until that is answered.
    if st.session_state.get("pending_chat_prompt") and not st.session_state.get("pending_ask"):
        prompt = st.session_state.pop("pending_chat_prompt")
        st.session_state["_pending_agent_step"] = False  # this turn covers an answer too
        with slot.container():
            _run_user_prompt(client, model, prompt)
    elif st.session_state.pop("_pending_agent_step", None):
        with slot.container():
            _run_assistant_turn(client, model)


def main() -> None:
    from rental_search_agent.logging_config import configure_logging

    configure_logging()
    st.set_page_config(
        page_title="Property Search Assistant",
        page_icon="🏠",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _ensure_env_loaded()
    _init_session_state()
    try:
        _main_body()
    finally:
        clear_runtime()


def _main_body() -> None:
    principal = _bind_runtime()
    _handle_auth_transition(principal)
    busy = not _recover_interrupted_search()
    if not busy:
        _take_pending_answer()
    principal = _bind_runtime()
    if principal.is_dev and not st.session_state.get("_dev_prefs_loaded"):
        st.session_state["user_preferences"] = _load_preferences_from_file()
        st.session_state["_dev_prefs_loaded"] = True
        st.session_state["messages"][0] = {"role": "system", "content": _build_system_content()}
        principal = _bind_runtime()
    _inject_offscreen_chrome()
    render_app_header(principal)
    _render_preferences_sidebar()

    client, model = _get_client_and_model()
    if client is None or model is None:
        st.error("Set API_PROVIDER (openrouter or openai) and the corresponding API key (OPENROUTER_API_KEY or OPENAI_API_KEY) in .env to run the assistant.")
        st.stop()

    prefs = st.session_state.get("user_preferences") or {}
    proximity_text = (prefs.get("proximity_preferences") or "").strip()
    shown = listings_for_display(
        _read_search_state(),
        proximity_text,
        parsed_rules=st.session_state.get("proximity_parsed_rules"),
    )
    st.session_state["proximity_parsed_rules"] = shown.parsed_rules
    if shown.warning:
        st.warning(shown.warning)
    listings = shown.listings

    consume_analyze_query_param(
        listings,
        fallback_listings=st.session_state.get("search_master") or [],
    )

    # Analysis card at top: when the user opened Analyze, run analysis and show result
    # before the search results so the detail view is immediately visible.
    analyze_listing_id = st.session_state.get("analyze_listing_id")
    analyze_listing = st.session_state.get("analyze_listing")
    analysis_result = st.session_state.get("analysis_result", {})
    if (
        analyze_listing_id
        and analyze_listing
        and not search_workflow_pending(st.session_state)
    ):
        from rental_search_agent.session_runtime import get_capability_policy as _gcp

        def _close_analysis() -> None:
            _clear_analysis_selection(wipe_cache=False)

        if not _gcp().can_analyze():
            with st.expander("Analysis result", expanded=True):
                st.warning("Run a search first (or sign in) to analyze listings.")
                if st.button("Close analysis", key="close_analysis_cap"):
                    _clear_analysis_selection()
                    st.rerun()
        else:
            prefs = _sync_preferences_from_file()
            inputs = prepare_analysis(prefs, st.session_state.get("messages") or [])
            if inputs is None:
                with st.expander("Analysis result", expanded=True):
                    st.warning("Set Search Preferences in the sidebar first, then click Analyze again.")
                    if st.button("Close analysis", key="close_analysis_prefs"):
                        _clear_analysis_selection()
                        st.rerun()
            else:
                messages = st.session_state["messages"]
                current_count = len(messages)
                if st.session_state.get("chat_summary_message_count") != current_count:
                    with st.spinner("Summarizing conversation..."):
                        summary = summarize_conversation_for_preferences(messages)
                        st.session_state["chat_summary"] = summary or ""
                        st.session_state["chat_summary_message_count"] = current_count
                        st.session_state["analysis_result"] = {}
                    st.rerun()
                conversation_context = st.session_state.get("chat_summary") or ""
                if analyze_listing_id not in analysis_result:
                    with st.spinner("Analyzing listing..."):
                        st.session_state.setdefault("analysis_result", {})[
                            analyze_listing_id
                        ] = run_analysis(
                            analyze_listing, inputs, conversation_context=conversation_context
                        )
                    st.rerun()
                result = st.session_state["analysis_result"].get(analyze_listing_id)
                if result and isinstance(result, dict):
                    if "error" in result:
                        with st.expander("Analysis result", expanded=True):
                            st.error(result["error"])
                            if st.button("Close analysis", key="close_analysis_err"):
                                _clear_analysis_selection(wipe_cache=True)
                                st.rerun()
                    else:
                        addr = analyze_listing.get("address") or analyze_listing.get("id") or "Listing"
                        with st.expander(f"Analysis: {addr}", expanded=True):
                            render_listing_analysis(
                                analyze_listing,
                                result,
                                on_close=_close_analysis,
                                preferred_directions=inputs.effective_prefs.preferred_directions,
                            )

    pending_pref = st.session_state.get("_pending_pref_search")
    chat_work_pending = bool(
        st.session_state.get("pending_chat_prompt")
        or st.session_state.get("_pending_agent_step")
    )
    # Always mount the keyed slot so the main-column widget tree stays stable
    # when a chat-triggered search starts. CSS keeps the empty slot out of flow.
    with st.container(key="rsa_search_progress_slot"):
        progress_slot = st.empty()
    panel = None
    if not busy and (pending_pref or chat_work_pending):
        panel = SearchProgressPanel(progress_slot)
        bind_search_progress_panel(panel)
    else:
        bind_search_progress_panel(None)

    if isinstance(pending_pref, dict) and not busy:
        st.session_state["_pending_pref_search"] = None
        spinner = pending_pref.get("spinner") or "Searching..."
        try:
            with st.spinner(spinner):
                _run_sidebar_search(
                    pending_pref["new_prefs"],
                    pending_pref["previous_prefs"],
                    progress=panel.handle if panel is not None else None,
                )
        finally:
            if panel is not None:
                panel.finish()
            bind_search_progress_panel(None)
        st.rerun()

    # Keep the center column mounted during search. Unmounting it changes the
    # widget path to the fixed chat panel, and Streamlit leaves the previous
    # (transparent) copy on screen so old and new messages overlap.
    panel_kind = center_panel_kind(
        listings=listings,
        display_source=st.session_state.get("display_source"),
        search_master=st.session_state.get("search_master"),
        last_filters=get_last_rental_search_filters(
            st.session_state.get("messages") or []
        ),
    )
    if panel_kind == "results":
        render_search_results(listings)
    elif panel_kind == "zero_results":
        render_zero_results()
    else:
        render_landing_page(
            prefs,
            on_search=_landing_search_from_saved_prefs,
            on_ask_in_chat=_open_chat_panel,
        )

    _render_chat_panel(client, model, busy=busy)
    _sync_searches_from_runtime()
    if busy:
        waiting = SearchProgressPanel(progress_slot)
        waiting.handle(STAGE_PREPARE, PHASE_END)
        waiting.handle(STAGE_SEARCH, PHASE_START)
        _wait_for_running_fetch()


def run_ui() -> None:
    """Entry point for rental-search-ui script: start Streamlit server."""
    import sys
    import streamlit.web.cli as st_cli
    app_path = Path(__file__).resolve()
    sys.argv = ["streamlit", "run", str(app_path), "--server.headless", "true"]
    st_cli.main()


if __name__ == "__main__":
    main()
