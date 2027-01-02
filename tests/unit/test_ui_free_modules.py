"""Modules shared with the web app must load without any Streamlit UI library."""

import pkgutil
import subprocess
import sys

import rental_search_agent


SHARED = tuple(f"rental_search_agent.{name}" for name in ("workflows", "db", "api.", "worker"))


def _shared_modules():
    names = ["rental_search_agent.listing_display"]
    for m in pkgutil.walk_packages(rental_search_agent.__path__, "rental_search_agent."):
        if m.name.startswith(SHARED) and ".migrations" not in m.name:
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
