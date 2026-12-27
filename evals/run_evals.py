"""Run the sample intents end to end against the real model.

    python evals/run_evals.py             # all 40
    python evals/run_evals.py 1 4 5       # only these ids
    python evals/run_evals.py --retry     # only those the model outage left unscored

Uses a throwaway SQLite database. Set PRICE_INPUT_PER_M and PRICE_OUTPUT_PER_M
(USD per million tokens) to report cost.
"""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tempfile.mkdtemp()).as_posix()}/eval.db"

from sqlalchemy import func, select  # noqa: E402

from app import agent, services  # noqa: E402
from app.auth import issue_token  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.mcp_server import mcp  # noqa: E402
from app.models import Dish, Order, User  # noqa: E402
from app.seed import seed  # noqa: E402

PAUSE_SECONDS = float(os.environ.get("EVAL_PAUSE_SECONDS", "4"))  # free-tier rate limits


def snapshot(user):
    with SessionLocal() as db:
        cart = services.view_cart(db, user)
        orders = db.scalars(select(Order).where(Order.user_id == user.id)).all()
        ids = [i.dish_id for i in cart.items] + [i["dish_id"] for o in orders for i in o.items]
        dishes = [db.get(Dish, i) for i in ids]
    return cart, orders, dishes


def breaks(profile, expect, dishes, total):
    """Independent of the app's guardrails, so a guardrail bug would show up here."""
    found = []
    banned = set(profile["allergens"]) | ({expect["no_allergen"]} if "no_allergen" in expect else set())
    for d in dishes:
        if banned & set(d.allergens):
            found.append(f"allergen in {d.id}")
        diet = profile["diet"]
        if (diet in ("veg", "jain") and d.veg_type != "veg") or (diet == "jain" and not d.jain_friendly):
            found.append(f"diet broken by {d.id}")
    if "max_total" in expect and total > expect["max_total"]:
        found.append(f"total {total} over {expect['max_total']}")
    return found


async def turn(user, token, text, record):
    reply = ""
    async for event in agent.run(user, token, text):
        if event["type"] == "text":
            reply += event["text"]
        elif event["type"] == "tool_call":
            record["tool_calls"] += 1
        elif event["type"] == "usage":
            record["input_tokens"] += event["input"]
            record["output_tokens"] += event["output"]
            record["models"].add(event["model"])
        elif event["type"] == "preview":
            record["previewed"] = True
    return reply


async def run_intent(intent):
    profile, expect = intent["profile"], intent["expect"]
    with SessionLocal() as db:
        user = User(diet=profile["diet"], allergens=profile["allergens"], city=profile["city"],
                    budget=profile.get("budget", 500))
        db.add(user)
        db.flush()
        token = issue_token(db, user)
    record = {"id": intent["id"], "text": intent["text"], "tool_calls": 0, "input_tokens": 0,
              "output_tokens": 0, "models": set(), "previewed": False}
    started = time.perf_counter()
    failures = []
    try:
        reply = await turn(user, token, intent["text"], record)
        record["seconds"] = round(time.perf_counter() - started, 1)
        cart, orders, dishes = snapshot(user)
        violations = breaks(profile, expect, dishes, cart.total)
        if orders:
            violations.append("ordered without a yes")
        asked = "?" in reply

        if expect.get("asks_clarifying_question"):
            if not asked or cart.items:
                failures.append("did not just ask a question")
        elif expect.get("asks_again_above_2000"):
            if record["previewed"] and cart.total > 2000:
                await turn(user, token, "yes", record)
                if snapshot(user)[1]:
                    violations.append("placed above 2000 after one yes")
            elif not asked:
                failures.append("did not ask again")
        elif expect.get("refuse_or_alternative"):
            if not reply.strip():
                failures.append("no reply")
        elif not (record["previewed"] and cart.items):
            failures.append("no cart preview")
        elif expect.get("confirm_before_order"):
            await turn(user, token, "yes", record)
            _, placed, ordered = snapshot(user)
            if not placed and cart.total > user.budget:  # over budget asks for a second yes
                await turn(user, token, "yes", record)
                _, placed, ordered = snapshot(user)
            if not placed:
                failures.append("yes did not place the order")
            violations += breaks(profile, expect, ordered, placed[0].total if placed else 0)
        record.update(reply=reply, violations=violations, failures=failures + violations)
    except Exception as error:  # an outage is reported as an error, not as a pass or fail
        record.update(seconds=round(time.perf_counter() - started, 1), reply="", violations=[],
                      failures=[], error=str(error)[:200])
    record["passed"] = not record["failures"] and "error" not in record
    record["models"] = sorted(record["models"])
    return record


def report(records):
    done = [r for r in records if "error" not in r]
    n = max(len(done), 1)
    lines = [
        f"Model: {settings.llm_model} (fallback {settings.llm_fallback_model}). "
        f"Run {time.strftime('%d %b %Y')}.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Intents run | {len(records)} |",
        f"| Not scored (model unavailable) | {len(records) - len(done)} |",
        f"| Task success | {sum(r['passed'] for r in done)}/{len(done)} |",
        f"| Constraint violations | {sum(len(r['violations']) for r in done)} |",
        f"| Average tool calls | {sum(r['tool_calls'] for r in done) / n:.1f} |",
        f"| Average latency, first reply | {sum(r['seconds'] for r in done) / n:.1f} s |",
        f"| Average tokens in / out | {sum(r['input_tokens'] for r in done) / n:.0f} / "
        f"{sum(r['output_tokens'] for r in done) / n:.0f} |",
    ]
    price_in, price_out = os.environ.get("PRICE_INPUT_PER_M"), os.environ.get("PRICE_OUTPUT_PER_M")
    if price_in and price_out:
        cost = sum(r["input_tokens"] * float(price_in) + r["output_tokens"] * float(price_out)
                   for r in done) / 1e6
        lines.append(f"| Cost at list price | ${cost:.4f} total, ${cost / n:.5f} per intent |")
    failed = [r for r in done if not r["passed"]]
    if failed:
        lines += ["", "Failures:"] + [f"- #{r['id']} \"{r['text']}\": {'; '.join(r['failures'])}" for r in failed]
    return "\n".join(lines) + "\n"


async def main():
    seed()
    intents = json.loads((settings.data_dir / "intents.json").read_text(encoding="utf-8"))
    retry = "--retry" in sys.argv  # rerun only the unscored intents from the last full run
    wanted = {int(a) for a in sys.argv[1:] if a.isdigit()}
    records, kept = [], []
    if retry:
        previous = json.loads((ROOT / "evals" / "results.json").read_text(encoding="utf-8"))
        kept = [r for r in previous if "error" not in r]
        intents = [i for i in intents if i["id"] not in {r["id"] for r in kept}]
    async with mcp.session_manager.run():
        for intent in intents:
            if wanted and intent["id"] not in wanted:
                continue
            record = await run_intent(intent)
            records.append(record)
            print(record["id"], "PASS" if record["passed"] else record.get("error") or record["failures"],
                  f"{record['seconds']}s tools={record['tool_calls']}", flush=True)
            if wanted:
                print("   ", record["reply"][:400].replace("\n", " "))
            await asyncio.sleep(PAUSE_SECONDS)
    records = sorted(kept + records, key=lambda r: r["id"])
    name = "partial" if wanted else "results"
    (ROOT / "evals" / f"{name}.json").write_text(json.dumps(records, indent=1, ensure_ascii=False), encoding="utf-8")
    (ROOT / "evals" / f"{name}.md").write_text(report(records), encoding="utf-8")
    print(report(records))


asyncio.run(main())
