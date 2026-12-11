"""AI Copilot: the Dify / DeepSeek connector, Frank's Shift Planner engine, and the two DSL files.

A tiny local HTTP server plays the part of Dify and DeepSeek, so no key and no tokens are needed.
"""
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import ai_helper  # noqa: E402
import planner_core  # noqa: E402

yaml = pytest.importorskip("yaml")


# -- fake Dify + DeepSeek -------------------------------------------------------------
class Fake:
    requests: list = []
    status = 200
    answer = "Here is your plan."


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.requests.append({"path": self.path, "auth": self.headers["Authorization"], "body": body})
        if Fake.status != 200:
            self.send_response(Fake.status)
            self.end_headers()
            self.wfile.write(b'{"message": "nope"}')
            return
        if self.path.endswith("/chat-messages"):
            reply = {"answer": Fake.answer, "conversation_id": body.get("conversation_id") or "conv-1"}
        else:
            reply = {"choices": [{"message": {"content": Fake.answer}}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def reset():
    Fake.requests, Fake.status, Fake.answer = [], 200, "Here is your plan."


def settings(base, dify=None, deepseek=""):
    return {"dify_base": base + "/v1", "dify_keys": {"copilot": "", "planner": "", **(dify or {})},
            "deepseek_key": deepseek, "deepseek_base": base, "deepseek_model": "deepseek-chat"}


SNAPSHOT = {
    "day": 20,
    "parcels": [
        {"code": "100001", "name": "Alice Chen", "dorm": "Dorm 1-302", "cell": "A-01", "arrived": 18, "status": "pending"},
        {"code": "100004", "name": "Chloe Wang", "dorm": "Dorm 1-508", "cell": "B-01", "arrived": 19, "status": "pending"},
        {"code": "100012", "name": "Leo Xu", "dorm": "Dorm 3-201", "cell": "D-03", "arrived": 12, "status": "notified"},
        {"code": "100013", "name": "Picked Up", "dorm": "Dorm 3-201", "cell": None, "arrived": 10, "status": "picked"},
    ],
    "groups": [["Dorm 1-302", "Dorm 1-508"], ["Dorm 3-201"]],
    "nudged_today": [],
    "send_queue": [{"id": "OUT-001", "recipient": "Ben", "service": "Same-city"},
                   {"id": "OUT-002", "recipient": "Cara", "service": "Standard"}],
    "gifts": [{"id": "GIFT-002", "recipient": "Bo", "occasion": "New Year", "days_left": 9},
              {"id": "GIFT-001", "recipient": "Ann", "occasion": "Birthday", "days_left": 1}],
}


def q(snapshot=SNAPSHOT, question="Plan my shift."):
    return ai_helper.snapshot_query(question, snapshot)


# -- connector ------------------------------------------------------------------------------
def test_no_key_gives_clear_message_not_crash(server):
    ok, text, cid, used = ai_helper.ask("copilot", "hi", settings(server))
    assert not ok and used is None and "Connection settings" in text and "DIFY_PARCEL_KEY" in text
    assert Fake.requests == []


def test_dify_request_format_and_conversation_memory(server):
    s = settings(server, dify={"copilot": "app-group"})
    ok, text, cid, used = ai_helper.ask("copilot", "Write a playful nudge", s)
    assert ok and text == "Here is your plan." and cid == "conv-1" and used == "dify"
    r = Fake.requests[0]
    assert r["path"] == "/v1/chat-messages" and r["auth"] == "Bearer app-group"
    assert r["body"]["query"] == "Write a playful nudge" and r["body"]["response_mode"] == "blocking"
    assert r["body"]["inputs"] == {} and r["body"]["user"]
    ai_helper.ask("copilot", "Shorter please", s, conversation_id=cid)
    assert Fake.requests[1]["body"]["conversation_id"] == "conv-1"      # follow-up keeps the thread


def test_each_workflow_uses_its_own_key(server):
    s = settings(server, dify={"copilot": "app-group", "planner": "app-frank"})
    ai_helper.ask("planner", "Plan my shift.", s, snapshot=SNAPSHOT)
    ai_helper.ask("copilot", "hello", s)
    assert [r["auth"] for r in Fake.requests] == ["Bearer app-frank", "Bearer app-group"]


def test_planner_sends_live_snapshot_without_phone_numbers(server):
    s = settings(server, dify={"planner": "app-frank"})
    ai_helper.ask("planner", "Who first?", s, snapshot=SNAPSHOT)
    query = Fake.requests[0]["body"]["query"]
    assert query.startswith("Who first?") and planner_core.MARKER in query
    sent = json.loads(query.split(planner_core.MARKER, 1)[1])
    assert sent["parcels"][0]["code"] == "100001" and "phone" not in json.dumps(sent)


def test_copilot_does_not_send_snapshot(server):
    ai_helper.ask("copilot", "hello", settings(server, dify={"copilot": "app-group"}), snapshot=SNAPSHOT)
    assert planner_core.MARKER not in Fake.requests[0]["body"]["query"]


@pytest.mark.parametrize("code, words", [(401, "wrong or deleted app key"), (404, "ends with /v1"),
                                         (400, "Re-import the DSL"), (500, "HTTP 500")])
def test_dify_errors_are_explained(server, code, words):
    Fake.status = code
    ok, text, _, _ = ai_helper.ask("copilot", "hi", settings(server, dify={"copilot": "app-x"}))
    assert not ok and words in text


def test_dify_empty_answer(server):
    Fake.answer = ""
    ok, text, _, _ = ai_helper.ask("copilot", "hi", settings(server, dify={"copilot": "app-x"}))
    assert not ok and "no answer" in text


def test_unreachable_dify():
    s = {"dify_base": "http://127.0.0.1:9/v1", "dify_keys": {"copilot": "app-x", "planner": ""},
         "deepseek_key": "", "deepseek_base": "", "deepseek_model": ""}
    ok, text, _, _ = ai_helper.ask("copilot", "hi", s)
    assert not ok and "Could not reach Dify" in text


def test_deepseek_planner_runs_same_engine_locally(server):
    s = settings(server, deepseek="sk-test")
    history = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"},
               {"role": "error", "content": "ignored"}]
    ok, text, _, used = ai_helper.ask("planner", "Who first?", s, history=history, snapshot=SNAPSHOT)
    assert ok and used == "deepseek"
    r = Fake.requests[0]
    assert r["path"] == "/chat/completions" and r["auth"] == "Bearer sk-test"
    msgs = r["body"]["messages"]
    assert msgs[0]["role"] == "system" and "Leo Xu (100012, 8d) → Gentle" in msgs[0]["content"]
    assert [m["role"] for m in msgs[1:]] == ["user", "assistant", "user"]
    assert msgs[-1]["content"] == "Who first?"                       # snapshot JSON is not sent as chat text


def test_dify_key_wins_over_deepseek(server):
    s = settings(server, dify={"copilot": "app-group"}, deepseek="sk-test")
    assert ai_helper.ask("copilot", "hi", s)[3] == "dify"
    assert ai_helper.ask("planner", "hi", s, snapshot=SNAPSHOT)[3] == "deepseek"   # no planner Dify key


@pytest.mark.parametrize("code, words", [(401, "key and account balance"), (402, "no balance"), (400, "model name")])
def test_deepseek_errors_are_explained(server, code, words):
    Fake.status = code
    ok, text, _, _ = ai_helper.ask("copilot", "hi", settings(server, deepseek="sk-x"))
    assert not ok and words in text


def test_empty_or_too_long_question(server):
    s = settings(server, dify={"copilot": "app-x"})
    assert "type a question" in ai_helper.ask("copilot", "   ", s)[1]
    assert "too long" in ai_helper.ask("copilot", "x" * 2001, s)[1]
    assert Fake.requests == []


def test_env_file_is_read_without_overriding(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nDIFY_PARCEL_KEY=app-from-file\nDEEPSEEK_MODEL='deepseek-reasoner'\nBROKEN LINE\n")
    monkeypatch.delenv("DIFY_PARCEL_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_MODEL", "already-set")
    ai_helper.load_env_file(str(env))
    s = ai_helper.settings_from_env()
    assert s["dify_keys"]["copilot"] == "app-from-file" and s["deepseek_model"] == "already-set"


def test_mask_never_shows_whole_key():
    assert ai_helper.mask("app-1234567890abcdef") == "app-…cdef"
    assert ai_helper.mask("") == "not set"


# -- Frank's Shift Planner engine ---------------------------------------------------------------
def plan(query):
    return planner_core.main(query)["plan"]


def section(text, title):
    block = text.split(title, 1)[1].split("\n\n", 1)[0]
    return [line[2:] for line in block.splitlines() if line.startswith("- ")]


def test_deque_puts_longest_wait_first_and_skips_nudged():
    nudges = section(plan(q()), "Nudges")
    assert nudges[0].startswith("Leo Xu (100012, 8d)")                # urgent, at the front
    assert nudges[1:] == ["Alice Chen (100001, 2d) → Playful", "Chloe Wang (100004, 1d) → Playful"]
    assert all("Picked Up" not in n for n in nudges)                   # only waiting parcels
    snap = {**SNAPSHOT, "nudged_today": ["100012"]}
    assert not any("Leo" in n for n in section(plan(q(snap)), "Nudges"))


def test_heap_watchlist_oldest_first():
    assert section(plan(q()), "Return watchlist") == [
        "Leo Xu (100012) waiting 8d", "Alice Chen (100001) waiting 2d", "Chloe Wang (100004) waiting 1d"]


def test_union_find_bundles_same_group_dorms():
    assert section(plan(q()), "Batch pickups") == ["one trip collects 2: Alice Chen A-01, Chloe Wang B-01"]
    split = {**SNAPSHOT, "groups": [["Dorm 1-302"], ["Dorm 1-508"], ["Dorm 3-201"]]}
    assert section(plan(q(split)), "Batch pickups") == ["no shared-group bundles right now"]


def test_queue_and_gift_heap():
    p = plan(q())
    assert section(p, "Courier dispatch") == ["OUT-001 to Ben (Same-city)", "OUT-002 to Cara (Standard)"]
    assert section(p, "Gift countdown") == ["GIFT-001 for Ann (Birthday): SHIP TODAY",
                                            "GIFT-002 for Bo (New Year): 9 days left"]


def test_empty_station_and_bad_snapshot():
    empty = {"day": 5, "parcels": [], "groups": [], "send_queue": [], "gifts": []}
    p = plan(q(empty))
    assert "nobody needs a nudge" in p and "no outbound orders" in p and "no gifts scheduled" in p
    r = planner_core.main("Plan\n" + planner_core.MARKER + "\n{not json")
    assert r["summary"].startswith("source=demo (snapshot could not be read)")
    assert planner_core.main("Plan my shift.")["summary"].startswith("source=demo;")
    assert planner_core.main("")["question"] == "Plan my shift."


# -- the two Dify DSL files ------------------------------------------------------------------------
def load(name):
    return yaml.safe_load(open(os.path.join(HERE, "dify", name), encoding="utf-8"))


@pytest.mark.parametrize("name", ["parcel.yml", "swiftstop-shift-planner.yml"])
def test_dsl_is_a_connected_chatflow(name):
    d = load(name)
    assert d["kind"] == "app" and d["app"]["mode"] == "advanced-chat"
    nodes = {n["id"]: n["data"] for n in d["workflow"]["graph"]["nodes"]}
    assert [nodes[i]["type"] for i in ("start_node", "ds_node", "llm_node", "answer_node")] == ["start", "code", "llm", "answer"]
    edges = [(e["source"], e["target"]) for e in d["workflow"]["graph"]["edges"]]
    assert edges == [("start_node", "ds_node"), ("ds_node", "llm_node"), ("llm_node", "answer_node")]
    text = open(os.path.join(HERE, "dify", name), encoding="utf-8").read()
    for node, var in re.findall(r"\{\{#([a-z_]+)\.([a-z_]+)#\}\}", text):     # every reference exists
        if node == "sys":
            assert var == "query"
        elif node == "ds_node":
            assert var in nodes["ds_node"]["outputs"]
        else:
            assert node == "llm_node" and var == "text"
    assert not re.search(r"\b(app|sk)-[A-Za-z0-9]{12,}", text)           # no real keys in the DSL


def test_planner_dsl_code_node_is_exactly_planner_core():
    code = next(n["data"]["code"] for n in load("swiftstop-shift-planner.yml")["workflow"]["graph"]["nodes"]
                if n["id"] == "ds_node")
    assert code == open(os.path.join(HERE, "planner_core.py"), encoding="utf-8").read()
    ns = {}
    exec(compile(code, "dify-code-node", "exec"), ns)                    # runs like Dify's sandbox would
    out = ns["main"](query=q())
    assert out == planner_core.main(q())
    assert all(isinstance(v, str) for v in out.values())


def test_planner_dsl_only_uses_sandbox_safe_imports():
    imports = re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_]+)", open(os.path.join(HERE, "planner_core.py")).read(), re.M)
    assert set(imports) <= {"json", "heapq", "collections"}
