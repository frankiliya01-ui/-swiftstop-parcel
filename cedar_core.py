"""cedar_core.py — Version 4 engine for Story 3, "The Locker on Cedar Street".

Version 4 keeps the Version 1–3 station (parcels, shelf, queues, reminders, AI pages) and adds the
policy, safety and operations layer the story asks for. Everything here is plain Python with no
Streamlit import, so every rule can be unit-tested.

Modules (each answers one part of the brief)
  1. Fair pickup policy      pickup_policy(): free days, grace, one free extension, capped fee,
                             "no fair warning, no fee", hardship waiver, fee frozen during a dispute.
  2. Reminders (no spam)     ReminderPlanner: min-heap schedule, max 1 per day and 4 per parcel,
                             quiet hours chosen by the resident (night-shift aware), any channel.
  3. Disputes                DisputeDesk: FIFO queue, 2-day answer target, automatic rulings from
                             the notice log, platform escalation; complaints about staff are
                             reviewed, not auto-punished.
  4. Prohibited contents     intake_check(): declaration + keyword screen; live animals refused.
  5. Site safety             Sensor health (stale = UNKNOWN, never "safe"), SafetyDesk escalation
                             ladder for a suspected animal or person in a locker, false-alarm rule.
  6. Tamper / theft / outage Evidence records, hash-chained access log, offline pickup with a local
                             code table and a sync queue, reduced-security mode when the camera fails.
  7. Accessibility           Step-free lockers kept for residents who need them, app-free pickup.
  8. Privacy                 Footage retention, reason-logged viewing, notices with no names.
  9. Trust metrics           Measures fairness and safety, not only throughput.

Data structures reused from ds_core: MinHeap, Queue, HashTable, LinkedList.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from ds_core import HashTable, LinkedList, MinHeap, Queue

# ---------------------------------------------------------------------------------------------
# 1. Fair pickup policy
# ---------------------------------------------------------------------------------------------
POLICY = {
    "free_days": 3,             # days 0–3: free
    "grace_days": 2,            # days 4–5: still free, clear warning
    "extension_days": 3,        # one free extension a parcel, self-service (no reason needed)
    "max_extensions": 1,
    "fee_per_day": 1.0,         # small holding fee (yuan) after free + grace (+ extension)
    "fee_cap": 5.0,             # a fee can never grow past this
    "return_after_days": 14,    # returned to sender only after two weeks and a final notice
    "min_notices_for_fee": 2,   # no fair warning, no fee
    "max_reminders_per_day": 1,
    "max_reminders_total": 4,
}


def pickup_policy(days_waiting: int, notices_delivered: int = 0, extensions_used: int = 0,
                  concession: bool = False, dispute_open: bool = False) -> dict:
    """Decide the stage and fee for one parcel. Pure function, easy to test and to explain.

    Returns {stage, fee, fee_starts_day, reason, next_step}.
    """
    p = POLICY
    days = max(0, int(days_waiting))
    fee_starts = p["free_days"] + p["grace_days"] + p["extension_days"] * min(extensions_used, p["max_extensions"]) + 1
    if days >= p["return_after_days"]:
        stage = "return"
    elif days < fee_starts:
        stage = "free" if days <= p["free_days"] else ("extended" if extensions_used else "grace")
    else:
        stage = "fee"
    raw_fee = 0.0
    if stage in ("fee", "return"):
        raw_fee = min(p["fee_cap"], p["fee_per_day"] * (days - fee_starts + 1))
    fee, reason = raw_fee, "Inside the free period"
    if raw_fee:
        reason = f"¥{p['fee_per_day']:g} a day after {fee_starts - 1} free days of waiting, capped at ¥{p['fee_cap']:g}"
        if dispute_open:
            fee, reason = 0.0, "Fee frozen while the dispute is open"
        elif concession:
            fee, reason = 0.0, "Fee waived (hardship concession)"
        elif notices_delivered < p["min_notices_for_fee"]:
            fee, reason = 0.0, (f"No fee: only {notices_delivered} reminder(s) reached the resident; "
                                f"the rule needs {p['min_notices_for_fee']}")
    elif stage == "grace":
        reason = f"Grace period: free for the first {fee_starts - 1} days of waiting"
    elif stage == "extended":
        reason = f"Extended: free for the first {fee_starts - 1} days of waiting"
    next_step = {
        "free": "Collect any time with the code (lockers work 24/7).",
        "grace": "Still free. Tap 'extend' once for 3 more free days if you need them.",
        "extended": "Still free. The extension has been used.",
        "fee": "A small capped fee applies. You can dispute it at the counter or in the app.",
        "return": "Final notice sent; the parcel is being returned to the sender.",
    }[stage]
    if stage == "fee" and fee == 0:
        next_step = "No fee is charged (see the reason). Please collect soon."
    return {"stage": stage, "fee": round(fee, 2), "raw_fee": round(raw_fee, 2), "fee_starts_day": fee_starts,
            "reason": reason, "next_step": next_step}


# ---------------------------------------------------------------------------------------------
# Residents (only what the policy needs; no phone numbers stored here)
# ---------------------------------------------------------------------------------------------
CHANNELS = ("App", "SMS", "Paper slip", "Attendant call")


@dataclass
class Resident:
    name: str
    channel: str = "SMS"
    quiet_start: int = 22          # no messages from this hour...
    quiet_end: int = 7             # ...until this hour
    night_shift: bool = False
    concession: bool = False       # hardship: fees waived
    step_free: bool = False        # needs a low locker (wheelchair / pram / mobility)
    low_digital: bool = False      # prefers no app: paper slip + attendant help


def in_quiet_hours(hour: int, r: Resident) -> bool:
    if r.quiet_start == r.quiet_end:
        return False
    if r.quiet_start < r.quiet_end:
        return r.quiet_start <= hour < r.quiet_end
    return hour >= r.quiet_start or hour < r.quiet_end


# ---------------------------------------------------------------------------------------------
# 2. Reminders without spam
# ---------------------------------------------------------------------------------------------
REMINDER_PLAN = [  # (day after arrival, kind)
    (0, "arrival"),
    (2, "friendly"),
    (4, "grace"),
    (6, "final"),
]

REMINDER_TEXT = {
    "arrival": "Your parcel {code} is ready. Free for {free} days; lockers open 24/7 with your code.",
    "friendly": "Reminder: parcel {code} is still waiting. Free until day {free}.",
    "grace": "Parcel {code}: still free until day {grace_end}. Need more time? Reply EXTEND for 3 free days.",
    "final": "Final notice for {code}: a small fee (max ¥{cap}) starts on day {fee_day}. Ask us for help or dispute any time.",
}


class ReminderPlanner:
    """Min-heap of scheduled reminders, keyed by (day, hour). Caps: 1 a day, 4 a parcel."""

    def __init__(self) -> None:
        self.heap = MinHeap()
        self.sent = HashTable(16)      # code -> list of notices sent
        self.log: list[dict] = []

    def schedule(self, code: str, arrived_day: int, send_hour: int = 9) -> None:
        for offset, kind in REMINDER_PLAN:
            self.heap.push((arrived_day + offset) * 24 + send_hour, {"code": code, "kind": kind})

    def notices(self, code: str) -> list[dict]:
        return self.sent.get(code, []) or []

    def delivered_count(self, code: str) -> int:
        return sum(1 for n in self.notices(code) if n["delivered"])

    def tick(self, day: int, hour: int, residents: dict, parcels: dict, delivered=lambda r, ch: True) -> list[dict]:
        """Send every reminder that is due by (day, hour). Returns what was sent."""
        now = day * 24 + hour
        out, later = [], []
        while not self.heap.is_empty() and self.heap.peek_priority() <= now:
            item = self.heap.pop()
            code = item["code"]
            parcel = parcels.get(code)
            if not parcel or parcel.get("status") not in ("pending", "notified"):
                continue                                  # collected: nothing to send
            r = residents.get(parcel["name"]) or Resident(parcel["name"])
            notes = self.notices(code)
            if len(notes) >= POLICY["max_reminders_total"]:
                continue
            if any(n["day"] == day for n in notes):
                later.append(((day + 1) * 24 + r.quiet_end, item))   # max 1 a day: try tomorrow
                continue
            if in_quiet_hours(hour, r):
                later.append((day * 24 + r.quiet_end if hour < r.quiet_end else (day + 1) * 24 + r.quiet_end, item))
                continue
            info = pickup_policy(day - parcel["arrived"], len(notes))
            text = REMINDER_TEXT[item["kind"]].format(
                code=code, free=parcel["arrived"] + POLICY["free_days"],
                grace_end=parcel["arrived"] + info["fee_starts_day"] - 1,
                fee_day=parcel["arrived"] + info["fee_starts_day"], cap=f"{POLICY['fee_cap']:g}")
            channel = "Paper slip" if r.low_digital else r.channel
            note = {"day": day, "hour": hour, "kind": item["kind"], "channel": channel,
                    "delivered": bool(delivered(r, channel)), "text": text}
            self.sent.put(code, notes + [note])
            self.log.append({"code": code, "name": r.name, **note})
            out.append({"code": code, "name": r.name, **note})
        for prio, item in later:
            self.heap.push(prio, item)
        return out


# ---------------------------------------------------------------------------------------------
# 3. Disputes
# ---------------------------------------------------------------------------------------------
DISPUTE_TYPES = ("Fee", "Late pickup reason", "Unfair treatment", "Damaged or missing parcel")


@dataclass
class Dispute:
    id: str
    code: str
    resident: str
    kind: str
    note: str
    opened_day: int
    status: str = "open"           # open -> resolved | escalated
    outcome: str = ""
    resolved_day: int | None = None
    staff_followed_policy: bool | None = None


class DisputeDesk:
    """FIFO queue of disputes. Answer target: 2 days. Unanswered after 3 days -> platform."""

    ANSWER_DAYS = 2
    ESCALATE_DAYS = 3

    def __init__(self) -> None:
        self.queue = Queue(8)
        self.by_id = HashTable(8)
        self.seq = 0

    def open(self, code: str, resident: str, kind: str, note: str, day: int) -> Dispute:
        if kind not in DISPUTE_TYPES:
            raise ValueError("Unknown dispute type")
        self.seq += 1
        d = Dispute(f"D-{self.seq:03d}", code, resident, kind, note.strip()[:300], day)
        self.queue.enqueue(d.id)
        self.by_id.put(d.id, d)
        return d

    def open_for(self, code: str) -> Dispute | None:
        return next((d for d in self.by_id.values() if d.code == code and d.status == "open"), None)

    def all(self) -> list[Dispute]:
        return sorted(self.by_id.values(), key=lambda d: d.id)

    def suggest(self, d: Dispute, notices_delivered: int, days_waiting: int, concession: bool) -> str:
        """The rule-based recommendation the attendant sees (she does not decide alone)."""
        if d.kind == "Fee":
            info = pickup_policy(days_waiting, notices_delivered, concession=concession)
            if info["fee"] == 0:
                return "Waive: the policy gives no fee here (" + info["reason"] + ")."
            if notices_delivered < 3:
                return "Reduce by half: the minimum notices were sent, but no final notice reached them."
            return "Explain and keep the fee, or waive once as goodwill (first dispute)."
        if d.kind == "Unfair treatment":
            return "Review the access log and notice log with the building manager. The attendant is heard first."
        if d.kind == "Damaged or missing parcel":
            return "Open a theft/damage incident, preserve evidence, and file a platform claim."
        return "Accept the reason and give one extension if it has not been used."

    def resolve(self, dispute_id: str, outcome: str, day: int, staff_followed_policy: bool | None = None) -> Dispute:
        d = self.by_id.get(dispute_id)
        if not d or d.status != "open":
            raise ValueError("Dispute is not open")
        d.status, d.outcome, d.resolved_day = "resolved", outcome, day
        d.staff_followed_policy = staff_followed_policy
        return d

    def escalate_overdue(self, day: int) -> list[Dispute]:
        moved = []
        for d in self.by_id.values():
            if d.status == "open" and day - d.opened_day >= self.ESCALATE_DAYS:
                d.status = "escalated"
                d.outcome = "Sent to the platform with the evidence pack (notice log + access log)."
                moved.append(d)
        return moved

    def within_target(self) -> tuple[int, int]:
        done = [d for d in self.by_id.values() if d.status == "resolved"]
        ok = sum(1 for d in done if d.resolved_day - d.opened_day <= self.ANSWER_DAYS)
        return ok, len(done)


# ---------------------------------------------------------------------------------------------
# 4. Prohibited contents
# ---------------------------------------------------------------------------------------------
PROHIBITED = {
    "Live animals": ["kitten", "cat", "puppy", "dog", "bird", "hamster", "rabbit", "fish", "turtle",
                     "pet", "animal", "live", "猫", "狗", "宠物", "活体"],
    "Hazardous": ["battery", "lithium", "gas", "fuel", "flammable", "chemical", "acid", "firework", "lighter"],
    "Perishable": ["seafood", "meat", "frozen", "ice cream", "fresh", "milk", "cake"],
    "Weapons / sharp": ["knife", "blade", "weapon"],
}
INTAKE_RULES = {
    "Live animals": ("refuse", "Never in a locker. A locker is not a safe place for any living being."),
    "Hazardous": ("refuse", "Refused at the station; return to courier with the reason."),
    "Weapons / sharp": ("counter", "Held at the counter; handed over with ID only."),
    "Perishable": ("counter", "Counter only, same-day pickup; resident called at once."),
}


def _mentions(text: str, word: str) -> bool:
    """Whole-word match for English (so "delivery" is not "live"), plain match for Chinese."""
    if word.isascii():
        return re.search(r"\b" + re.escape(word) + r"s?\b", text) is not None
    return word in text


def intake_check(description: str, declared: dict | None = None) -> dict:
    """Screen a parcel at intake. The station cannot inspect every parcel, so this combines the
    sender/courier declaration with a keyword screen of the label. It reduces risk; it is not proof."""
    text = (description or "").lower()
    declared = declared or {}
    declared_hits = {cat for cat, yes in declared.items() if yes and cat in PROHIBITED}
    word_hits = {cat for cat, words in PROHIBITED.items() if any(_mentions(text, w) for w in words)} - declared_hits
    order = ["Live animals", "Hazardous", "Weapons / sharp", "Perishable"]
    if declared_hits:
        worst = next(c for c in order if c in declared_hits)
        action, reason = INTAKE_RULES[worst]
        return {"decision": action, "categories": sorted(declared_hits | word_hits), "reason": reason,
                "locker_ok": False}
    if word_hits:
        worst = next(c for c in order if c in word_hits)
        return {"decision": "check", "categories": sorted(word_hits), "locker_ok": False,
                "reason": f"The label suggests '{worst}'. Hold at the counter and ask the courier or sender "
                          "what is inside before any locker is used (it may be a false alarm, e.g. 'pet supplies')."}
    return {"decision": "accept", "categories": [], "reason": "No prohibited content declared or detected",
            "locker_ok": True}


# ---------------------------------------------------------------------------------------------
# 5. Sensors and the safety desk
# ---------------------------------------------------------------------------------------------
SENSOR_LIMITS = {
    "Temperature": ("Air temperature inside one locker.",
                    "Cannot tell if anything is alive. A normal reading does NOT mean an animal is safe."),
    "Sound": ("Noise inside a locker (crying, scratching).",
              "Traffic and phones cause false alarms; a quiet animal makes no sound."),
    "Door": ("Whether a locker door is open, closed or forced.", "Cannot see what is inside."),
    "Camera": ("Who stands at the lockers and when.", "Cannot see inside lockers; fails in the dark or if covered."),
    "Light": ("Whether the site is lit at night.", "Says nothing about people or parcels."),
    "Network": ("Whether lockers can reach the platform.", "When down, the station must work offline."),
}
STALE_AFTER_MIN = 10
HOT_C = 35.0


@dataclass
class Sensor:
    id: str
    kind: str
    locker: str | None = None
    value: float | None = None
    last_seen: int = 0             # minute of the last heartbeat
    fault: bool = False
    false_alarms: int = 0


def sensor_state(s: Sensor, now: int) -> str:
    """ok | fault | unknown. A silent sensor is UNKNOWN, never assumed safe."""
    if s.fault:
        return "fault"
    if now - s.last_seen > STALE_AFTER_MIN:
        return "unknown"
    return "ok"


CONTACTS = [  # the escalation ladder: who, how fast
    ("Attendant on duty", 0),
    ("On-call manager", 0),
    ("Building manager (master key)", 0),
    ("Animal welfare / emergency 110 or 119", 3),
]


@dataclass
class SafetyEvent:
    id: str
    kind: str                      # living_being | heat | tamper | theft | camera_down | outage | hazard
    locker: str | None
    minute: int
    source: str                    # sensor id, "resident report", "attendant"
    severity: str                  # critical | warning | info
    status: str = "open"           # open -> acknowledged -> resolved
    timeline: list = field(default_factory=list)
    ack_minute: int | None = None
    note: str = ""


class SafetyDesk:
    """Runs the procedures. Critical events cannot be closed by a sensor; only a human check closes them."""

    ACK_LIMIT_MIN = 3              # no acknowledgement in 3 minutes -> emergency services

    def __init__(self) -> None:
        self.events = HashTable(16)
        self.seq = 0

    def _new(self, kind, locker, minute, source, severity, note="") -> SafetyEvent:
        self.seq += 1
        e = SafetyEvent(f"S-{self.seq:03d}", kind, locker, minute, source, severity, note=note)
        self.events.put(e.id, e)
        return e

    def all(self) -> list[SafetyEvent]:
        return sorted(self.events.values(), key=lambda e: e.id)

    def open_events(self) -> list[SafetyEvent]:
        return [e for e in self.all() if e.status != "resolved"]

    def report_living_being(self, locker: str, minute: int, source: str, lock_online: bool) -> SafetyEvent:
        """Suspected animal or person in a locker: CRITICAL from the first second."""
        e = self._new("living_being", locker, minute, source, "critical",
                      "Suspected animal or person inside a locker")
        e.timeline.append((minute, "CRITICAL raised. Page attendant, on-call manager and building manager at once."))
        if lock_online:
            e.timeline.append((minute, f"Locker {locker} unlocked remotely; first person on site opens it."))
        else:
            e.timeline.append((minute, f"Remote unlock unavailable: building manager brings the master key to {locker}."))
        e.timeline.append((minute, "Resident/sender of this locker contacted; nobody waits for permission to open."))
        return e

    def sensor_reading(self, s: Sensor, minute: int) -> SafetyEvent | None:
        """A sensor alone raises a WARNING with a 15-minute check, unless two signals agree."""
        if s.kind == "Temperature" and s.value is not None and s.value >= HOT_C:
            return self._new("heat", s.locker, minute, s.id, "warning",
                             f"Locker {s.locker} at {s.value:.0f}°C: check in person within 15 minutes.")
        if s.kind == "Sound" and s.value:
            return self._new("sound", s.locker, minute, s.id, "warning",
                             f"Sound in locker {s.locker}: check in person within 15 minutes.")
        return None

    def combine(self, locker: str, minute: int, sensors: list[Sensor], lock_online: bool) -> SafetyEvent | None:
        """Heat AND sound in the same locker = treat as a living being (critical)."""
        hot = any(s.kind == "Temperature" and s.locker == locker and (s.value or 0) >= HOT_C for s in sensors)
        noise = any(s.kind == "Sound" and s.locker == locker and s.value for s in sensors)
        if hot and noise:
            return self.report_living_being(locker, minute, "heat + sound sensors", lock_online)
        return None

    def acknowledge(self, event_id: str, who: str, minute: int) -> SafetyEvent:
        e = self.events.get(event_id)
        e.status, e.ack_minute = "acknowledged", minute
        e.timeline.append((minute, f"Acknowledged by {who} ({minute - e.minute} min after the alert)."))
        return e

    def check_timers(self, minute: int) -> list[str]:
        """Escalate critical events nobody has acknowledged in time."""
        out = []
        for e in self.open_events():
            if e.severity == "critical" and e.status == "open" and minute - e.minute >= self.ACK_LIMIT_MIN:
                if not any("EMERGENCY" in t for _, t in e.timeline):
                    e.timeline.append((minute, "EMERGENCY: no acknowledgement in 3 minutes. Call animal welfare / "
                                               "110 or 119 now and send the master-key holder."))
                    out.append(e.id)
        return out

    def resolve(self, event_id: str, minute: int, checked_by: str, finding: str, false_alarm: bool = False,
                sensors: dict | None = None) -> SafetyEvent:
        if not checked_by.strip() or not finding.strip():
            raise ValueError("A person must check on site and write what they found before closing")
        e = self.events.get(event_id)
        e.status = "resolved"
        e.timeline.append((minute, f"Checked on site by {checked_by}: {finding}"))
        if false_alarm and sensors is not None and e.source in sensors:
            sensors[e.source].false_alarms += 1
            e.timeline.append((minute, "Marked false alarm. Sensor stays ON; maintenance check after 3 false alarms."))
        return e

    def response_minutes(self) -> list[int]:
        return [e.ack_minute - e.minute for e in self.all() if e.ack_minute is not None]


# ---------------------------------------------------------------------------------------------
# 6. Evidence, access log, offline mode
# ---------------------------------------------------------------------------------------------
class AccessLog:
    """Append-only, hash-chained log (linked list). Editing any old entry breaks the chain."""

    def __init__(self) -> None:
        self.entries = LinkedList()
        self.last_hash = "0" * 16

    def add(self, minute: int, actor: str, action: str, locker: str | None = None) -> dict:
        body = {"minute": minute, "actor": actor, "action": action, "locker": locker, "prev": self.last_hash}
        h = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
        entry = {**body, "hash": h}
        self.entries.append(entry)
        self.last_hash = h
        return entry

    def verify(self) -> bool:
        prev = "0" * 16
        for e in self.entries.to_list():
            body = {k: e[k] for k in ("minute", "actor", "action", "locker", "prev")}
            if e["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16] != e["hash"]:
                return False
            prev = e["hash"]
        return True

    def window(self, start: int, end: int, locker: str | None = None) -> list[dict]:
        return [e for e in self.entries.to_list() if start <= e["minute"] <= end and (locker is None or e["locker"] == locker)]


FOOTAGE_RETENTION_DAYS = 30


def evidence_pack(event: SafetyEvent, log: AccessLog, camera_ok: bool) -> dict:
    """What is preserved after tamper or theft: limited, time-boxed, no unrelated people."""
    entries = log.window(event.minute - 30, event.minute + 30, event.locker)
    return {
        "event": event.id, "locker": event.locker, "minute": event.minute,
        "footage": (f"Clip {event.minute - 15}–{event.minute + 15} min held for the case (normal deletion after "
                    f"{FOOTAGE_RETENTION_DAYS} days is paused)" if camera_ok
                    else "Camera was down: rely on the access log and witness notes"),
        "access_log": entries,
        "log_chain_valid": log.verify(),
        "platform_report": f"Incident {event.id} at locker {event.locker}: {event.kind}. Evidence pack attached.",
    }


def community_notice(kind: str, lang: str = "en") -> str:
    """A notice for residents. Never names a person or shows footage."""
    en = {
        "theft": "A parcel was taken from the Cedar Street lockers. The locker is closed while we investigate with "
                 "the platform. Please collect parcels with your own code only, and tell the attendant if you see damage.",
        "tamper": "A locker screen was damaged. That locker is out of service; your parcels are safe and can be "
                  "collected at the counter with your code and ID.",
        "animal": "Reminder: lockers are for parcels only. Never place an animal or a person in a locker, even for a "
                  "minute. If you hear a sound from a locker, call the number on the sign at once.",
        "outage": "The locker network is down. Pickup still works: show your code (SMS or paper slip) at the counter.",
    }
    zh = {
        "theft": "雪松街快递柜有一个包裹被盗。调查期间该柜门暂停使用。请只用自己的取件码取件，发现损坏请告知值班员。",
        "tamper": "一台快递柜屏幕被损坏，该柜暂停使用。您的包裹是安全的，可凭取件码和证件到柜台领取。",
        "animal": "提醒：快递柜只能存放包裹。任何时候都不要把动物或人放进柜子里。如果听到柜内有声音，请立即拨打标牌上的电话。",
        "outage": "快递柜网络中断，但仍可取件：请到柜台出示取件码（短信或纸条）。",
    }
    return (zh if lang == "zh" else en)[kind]


class OfflineMode:
    """When the network is down, pickups are checked against a local code table (hash table)
    and every action waits in a sync queue until the network returns."""

    def __init__(self) -> None:
        self.online = True
        self.local_codes = HashTable(16)   # pickup code -> sha256(code + PIN)
        self.sync_queue = Queue(8)

    @staticmethod
    def _digest(code: str, pin: str) -> str:
        return hashlib.sha256(f"{code}:{pin}".encode()).hexdigest()

    @staticmethod
    def pin_for(code: str) -> str:
        """A short PIN printed on the paper slip / SMS (derived here so the demo is repeatable)."""
        return str(int(hashlib.sha256(f"cedar-{code}".encode()).hexdigest(), 16) % 10000).zfill(4)

    def cache(self, codes: list[str]) -> None:
        for c in codes:
            self.local_codes.put(c, self._digest(c, self.pin_for(c)))

    def verify(self, code: str, pin: str) -> bool:
        d = self.local_codes.get(code)
        return d is not None and d == self._digest(code, pin)

    def record(self, action: dict) -> None:
        self.sync_queue.enqueue(action)

    def go_online(self) -> list[dict]:
        self.online = True
        flushed = []
        while not self.sync_queue.is_empty():
            flushed.append(self.sync_queue.dequeue())
        return flushed


# ---------------------------------------------------------------------------------------------
# 7. Lockers and accessibility
# ---------------------------------------------------------------------------------------------
@dataclass
class Locker:
    id: str
    row: int                        # 1 = bottom (step-free reach)
    parcel: str | None = None
    status: str = "ok"              # ok | out_of_service | open
    accessible: bool = False


def build_lockers(rows: int = 4, per_row: int = 10) -> list[Locker]:
    """40 lockers. The bottom row is reachable from a wheelchair or beside a pram."""
    return [Locker(f"L{r}{c:02d}", r, accessible=(r == 1)) for r in range(1, rows + 1) for c in range(1, per_row + 1)]


def assign_locker(lockers: list[Locker], step_free: bool, blocked: set | None = None) -> Locker | None:
    """Step-free residents get a bottom-row locker first. Everyone else uses upper rows first,
    so bottom lockers stay free for the people who need them. Lockers in `blocked` (too hot) are skipped."""
    blocked = blocked or set()
    free = [lk for lk in lockers if lk.parcel is None and lk.status == "ok" and lk.id not in blocked]
    if step_free:
        free.sort(key=lambda lk: (not lk.accessible, lk.id))
    else:
        free.sort(key=lambda lk: (lk.accessible, -lk.row, lk.id))
    return free[0] if free else None


APP_FREE_OPTIONS = [
    "Pickup code by SMS or printed paper slip — no app needed",
    "Counter pickup with code + ID during help hours (attendant assists)",
    "Proxy pickup by a neighbour in the same building group (Version 3 feature, kept)",
    "Large-print signs in English and Chinese; voice call reminder for residents who ask",
    "Bottom-row lockers and a clear 1.5 m space for wheelchairs and prams",
]

# ---------------------------------------------------------------------------------------------
# 8. Privacy
# ---------------------------------------------------------------------------------------------
PRIVACY_RULES = [
    "Phone numbers are masked on every screen and never sent to the AI workflow.",
    f"Camera footage is deleted after {FOOTAGE_RETENTION_DAYS} days unless an incident puts a hold on one clip.",
    "Viewing footage needs a role and a written reason; every view is written to the access log.",
    "Community notices never name or show a person.",
    "Dispute records keep only the code, the reason and the outcome.",
    "Sensors measure lockers, not people: no microphones record speech, no cameras inside lockers.",
]


def view_footage(log: AccessLog, minute: int, role: str, reason: str) -> tuple[bool, str]:
    if role not in ("Building manager", "Platform investigator", "Police"):
        return False, "Only the building manager, a platform investigator or the police may view footage"
    if len(reason.strip()) < 10:
        return False, "Write the reason (at least 10 characters); it is kept in the access log"
    log.add(minute, role, f"Viewed footage: {reason.strip()}")
    return True, "Access granted and logged"


# ---------------------------------------------------------------------------------------------
# 9. Trust metrics
# ---------------------------------------------------------------------------------------------
def trust_metrics(fees: list[dict], planner: ReminderPlanner, desk: DisputeDesk, safety: SafetyDesk,
                  sensors: list[Sensor], minute: int, parcel_codes: list[str]) -> dict:
    charged = sum(f["fee"] for f in fees)
    would = sum(f["raw_fee"] for f in fees)
    per_parcel = [len(planner.notices(c)) for c in parcel_codes] or [0]
    ok, done = desk.within_target()
    resp = safety.response_minutes()
    healthy = sum(1 for s in sensors if sensor_state(s, minute) == "ok")
    return {
        "Fees charged (¥)": round(charged, 2),
        "Fees waived by fairness rules (¥)": round(would - charged, 2),
        "Max reminders to one parcel": max(per_parcel),
        "Disputes answered within 2 days": f"{ok}/{done}" if done else "—",
        "Open disputes": sum(1 for d in desk.all() if d.status == "open"),
        "Safety alerts acknowledged (avg min)": round(sum(resp) / len(resp), 1) if resp else "—",
        "Open safety events": len(safety.open_events()),
        "Sensors reporting": f"{healthy}/{len(sensors)}",
    }


# ---------------------------------------------------------------------------------------------
# 10. CedarOps — connects the rules above to the Version 1–3 station
# ---------------------------------------------------------------------------------------------
SEED_PROFILES = {   # demo residents: the story's people, mapped onto the existing seed parcels
    "Leo Xu": Resident("Leo Xu", "SMS", quiet_start=8, quiet_end=16, night_shift=True),
    "Karen He": Resident("Karen He", "SMS"),
    "Jason Feng": Resident("Jason Feng", "Paper slip", concession=True, low_digital=True),
    "Grace Zhou": Resident("Grace Zhou", "SMS", step_free=True),
}
FAILED_SMS = {"Karen He"}          # demo: her number changed, so SMS never arrives


class CedarOps:
    """Version 4 state that sits next to the Version 3 StationState (composition, no rewrite)."""

    def __init__(self, station) -> None:
        self.station = station
        self.residents: dict[str, Resident] = {}
        self.planner = ReminderPlanner()
        self.extensions = HashTable(16)          # code -> extensions used
        self.disputes = DisputeDesk()
        self.safety = SafetyDesk()
        self.log = AccessLog()
        self.offline = OfflineMode()
        self.lockers = build_lockers()
        self.locker_of = HashTable(16)           # code -> locker id
        self.minute = 0                          # minutes into today's shift
        self.hour = 9
        self.help_mode = False
        self.outside_c = 28.0                    # today's weather (heat map)
        self.sensors: dict[str, Sensor] = {}
        self._seed()

    # -- setup ----------------------------------------------------------------------------
    def _parcels(self) -> dict:
        return {p.code: {"code": p.code, "name": p.name, "arrived": p.arrived, "status": p.status}
                for p in self.station.parcels.values()}

    def _delivered(self, r: Resident, channel: str) -> bool:
        return not (channel == "SMS" and r.name in FAILED_SMS)

    def _seed(self) -> None:
        for p in self.station.parcels.values():
            self.residents.setdefault(p.name, SEED_PROFILES.get(p.name, Resident(p.name)))
        waiting = sorted(self.station.pending(), key=lambda p: p.arrived)
        for p in waiting:
            self.planner.schedule(p.code, p.arrived, send_hour=self._send_hour(self.residents[p.name]))
        # replay the past days so the notice log is realistic
        first = min((p.arrived for p in waiting), default=self.station.day)
        parcels = self._parcels()
        for day in range(first, self.station.day + 1):
            for hour in range(24):
                if day == self.station.day and hour > self.hour:
                    break
                self.planner.tick(day, hour, self.residents, parcels, self._delivered)
        for p in waiting:
            r = self.residents[p.name]
            lk = assign_locker(self.lockers, r.step_free)
            if lk:
                lk.parcel = p.code
                self.locker_of.put(p.code, lk.id)
        for lid in ("L105", "L206", "L310", "L402"):
            self.sensors[f"T-{lid}"] = Sensor(f"T-{lid}", "Temperature", lid, 24.0)
            self.sensors[f"S-{lid}"] = Sensor(f"S-{lid}", "Sound", lid, 0)
        for kind in ("Camera", "Light", "Network"):
            self.sensors[kind] = Sensor(kind, kind, None, 1)
        self.offline.cache([p.code for p in waiting])
        self.log.add(0, "System", "Version 4 started; lockers assigned; reminder plan loaded")

    @staticmethod
    def _send_hour(r: Resident) -> int:
        """Send at a time the resident is awake: night-shift workers get late-afternoon messages."""
        return 17 if r.night_shift else 9

    # -- clock ----------------------------------------------------------------------------
    def advance(self, minutes: int) -> list[str]:
        self.minute += minutes
        for s in self.sensors.values():
            if not s.fault:
                s.last_seen = self.minute
        return self.safety.check_timers(self.minute)

    def new_day(self) -> list[dict]:
        """Called when the station moves to the next day: send due reminders, escalate disputes."""
        sent = []
        for hour in range(24):
            sent += self.planner.tick(self.station.day, hour, self.residents, self._parcels(), self._delivered)
        self.disputes.escalate_overdue(self.station.day)
        return sent

    # -- fair pickup ----------------------------------------------------------------------
    def fee_for(self, code: str) -> dict:
        p = self.station.parcels.get(code)
        r = self.residents.get(p.name) or Resident(p.name)
        return pickup_policy(self.station.day - p.arrived, self.planner.delivered_count(code),
                             self.extensions.get(code, 0) or 0, r.concession, self.disputes.open_for(code) is not None)

    def fee_rows(self) -> list[dict]:
        rows = []
        for p in sorted(self.station.pending(), key=lambda p: p.arrived):
            info = self.fee_for(p.code)
            rows.append({"code": p.code, "name": p.name, "days": self.station.day - p.arrived,
                         "notices": self.planner.delivered_count(p.code), "locker": self.locker_of.get(p.code),
                         **info})
        return rows

    def extend(self, code: str) -> tuple[bool, str]:
        p = self.station.parcels.get(code)
        if not p or p.status not in ("pending", "notified"):
            return False, "This parcel is not waiting for pickup"
        used = self.extensions.get(code, 0) or 0
        if used >= POLICY["max_extensions"]:
            return False, "The free extension for this parcel has already been used"
        self.extensions.put(code, used + 1)
        self.log.add(self.minute, p.name, f"Extended {code} by {POLICY['extension_days']} free days")
        info = self.fee_for(code)
        return True, f"{p.name}'s {code} is now free until the end of day {p.arrived + info['fee_starts_day'] - 1}"

    # -- lockers, help mode, offline ------------------------------------------------------
    def locker(self, lid: str) -> Locker | None:
        return next((lk for lk in self.lockers if lk.id == lid), None)

    def set_help_mode(self, on: bool) -> str:
        """The attendant steps away to help someone: the counter shelf locks, lockers stay code-only."""
        self.help_mode = on
        self.log.add(self.minute, "Attendant", "Help mode ON: counter locked" if on else "Help mode OFF: back at counter")
        return ("Counter locked and the camera watch flag set while the attendant helps a resident. "
                "Lockers still open only with a valid code." if on else "Attendant back at the counter.")

    def counter_pickup_allowed(self) -> bool:
        return not self.help_mode

    def camera_down(self) -> bool:
        return sensor_state(self.sensors["Camera"], self.minute) != "ok"

    def offline_pickup(self, code: str, pin: str) -> tuple[bool, str]:
        if self.offline.online:
            return False, "The network is up; use the normal pickup"
        if not self.offline.verify(code.strip(), pin.strip()):
            self.log.add(self.minute, "Locker (offline)", f"Rejected offline pickup attempt for {code}")
            return False, "Code and PIN do not match the local list"
        p = self.station.parcels.get(code.strip())
        if not p or p.status not in ("pending", "notified"):
            return False, "This parcel is not waiting for pickup"
        lid = self.locker_of.get(p.code)
        self.station._hand_over(p)
        if lid and self.locker(lid):
            self.locker(lid).parcel = None
        self.offline.record({"minute": self.minute, "action": "pickup", "code": p.code})
        self.log.add(self.minute, "Locker (offline)", f"Offline pickup {p.code}", lid)
        return True, f"{p.name} collected {p.code} offline; it will sync when the network returns"

    def go_offline(self) -> str:
        self.offline.online = False
        self.offline.cache([p.code for p in self.station.pending()])
        self.sensors["Network"].fault = True
        self.log.add(self.minute, "System", "Network down: offline mode")
        return "Offline mode: pickups checked against the local code list; actions queued for sync."

    def go_online(self) -> list[dict]:
        self.sensors["Network"].fault = False
        self.sensors["Network"].last_seen = self.minute
        flushed = self.offline.go_online()
        self.log.add(self.minute, "System", f"Network back: {len(flushed)} queued action(s) synced")
        return flushed

    # -- incidents ------------------------------------------------------------------------
    def report_tamper(self, lid: str, what: str) -> dict:
        lk = self.locker(lid)
        if lk:
            lk.status = "out_of_service"
        e = self.safety._new("tamper", lid, self.minute, "attendant", "warning", what)
        e.timeline.append((self.minute, f"Locker {lid} taken out of service; its parcel moves to the counter."))
        self.log.add(self.minute, "Attendant", f"Tamper reported: {what}", lid)
        return evidence_pack(e, self.log, not self.camera_down())

    def report_theft(self, code: str) -> dict:
        p = self.station.parcels.get(code)
        lid = self.locker_of.get(code)
        e = self.safety._new("theft", lid, self.minute, "resident report", "warning", f"Parcel {code} missing")
        e.timeline.append((self.minute, "Resident told; platform claim opened; locker frozen for inspection."))
        if lid and self.locker(lid):
            self.locker(lid).status = "out_of_service"
        if p and p.status in ("pending", "notified"):
            p.status = "missing"                   # no more reminders or fees for a stolen parcel
        self.log.add(self.minute, "Attendant", f"Theft reported for {code}", lid)
        return evidence_pack(e, self.log, not self.camera_down())

    def metrics(self) -> dict:
        fees = [self.fee_for(p.code) for p in self.station.pending()]
        codes = [p.code for p in self.station.parcels.values()]
        return trust_metrics(fees, self.planner, self.disputes, self.safety, list(self.sensors.values()),
                             self.minute, codes)

    def sync(self) -> None:
        """Pick up parcels added after Version 4 started (intake page): resident, reminders, locker."""
        for p in self.station.pending():
            if self.locker_of.get(p.code) is None:
                r = self.residents.setdefault(p.name, Resident(p.name))
                self.planner.schedule(p.code, p.arrived, send_hour=self._send_hour(r))
                lk = assign_locker(self.lockers, r.step_free, self.hot_lockers())
                if lk:
                    lk.parcel = p.code
                    self.locker_of.put(p.code, lk.id)
                self.offline.cache([p.code])
        for lk in self.lockers:                    # free lockers whose parcel was collected
            if lk.parcel:
                p = self.station.parcels.get(lk.parcel)
                if p is None or p.status not in ("pending", "notified"):
                    lk.parcel = None


# ---------------------------------------------------------------------------------------------
# 11. Policy simulator — old 3-day rule vs Version 4, on simulated residents
# ---------------------------------------------------------------------------------------------
import random as _random

OLD_RULE = {"free_days": 3, "redelivery_fee": 8.0}   # assumption: the story gives no amount; change it here

SIM_GROUPS = {   # share of residents, pickup-day distribution, and what is special about the group
    "Day worker": {"share": 0.45, "pickup": [(0, .35), (1, .25), (2, .18), (3, .12), (4, .06), (5, .04)],
                   "sms_fail": 0.02, "concession": False, "extend": 0.3},
    "Night shift": {"share": 0.20, "pickup": [(1, .10), (2, .15), (3, .20), (4, .20), (5, .20), (6, .10), (7, .05)],
                    "sms_fail": 0.02, "concession": False, "extend": 0.6},
    "SMS never arrives": {"share": 0.08, "pickup": [(3, .15), (4, .20), (5, .20), (6, .20), (8, .15), (10, .10)],
                          "sms_fail": 1.0, "concession": False, "extend": 0.0},
    "Low income": {"share": 0.12, "pickup": [(0, .25), (1, .20), (2, .20), (3, .15), (4, .10), (6, .10)],
                   "sms_fail": 0.02, "concession": True, "extend": 0.3},
    "Older / no app": {"share": 0.15, "pickup": [(1, .15), (2, .20), (3, .20), (4, .20), (5, .15), (7, .10)],
                       "sms_fail": 0.0, "concession": False, "extend": 0.2},
}


def _draw(rng: _random.Random, dist: list) -> int:
    x, acc = rng.random(), 0.0
    for value, p in dist:
        acc += p
        if x <= acc:
            return value
    return dist[-1][0]


def simulate_policies(n: int = 1000, seed: int = 7) -> dict:
    """Run n simulated residents through both rules. Same random seed = same answer every time."""
    rng = _random.Random(seed)
    groups = {g: {"n": 0, "old_charged": 0, "old_fees": 0.0, "old_returned": 0,
                  "new_charged": 0, "new_fees": 0.0, "new_returned": 0} for g in SIM_GROUPS}
    names = list(SIM_GROUPS)
    weights = [SIM_GROUPS[g]["share"] for g in names]
    for _ in range(n):
        g = rng.choices(names, weights)[0]
        cfg, row = SIM_GROUPS[g], groups[g]
        day = _draw(rng, cfg["pickup"])
        row["n"] += 1
        if day > OLD_RULE["free_days"]:                       # old: courier takes it back on day 4
            row["old_charged"] += 1
            row["old_fees"] += OLD_RULE["redelivery_fee"]
            row["old_returned"] += 1
        delivered = sum(1 for off, _k in REMINDER_PLAN if off <= day and rng.random() >= cfg["sms_fail"])
        ext = 1 if day > POLICY["free_days"] + POLICY["grace_days"] and rng.random() < cfg["extend"] else 0
        info = pickup_policy(day, delivered, ext, cfg["concession"])
        if info["fee"] > 0:
            row["new_charged"] += 1
            row["new_fees"] += info["fee"]
        if info["stage"] == "return":
            row["new_returned"] += 1
    total = {k: sum(r[k] for r in groups.values()) for k in next(iter(groups.values()))}
    return {"groups": groups, "total": total, "n": n, "seed": seed}


# ---------------------------------------------------------------------------------------------
# 12. Heat-risk map — estimate how hot each locker gets; block the dangerous ones
# ---------------------------------------------------------------------------------------------
SUN_COLUMNS = {7, 8, 9, 10}      # the west end of the row gets the afternoon sun (adjust on site)
HEAT_CAUTION_C = 30.0


def locker_temp(lk: Locker, hour: int, outside_c: float, sensors: dict | None = None, minute: int = 0) -> tuple[float, str]:
    """Estimated air temperature inside one locker, and where the number came from.
    A working sensor wins; otherwise an estimate from the weather, the hour and the sun side."""
    for s in (sensors or {}).values():
        if s.kind == "Temperature" and s.locker == lk.id and sensor_state(s, minute) == "ok" and s.value is not None:
            return float(s.value), "sensor"
    col = int(lk.id[2:])
    if col in SUN_COLUMNS and 13 <= hour <= 18:
        gain = 15.0 if hour in (15, 16) else 12.0
    elif col in SUN_COLUMNS and 10 <= hour < 13:
        gain = 5.0
    else:
        gain = 0.0                                   # shaded side follows the air temperature
    if lk.row == 4:
        gain += 1.5                                  # top row sits under the roof
    return round(outside_c + gain, 1), "estimate"


def heat_level(temp_c: float) -> str:
    return "danger" if temp_c >= HOT_C else ("caution" if temp_c >= HEAT_CAUTION_C else "safe")


def heat_map(lockers: list[Locker], hour: int, outside_c: float, sensors: dict | None = None, minute: int = 0) -> list[dict]:
    out = []
    for lk in lockers:
        t, src = locker_temp(lk, hour, outside_c, sensors, minute)
        out.append({"id": lk.id, "row": lk.row, "temp": t, "source": src, "level": heat_level(t),
                    "parcel": lk.parcel, "status": lk.status})
    return out


# ---------------------------------------------------------------------------------------------
# 13. Public trust board — what residents see from the QR code (aggregates only, no names)
# ---------------------------------------------------------------------------------------------
CHANGES_SINCE_INCIDENT = [
    ("Lockers are for parcels only — live animals refused at intake", "快递柜只放包裹——收件时拒收活体动物"),
    ("Suspected animal or person: 3 people paged at once, emergency call after 3 minutes",
     "疑似柜内有动物或人：同时呼叫3人，3分钟无人响应即报警"),
    ("Hot lockers are blocked on sunny afternoons", "晴天下午过热的柜门自动停用"),
    ("3 free days + 2 grace days + 1 free extension; fee capped at ¥5", "3天免费 + 2天宽限 + 1次免费延期；费用封顶5元"),
    ("No fee unless 2 reminders really reached you", "至少2次提醒送达，才可能收费"),
    ("Disputes answered within 2 days", "申诉2天内答复"),
    ("Pickup without the app: SMS code, paper slip or counter help", "不用App也能取件：短信码、纸条或柜台协助"),
]


def public_board(ops: "CedarOps") -> dict:
    sensors = list(ops.sensors.values())
    open_ev = ops.safety.open_events()
    resolved = [e for e in ops.safety.all() if e.status == "resolved"][-3:]
    ok, done = ops.disputes.within_target()
    hot = ops.hot_lockers()
    fees = [ops.fee_for(p.code) for p in ops.station.pending()]
    return {
        "station": "Offline — counter pickup with code + PIN" if not ops.offline.online else "Open — lockers 24/7",
        "sensors_ok": sum(1 for s in sensors if sensor_state(s, ops.minute) == "ok"),
        "sensors_total": len(sensors),
        "camera": "Working" if not ops.camera_down() else "Under repair — extra checks in place",
        "safety_open": len(open_ev),
        "safety_worst": ("critical" if any(e.severity == "critical" for e in open_ev)
                         else ("warning" if open_ev else "none")),
        "recent_resolved": [e.kind.replace("_", " ") for e in resolved],
        "hot_lockers_blocked": len(hot),
        "fees_charged": round(sum(f["fee"] for f in fees), 2),
        "fees_waived": round(sum(f["raw_fee"] - f["fee"] for f in fees), 2),
        "disputes_on_time": f"{ok}/{done}" if done else "no disputes yet",
        "changes": CHANGES_SINCE_INCIDENT,
        "help": "Counter 08:00–20:00 · Emergency: call the number on the locker sign / 110",
    }


# ---------------------------------------------------------------------------------------------
# 14. "Why was I charged?" — facts for one parcel, behind code + PIN
# ---------------------------------------------------------------------------------------------
def fee_facts(ops: "CedarOps", code: str, pin: str) -> dict | None:
    """Only the parcel's owner (who has the code and the PIN from the SMS/slip) can see these facts.
    No phone number, no locker neighbours, first name only."""
    code, pin = (code or "").strip(), (pin or "").strip()
    p = ops.station.parcels.get(code)
    if p is None or pin != OfflineMode.pin_for(code):
        return None
    info = ops.fee_for(code) if p.status in ("pending", "notified") else None
    used = ops.extensions.get(code, 0) or 0
    d = ops.disputes.open_for(code)
    return {
        "first_name": p.name.split()[0], "code": code, "status": p.status,
        "days_waiting": ops.station.day - p.arrived,
        "stage": info["stage"] if info else p.status, "fee": info["fee"] if info else 0.0,
        "reason": info["reason"] if info else "This parcel is no longer waiting",
        "fee_could_start_after_days": (info["fee_starts_day"] - 1) if info else None,
        "fee_cap": POLICY["fee_cap"],
        "reminders": [{"day_after_arrival": n["day"] - p.arrived, "kind": n["kind"], "channel": n["channel"],
                       "reached_you": n["delivered"]} for n in ops.planner.notices(code)],
        "extension_available": used < POLICY["max_extensions"] and info is not None,
        "dispute_open": d is not None,
    }


def answer_locally(facts: dict, question: str, zh: bool = False) -> str:
    """The no-AI answer: always correct because it only reads the facts."""
    reached = sum(1 for r in facts["reminders"] if r["reached_you"])
    if zh:
        lines = [f"{facts['first_name']}，您的包裹 {facts['code']} 已等待 {facts['days_waiting']} 天。",
                 f"当前费用：¥{facts['fee']:g}（上限 ¥{facts['fee_cap']:g}）。",
                 f"共有 {reached} 次提醒成功送达您。"]
        if facts["fee"] == 0:
            lines.append("目前不收费。")
        if facts["extension_available"]:
            lines.append("您还可以免费延期一次（3天）。")
        lines.append("如有疑问，可在柜台或应用中申诉，申诉期间费用冻结。")
        return "".join(lines)
    lines = [f"Hi {facts['first_name']}, parcel {facts['code']} has waited {facts['days_waiting']} days.",
             f"Current fee: ¥{facts['fee']:g} (the cap is ¥{facts['fee_cap']:g}). Why: {facts['reason']}.",
             f"{reached} reminder(s) reached you."]
    if facts["extension_available"]:
        lines.append("You can still use one free 3-day extension.")
    lines.append("You can dispute any fee at the counter or in the app; the fee is frozen while we look at it.")
    return " ".join(lines)


def fee_question_prompt(facts: dict, question: str, zh: bool) -> str:
    """Grounded prompt for the AI: it may only explain these facts, never change them."""
    return ("You help residents of a parcel station understand their pickup fee. Answer ONLY from the facts below. "
            "Do not invent numbers, dates, promises or exceptions. If the facts do not answer the question, say so "
            "and suggest asking at the counter. Be short and kind. Answer in "
            + ("simplified Chinese" if zh else "English") + ".\n\nFACTS (JSON):\n"
            + json.dumps(facts, ensure_ascii=False) + "\n\nQUESTION: " + question.strip()[:300])


def _set_weather(self, hour: int, outside_c: float) -> None:
    """New weather / time: temperature sensors that work report the estimated locker temperature."""
    self.hour, self.outside_c = int(hour), float(outside_c)
    for s in self.sensors.values():
        if s.kind == "Temperature" and not s.fault and s.locker:
            lk = self.locker(s.locker)
            if lk:
                s.value, _ = locker_temp(lk, self.hour, self.outside_c)   # estimate without the sensor


CedarOps.set_weather = _set_weather


def _hot_lockers(self) -> set:
    """Lockers too hot right now (danger level): no new parcels go in."""
    return {h["id"] for h in heat_map(self.lockers, self.hour, self.outside_c, self.sensors, self.minute)
            if h["level"] == "danger"}


CedarOps.hot_lockers = _hot_lockers
