"""Write the description of the service that the web app's types are generated from.

Run from the repository root: python scripts/export_openapi.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rental_search_agent.api.app import create_app  # noqa: E402
from rental_search_agent.service_settings import ServiceSettings  # noqa: E402

OUT = ROOT / "web" / "openapi.json"


def build() -> str:
    # Nothing connects: describing the service needs no database.
    settings = ServiceSettings.from_env(
        {
            "APP_ENV": "local",
            "DATABASE_URL": "postgresql+psycopg://localhost/none",
            "PUBLIC_ORIGIN": "http://localhost:3100",
            "SESSION_SECRET": "not-a-secret-" * 3,
            "DEV_SIGN_IN": "true",
        }
    )
    return json.dumps(create_app(settings).openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8", newline="\n")
