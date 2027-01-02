"""A made-up assistant for the sample service. It follows a few kinds of request, and says it is a sample."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Iterator

import httpx
import openai

from tests.fixtures.scripted_model import Round, ScriptedModel, call

KNOWS = 'Try "up to $2,500", "show only apartments", "compare the best three" or "help me choose a city".'
SUMMARY = {
    "ai_listing_summary": "A sample summary. The real one is written by a model that has read the listing.",
    "key_matches": ["Enough bedrooms"],
    "key_gaps": ["The listing does not mention pets"],
}


class SampleAssistant(ScriptedModel):
    """Writes at ``pace`` seconds for every few letters, so that there is something to watch and to stop."""

    def __init__(self, pace: float = 0) -> None:
        super().__init__(answer=answer)
        self.pace = pace

    def _stream(self, text: str, calls: list) -> Iterator[Any]:
        for part in super()._stream(text, calls):
            time.sleep(self.pace)
            yield part


def answer(sent: dict) -> Round:
    messages = sent["messages"]
    if "key_matches" in messages[0]["content"]:
        return json.dumps(SUMMARY)
    last = messages[-1]
    if last["role"] == "tool":
        return _after(json.loads(last["content"]), messages)
    return _to(str(last["content"]), messages)


def _to(words: str, messages: list[dict]) -> Round:
    low = words.lower()
    cities = re.findall(r"vancouver|burnaby", low)
    amount = re.search(r"\$\s?([\d,]+)", words)
    price = {"price_max": int(amount[1].replace(",", ""))} if amount else {}
    if "down" in low:
        return openai.APIConnectionError(request=httpx.Request("POST", "https://sample.invalid"))
    if "help" in low:
        return [call("ask_user", prompt="Where would you like to live?", choices=["Vancouver", "Burnaby"], allow_multiple=True)]
    if cities:
        return _search(cities, **price, listing_type="for_sale" if "buy" in low else "for_rent")
    if price:
        return [call("filter_listings", **price)]
    if kind := re.search(r"apartment|house", low):
        return [call("filter_listings", house_categories=[kind[0].title()])]
    if "compare" in low:
        best = _homes(messages)[:3]
        return "\n".join(f"{i}. **{h['address'].split(',')[0]}**: ${h['price']:,.0f}" for i, h in enumerate(best, 1)) or "There are no homes yet."
    if "story" in low:
        return "This is a long sample answer. " * 40
    return f"This is a sample assistant, so it only knows a few things. {KNOWS}"


def _search(cities: list[str], **filters: Any) -> Round:
    location = "; ".join(f"{city.title()}, BC" for city in dict.fromkeys(cities))
    return [call("rental_search", filters={"min_bedrooms": 2, "location": location, **filters})]


def _after(result: dict, messages: list[dict]) -> Round:
    if result.get("selected"):
        return _search([city.lower() for city in result["selected"]])
    if "listings" not in result:
        return f"That did not work. {result.get('error') or result.get('message') or ''}".strip()
    homes = result["listings"]
    best = f" Number 1 is at {homes[0]['address'].split(',')[0]}." if homes else ""
    return f"**{len(homes)} homes** fit.{best} This is a sample assistant."


def _homes(messages: list[dict]) -> list[dict]:
    """The homes of the latest tool that gave any."""
    for message in reversed(messages):
        if message["role"] == "tool" and (homes := json.loads(message["content"]).get("listings")):
            return homes
    return []


def route(lat: float, lon: float, place: str, mode: str) -> dict[str, Any]:
    leg = {"line": None, "from_stop": None, "to_stop": None, "path": []}
    if mode != "transit":
        return {"minutes": 12, "parts": [{**leg, "mode": mode, "minutes": 12}]}
    ride = {"mode": "transit", "minutes": 14, "line": "Expo Line", "from_stop": "Commercial", "to_stop": "Waterfront", "path": []}
    walks = [{**leg, "mode": "walk", "minutes": minutes} for minutes in (5, 3)]
    return {"minutes": 22, "parts": [walks[0], ride, walks[1]]}
