"""ai_helper.py — connects the SwiftStop app to AI workflows.

Two workflows, two ways to reach each one:

  workflow   what it is                                         Dify app key variable
  --------   ------------------------------------------------   ---------------------
  copilot    teacher's Care & Send Copilot (dify/parcel.yml)    DIFY_PARCEL_KEY
  planner    my own Shift Planner (dify/swiftstop-shift-   DIFY_PLANNER_KEY
             planner.yml) — reads the LIVE station snapshot

  provider   how it is reached
  --------   -----------------------------------------------------------------------
  dify       POST {DIFY_API_BASE}/chat-messages with the published app's key
  deepseek   POST {DEEPSEEK_BASE_URL}/chat/completions; the same prompts are built here,
             and for the planner the same planner_core.main() the Dify code node runs

Keys come from environment variables, a local .env file, or are pasted on the AI Copilot page
(kept only in the browser session). They are never written to disk by this module.
Every call returns (ok, answer_or_error_message, conversation_id) and never raises.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

import planner_core

DEFAULT_DIFY_BASE = "https://api.dify.ai/v1"
DEFAULT_DEEPSEEK_BASE = "https://api.deepseek.com"
DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"
TIMEOUT = 60

COPILOT_PROMPT = (
    "You are the SwiftStop Parcel Care & Send Copilot for a student-built campus parcel station.\n"
    "You help with emotional pickup messages, same-city express versus standard courier choices, campus "
    "locker drop-off, holiday gift bundles, and calm customer-care replies.\n"
    "Use a warm, respectful tone with no guilt or pressure. Offer 2-3 concrete options and a short draft "
    "the student can copy.\n"
    "Never invent parcel codes, addresses, prices, delivery times, or availability; state which values must "
    "be checked in the station system. Do not ask for full phone numbers, addresses, or other personal data."
)

PLANNER_PROMPT = (
    "You are the SwiftStop Shift Planner for a campus parcel station.\n"
    "A data-structure engine has already planned this shift from the station's snapshot.\n"
    "Engine summary: {summary}\n\nEngine plan:\n{plan}\n\n"
    "Write a short shift briefing for the desk staff, in this order:\n"
    "1. Top 3 actions for this shift (one line each).\n"
    "2. Ready-to-send pickup nudges: one short message per parcel in the nudge list, in the listed tone "
    "(Gentle = kind and patient, Cheerful = upbeat, Playful = light 'did you forget me?'). Use the first "
    "name and the shelf slot; never the phone number.\n"
    "3. Batch pickups: who could collect for whom, and why it saves a trip.\n"
    "4. Couriers and gifts due today.\n"
    "5. The courier trip: the stop order and total minutes; name any stop a closed road cuts off.\n"
    "Use ONLY the codes, names, slots and numbers in the engine plan. Never invent parcels, prices or times. "
    "If a section is empty, say so in one line. Then answer the staff member's question if it asks for "
    "something else."
)

WORKFLOWS = {
    "copilot": {
        "label": "Care & Send Copilot",
        "source": "dify/parcel.yml (teacher's workflow)",
        "dify_key_env": "DIFY_PARCEL_KEY",
    },
    "planner": {
        "label": "Shift Planner (my workflow)",
        "source": "dify/swiftstop-shift-planner.yml (my workflow)",
        "dify_key_env": "DIFY_PLANNER_KEY",
    },
}


# -- configuration ----------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))


def load_env_file(path: str | None = None) -> None:
    """Read KEY=VALUE lines from .env into os.environ without overriding what is already set.

    Looks next to this file (group3-parcel/.env), then one folder up (the package root, where the
    teacher's guide puts it), then the current folder.
    """
    paths = [path] if path else [os.path.join(HERE, ".env"), os.path.join(os.path.dirname(HERE), ".env"), ".env"]
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        except OSError:
            continue


def settings_from_env() -> dict:
    return {
        "dify_base": os.environ.get("DIFY_API_BASE", DEFAULT_DIFY_BASE),
        "dify_keys": {w: os.environ.get(cfg["dify_key_env"], "") for w, cfg in WORKFLOWS.items()},
        "deepseek_key": os.environ.get("DEEPSEEK_API_KEY", ""),
        "deepseek_base": os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE),
        "deepseek_model": os.environ.get("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL),
    }


def pick_provider(workflow: str, settings: dict) -> str | None:
    """Dify if this workflow has a Dify key, otherwise DeepSeek if there is a DeepSeek key."""
    if settings["dify_keys"].get(workflow):
        return "dify"
    if settings.get("deepseek_key"):
        return "deepseek"
    return None


def mask(key: str) -> str:
    return f"{key[:4]}…{key[-4:]}" if key and len(key) > 10 else ("set" if key else "not set")


# -- the live snapshot sent to the planner ----------------------------------------------
def snapshot_query(question: str, snapshot: dict) -> str:
    return f"{question.strip() or 'Plan my shift.'}\n\n{planner_core.MARKER}\n{json.dumps(snapshot, ensure_ascii=False)}"


# -- HTTP ------------------------------------------------------------------------------
def _post(url: str, key: str, body: dict) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": "swiftstop-parcel/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read() or b"{}")


DIFY_ERRORS = {
    400: "Dify rejected the request (HTTP 400). Re-import the DSL, check the LLM node's model, and publish again.",
    401: "Dify returned HTTP 401: wrong or deleted app key. Create a new key under the app's API Access.",
    404: "Dify returned HTTP 404: check DIFY_API_BASE ends with /v1 and that the app is published.",
}


def ask_dify(base: str, key: str, query: str, conversation_id: str = "", user: str = "swiftstop-desk"):
    url = base.rstrip("/") + "/chat-messages"
    body = {"inputs": {}, "query": query, "response_mode": "blocking",
            "conversation_id": conversation_id or "", "user": user}
    try:
        data = _post(url, key, body)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:160]
        return False, DIFY_ERRORS.get(e.code, f"Dify returned HTTP {e.code}: {detail}"), conversation_id
    except (urllib.error.URLError, OSError) as e:
        return False, f"Could not reach Dify at {base} ({e.__class__.__name__}). Check the address and your network.", conversation_id
    except ValueError:
        return False, "Dify sent a reply that was not JSON. Check DIFY_API_BASE.", conversation_id
    answer = (data.get("answer") or "").strip()
    if not answer:
        return False, "Dify returned no answer. The app must be a Chatflow with an Answer node; re-import and publish.", conversation_id
    return True, answer, data.get("conversation_id", conversation_id)


def ask_deepseek(base: str, key: str, model: str, system: str, history: list[dict], question: str):
    url = base.rstrip("/") + "/chat/completions"
    messages = [{"role": "system", "content": system}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history[-10:] if m.get("role") in ("user", "assistant")]
    messages.append({"role": "user", "content": question})
    try:
        data = _post(url, key, {"model": model, "messages": messages, "temperature": 0.4})
    except urllib.error.HTTPError as e:
        hint = {401: "check the key and account balance", 400: f"check the model name (now '{model}')",
                402: "the account has no balance"}.get(e.code, e.read().decode(errors="replace")[:120])
        return False, f"DeepSeek returned HTTP {e.code}: {hint}.", ""
    except (urllib.error.URLError, OSError) as e:
        return False, f"Could not reach DeepSeek ({e.__class__.__name__}). Check your network.", ""
    except ValueError:
        return False, "DeepSeek sent a reply that was not JSON.", ""
    try:
        answer = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        return False, "DeepSeek returned no answer.", ""
    return (True, answer, "") if answer else (False, "DeepSeek returned an empty answer.", "")


# -- one entry point for the page ---------------------------------------------------------
NO_KEY = ("No AI connection yet. Open 'Connection settings' below and paste a Dify app key "
          "(starts with app-) or a DeepSeek key, or set {env} / DEEPSEEK_API_KEY in .env.")


def ask(workflow: str, question: str, settings: dict, history: list[dict] | None = None,
        conversation_id: str = "", snapshot: dict | None = None):
    """Ask one question. Returns (ok, text, conversation_id, provider). Never raises."""
    if workflow not in WORKFLOWS:
        return False, f"Unknown workflow: {workflow}", conversation_id, None
    question = (question or "").strip()
    if not question:
        return False, "Please type a question first.", conversation_id, None
    if len(question) > 2000:
        return False, "That question is too long (2,000 characters max).", conversation_id, None
    provider = pick_provider(workflow, settings)
    if provider is None:
        return False, NO_KEY.format(env=WORKFLOWS[workflow]["dify_key_env"]), conversation_id, None

    query = snapshot_query(question, snapshot) if (workflow == "planner" and snapshot is not None) else question
    if provider == "dify":
        ok, text, cid = ask_dify(settings["dify_base"], settings["dify_keys"][workflow], query, conversation_id)
        return ok, text, cid, "dify"

    if workflow == "planner":
        engine = planner_core.main(query)
        system = PLANNER_PROMPT.format(summary=engine["summary"], plan=engine["plan"])
        question = engine["question"]
    else:
        system = COPILOT_PROMPT
    ok, text, _ = ask_deepseek(settings["deepseek_base"], settings["deepseek_key"], settings["deepseek_model"],
                               system, history or [], question)
    return ok, text, "", "deepseek"
