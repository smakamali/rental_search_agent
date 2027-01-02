"""Everything sent to or from the browser."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Problem(BaseModel):
    """The body of every answer that is not a success. The screens turn ``code`` into words."""

    code: str
    run_id: str | None = None
    scope: Literal["user", "app"] | None = None
    needed: int | None = None
    left: int | None = None


class Health(BaseModel):
    dev_sign_in: bool


class AccessAnswer(BaseModel):
    access: Literal["invited", "requested", "none", "revoked"]


class Me(AccessAnswer):
    email: str
    name: str
    picture_url: str


class DevSignIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
