"""planner_core.py — the data-structure engine of Frank's own Dify workflow, "SwiftStop Shift Planner".

The same `main()` runs in two places:
  * inside Dify, as the Python code node of dify/swiftstop-shift-planner.yml (pasted in verbatim), and
  * inside the app, when the AI Copilot talks to DeepSeek directly instead of Dify.

Input: one text query. The app appends a compact JSON snapshot of the live station after the
marker line `### STATION SNAPSHOT ###`. Without a snapshot, a small demo station is used.

New functions it adds to the system (things the station could not do before):
  1. Nudge plan        deque: parcels waiting 3+ days go to the FRONT (appendleft), others to the back;
                       parcels already nudged today are skipped; a tone is chosen per parcel.
  2. Return watchlist  min-heap on arrival day: the longest-waiting parcels come out first.
  3. Batch pickups     union-find on dorm pickup groups: waiting parcels whose dorms are in the same
                       group are bundled, so ONE trip by one roommate can collect all of them.
  4. Courier order     queue: outbound orders are dispatched first-booked, first-sent.
  5. Gift countdown    min-heap on arrival date: gifts due within 2 days are flagged as ship-today.

Only the Python standard library is used (json, heapq, collections), as Dify's sandbox requires.
"""
import heapq
import json
from collections import deque

MARKER = "### STATION SNAPSHOT ###"

DEMO = {
    "day": 20,
    "parcels": [
        {"code": "100001", "name": "Alice Chen", "dorm": "Dorm 1-302", "cell": "A-01", "arrived": 18, "status": "pending"},
        {"code": "100002", "name": "Brian Lee", "dorm": "Dorm 2-105", "cell": "A-02", "arrived": 15, "status": "notified"},
        {"code": "100004", "name": "Chloe Wang", "dorm": "Dorm 1-508", "cell": "B-01", "arrived": 19, "status": "pending"},
        {"code": "100012", "name": "Leo Xu", "dorm": "Dorm 3-201", "cell": "D-03", "arrived": 12, "status": "notified"},
    ],
    "groups": [["Dorm 1-302", "Dorm 1-508"], ["Dorm 2-105"], ["Dorm 3-201"]],
    "nudged_today": [],
    "send_queue": [{"id": "OUT-001", "recipient": "Ben", "service": "Same-city express · today"}],
    "gifts": [{"id": "GIFT-001", "recipient": "Ann", "occasion": "Birthday", "days_left": 1}],
}


def _parse(query):
    """Split the user's question from the JSON snapshot. Never raises."""
    text = query or ""
    if MARKER in text:
        question, _, raw = text.partition(MARKER)
        try:
            data = json.loads(raw.strip())
            if isinstance(data, dict):
                return question.strip(), data, "live"
        except ValueError:
            pass
        return question.strip(), DEMO, "demo (snapshot could not be read)"
    return text.strip(), DEMO, "demo"


class _UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # path compression
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _tone(days):
    if days >= 5:
        return "Gentle"      # long waits: kind, no pressure
    if days >= 3:
        return "Cheerful"
    return "Playful"


def main(query: str) -> dict:
    question, data, source = _parse(query)
    day = int(data.get("day", 0) or 0)
    waiting = [p for p in data.get("parcels", []) if p.get("status") in ("pending", "notified")]
    nudged = set(data.get("nudged_today", []))

    # 1. Nudge plan — deque, urgent at the front.
    plan = deque()
    oldest_first = sorted((p for p in waiting if p["code"] not in nudged), key=lambda p: int(p.get("arrived", day)))
    for p in oldest_first:                       # regular reminders join the back, oldest first
        days = day - int(p.get("arrived", day))
        if days < 3:
            plan.append(f"{p['name']} ({p['code']}, {days}d) → {_tone(days)}")
    for p in reversed(oldest_first):             # urgent ones jump the line; the longest wait ends up in front
        days = day - int(p.get("arrived", day))
        if days >= 3:
            plan.appendleft(f"{p['name']} ({p['code']}, {days}d) → {_tone(days)}")
    nudge_lines = list(plan)[:8]

    # 2. Return watchlist — min-heap on arrival day.
    heap = [(int(p.get("arrived", day)), p["code"], p["name"]) for p in waiting]
    heapq.heapify(heap)
    watch = []
    while heap and len(watch) < 3:
        arrived, code, name = heapq.heappop(heap)
        watch.append(f"{name} ({code}) waiting {day - arrived}d")

    # 3. Batch pickups — union-find on dorm groups.
    uf = _UnionFind()
    for group in data.get("groups", []):
        for dorm in group[1:]:
            uf.union(group[0], dorm)
    bundles = {}
    for p in waiting:
        bundles.setdefault(uf.find(p.get("dorm", "?")), []).append(p)
    batch_lines = []
    for members in bundles.values():
        if len(members) >= 2:
            names = ", ".join(f"{m['name']} {m['cell']}" for m in members)
            batch_lines.append(f"one trip collects {len(members)}: {names}")

    # 4. Courier order — queue, first booked first sent.
    couriers = deque(data.get("send_queue", []))
    courier_lines = []
    while couriers and len(courier_lines) < 5:
        o = couriers.popleft()
        courier_lines.append(f"{o.get('id')} to {o.get('recipient')} ({o.get('service')})")

    # 5. Gift countdown — min-heap on days left.
    gheap = [(int(g.get("days_left", 99)), g.get("id", "?"), g.get("recipient", "?"), g.get("occasion", ""))
             for g in data.get("gifts", [])]
    heapq.heapify(gheap)
    gift_lines = []
    while gheap and len(gift_lines) < 5:
        left, gid, who, occasion = heapq.heappop(gheap)
        flag = "SHIP TODAY" if left <= 2 else f"{left} days left"
        gift_lines.append(f"{gid} for {who} ({occasion}): {flag}")

    def block(title, lines, empty):
        return title + ":\n" + ("\n".join(f"- {line}" for line in lines) if lines else f"- {empty}")

    plan_text = "\n\n".join([
        block("Nudges (deque, urgent first)", nudge_lines, "nobody needs a nudge"),
        block("Return watchlist (min-heap)", watch, "no parcels waiting"),
        block("Batch pickups (union-find)", batch_lines, "no shared-group bundles right now"),
        block("Courier dispatch (queue)", courier_lines, "no outbound orders"),
        block("Gift countdown (min-heap)", gift_lines, "no gifts scheduled"),
    ])
    summary = (f"source={source}; day={day}; waiting={len(waiting)}; nudges={len(nudge_lines)}; "
               f"bundles={len(batch_lines)}; couriers={len(courier_lines)}; "
               f"gifts_today={sum('SHIP TODAY' in g for g in gift_lines)}")
    return {"question": question or "Plan my shift.", "summary": summary, "plan": plan_text}
