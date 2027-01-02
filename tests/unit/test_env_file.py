"""Reading .env."""

import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest

from rental_search_agent.client import _load_env_file
from rental_search_agent.service_settings import ServiceSettings, StartupError


def _load(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text)
    with patch.dict(os.environ, clear=True), patch("rental_search_agent.logging_config.configure_logging"):
        _load_env_file(path)
        return dict(os.environ)


def test_a_comment_after_a_value_is_not_part_of_it(tmp_path):
    loaded = _load(tmp_path, "A=local  # hosted is safer\nB=  # fill this in\nC=a#b\nD=#fff\nE=x=y\n# F=1\n")
    assert loaded == {"A": "local", "B": "", "C": "a#b", "D": "#fff", "E": "x=y"}


def test_the_example_uncommented_as_it_is_asks_for_a_secret(tmp_path):
    example = Path(__file__).resolve().parents[2] / ".env.example"
    lines = re.sub(r"^# (?=[A-Z_]+=)", "", example.read_text(encoding="utf-8"), flags=re.MULTILINE)
    loaded = _load(tmp_path, lines)
    assert (loaded["APP_ENV"], loaded["DATABASE_URL"].rpartition("/")[2]) == ("local", "homes")
    with pytest.raises(StartupError, match="SESSION_SECRET is not set"):
        ServiceSettings.from_env(loaded)
