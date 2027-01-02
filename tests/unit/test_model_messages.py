"""What the model is sent of a conversation."""

import copy
import json

from rental_search_agent.worker.model_messages import for_model
from tests.fixtures.scripted_model import call
from tests.fixtures.service_data import TRIP_KEY, ranked_homes, ranking_messages, raw_homes, search_messages

ASK = {"role": "user", "content": "Which is best?"}


def _conversation(n, words=3000):
    raw = [{**home, "description": "A bright home. " * (words // 15)} for home in raw_homes(n)]
    return [{"role": "system", "content": "Rules"}, *search_messages(raw), *ranking_messages(ranked_homes(raw)), ASK]


def _lists(messages):
    found = [json.loads(m["content"]).get("listings") for m in messages if m["role"] == "tool"]
    return [homes for homes in found if homes is not None]


def test_a_hundred_homes_fit_in_the_default_model():
    messages = _conversation(100)
    before = copy.deepcopy(messages)
    sent = for_model(messages)
    assert sum(len(json.dumps(m)) for m in sent) < 200_000  # some 50,000 tokens of its 128,000
    assert messages == before  # what is stored stays whole


def test_only_the_newest_homes_are_sent_with_what_a_person_would_ask_about():
    (homes,) = _lists(for_model(_conversation(2)))
    assert [home["rank"] for home in homes] == [1, 2]
    home = homes[0]
    assert {"id", "address", "price", "bedrooms", "match_score", "description"} <= home.keys()
    assert home["proximity"][TRIP_KEY]["duration_min"] == 23
    assert not {"agent_name", "agent_phone", "score_breakdown"} & home.keys() and None not in home.values()


def test_few_homes_keep_their_whole_description():
    messages = _conversation(2)
    (homes,) = _lists(for_model(messages))
    assert homes[0]["description"] == json.loads(messages[2]["content"])["listings"][0]["description"]


def test_every_call_keeps_its_answer_and_homes_the_model_repeated_go():
    name, arguments = call("score_listings_by_preferences", listings=raw_homes(2), preferences_text="balcony")
    asked = {"id": "call-1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    answer = {"role": "tool", "tool_call_id": "call-1", "content": json.dumps({"listings": raw_homes(2)})}
    sent = for_model([*_conversation(2), {"role": "assistant", "content": "", "tool_calls": [asked]}, answer])
    calls = [c for m in sent for c in m.get("tool_calls") or []]
    assert [c["id"] for c in calls] == [m["tool_call_id"] for m in sent if m["role"] == "tool"]
    assert json.loads(calls[-1]["function"]["arguments"]) == {"preferences_text": "balcony"}
    assert len(_lists(sent)) == 1
