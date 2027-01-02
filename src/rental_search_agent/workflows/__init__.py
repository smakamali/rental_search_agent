"""Search, chat and analysis orchestration shared by every UI.

Each workflow takes its inputs explicitly and returns a new value. Nothing here may
import a UI library. Guest limits still come from ``session_runtime``'s context
variables, so the caller binds them and keeps one run on one thread.
"""
