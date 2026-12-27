"""Agent control flow with a scripted model: no network needed."""
import json

import pytest

from app import llm
from app.guardrails import is_explicit_yes, stated_allergens, stated_budget, stated_diet


def script(monkeypatch, *turns):
    queue = list(turns)

    async def fake(system, contents, tools):
        assert "place_order" not in [t["name"] for t in tools]
        yield "done", (queue.pop(0), {}, "fake")

    monkeypatch.setattr(llm, "stream", fake)


def call(name, **args):
    return [{"functionCall": {"name": name, "args": args}}]


def say(client, auth, message):
    body = client.post("/api/chat", json={"message": message}, headers=auth).text
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


def test_order_only_after_explicit_yes(client, login, monkeypatch):
    auth = login()
    script(monkeypatch, call("add_to_cart", dish_id="D0001"), call("preview_order"), [{"text": "Say yes?"}],
           [{"text": "Changed nothing."}])
    events = say(client, auth, "one dosa")
    assert [e for e in events if e["type"] == "preview"]
    assert not [e for e in say(client, auth, "yes but make it two") if e["type"] == "order"]

    script(monkeypatch, call("preview_order"), [{"text": "Say yes?"}])
    say(client, auth, "show me again")
    assert [e for e in say(client, auth, "yes") if e["type"] == "order"]


def test_model_cannot_place_order(client, login, monkeypatch):
    auth = login()
    script(monkeypatch, call("place_order", confirmation_id="x"), [{"text": "ok"}])
    result = next(e for e in say(client, auth, "order now") if e["type"] == "tool_result")
    assert not result["ok"]


def test_budget_stated_in_chat_is_enforced(client, login, monkeypatch):
    auth = login()
    script(monkeypatch, call("add_to_cart", dish_id="D0001"), [{"text": "too pricey"}])
    result = next(e for e in say(client, auth, "a dosa under ₹100") if e["type"] == "tool_result")
    assert not result["ok"] and "above" in result["data"]["error"]


@pytest.mark.parametrize("text,expected", [
    ("no peanuts please", ["peanut"]), ("I am allergic to soy and eggs", ["egg", "soy"]),
    ("gluten-free jain food", ["gluten"]), ("egg fried rice please", []),
])
def test_stated_allergens(text, expected):
    assert stated_allergens(text) == expected


def test_parsers():
    assert stated_budget("spicy under ₹300 in under 30 minutes") == 300
    assert stated_budget("arrives in under 30 min") is None
    assert is_explicit_yes("Yes, please!") and not is_explicit_yes("yes but make it two")


def test_model_outage_is_reported_clearly(client, login, monkeypatch):
    async def down(*_):
        raise llm.LLMError("The language model is unavailable.")
        yield

    monkeypatch.setattr(llm, "stream", down)
    events = say(client, login(), "a dosa")
    assert events == [{"type": "error", "text": "The language model is unavailable."}]


def test_diet_said_in_chat_is_enforced(client, login, monkeypatch):
    auth = login("nonveg")
    script(monkeypatch, call("add_to_cart", dish_id="D0002"), [{"text": "no"}])
    result = next(e for e in say(client, auth, "I'm vegetarian") if e["type"] == "tool_result")
    assert not result["ok"] and "veg diet" in result["data"]["error"]


def test_restriction_said_after_adding_blocks_preview(client, login, monkeypatch):
    auth = login("nonveg")
    script(monkeypatch, call("add_to_cart", dish_id="D0002"), [{"text": "added"}],
           call("preview_order"), [{"text": "cannot"}])
    say(client, auth, "a chettinad chicken")
    events = say(client, auth, "actually I am vegetarian")
    assert not [e for e in events if e["type"] == "preview"]


def test_over_budget_needs_two_yeses(client, login, monkeypatch):
    auth = login(budget=100)
    script(monkeypatch, call("add_to_cart", dish_id="D0001"), call("preview_order"), [{"text": "yes?"}])
    say(client, auth, "one dosa")
    assert not [e for e in say(client, auth, "yes") if e["type"] == "order"]
    assert [e for e in say(client, auth, "yes") if e["type"] == "order"]


@pytest.mark.parametrize("text,expected", [
    ("a veg dish for my friend", None), ("I am not vegetarian", None), ("non-veg please", None),
    ("I am vegetarian. Something for my friend too", "veg"), ("jain lunch", "jain")])
def test_stated_diet(text, expected):
    assert stated_diet(text) == expected


def test_code_previews_when_the_model_forgets(client, login, monkeypatch):
    auth = login(budget=900)
    script(monkeypatch, call("add_to_cart", dish_id="D0001"), [{"text": "Say yes?"}])
    events = say(client, auth, "one dosa")
    assert [e for e in events if e["type"] == "preview"]
    assert [e for e in say(client, auth, "yes") if e["type"] == "order"]
