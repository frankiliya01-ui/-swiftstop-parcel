"""v4_pages.py — the Version 4 (Cedar Street) pages. Logic lives in cedar_core.py; this file only draws."""
from __future__ import annotations

import json

import streamlit as st

import ai_helper
import cedar_core as cc
import ui

V4_PAGES = ["V4 · Fair Pickup", "V4 · Disputes", "V4 · Safety Desk", "V4 · Incidents & Offline",
            "V4 · Access & Privacy", "V4 · Trust Metrics"]


def flash(ok: bool, msg: str) -> None:
    st.session_state.g3_flash = (ok, msg)
    st.rerun()


def get_ops(state) -> cc.CedarOps:
    ops = st.session_state.get("g3_v4")
    if ops is None or ops.station is not state:
        ops = cc.CedarOps(state)
        st.session_state.g3_v4 = ops
    ops.sync()
    return ops


def render(page: str, state) -> None:
    ops = get_ops(state)
    {
        "V4 · Fair Pickup": page_fair,
        "V4 · Disputes": page_disputes,
        "V4 · Safety Desk": page_safety,
        "V4 · Incidents & Offline": page_incidents,
        "V4 · Access & Privacy": page_access,
        "V4 · Trust Metrics": page_metrics,
    }[page](ops)


STAGE_TONE = {"free": "🟢 Free", "grace": "🟡 Grace", "extended": "🔵 Extended", "fee": "🟠 Fee", "return": "🔴 Return"}


# ---------------------------------------------------------------------------------------------
def page_fair(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · CEDAR STREET", "Fair pickup: deadlines people can live with",
            "Three free days, two grace days, one free extension, a small capped fee — and no fee unless at least "
            "two reminders actually reached the resident. Night-shift residents get messages when they are awake.",
            ["pickup_policy()", "MinHeap reminders", "HashTable", "Quiet hours"])
    P = cc.POLICY
    ui.table_view(["Days waiting", "Stage", "What happens"], [
        (f"0–{P['free_days']}", "Free", "Collect any time; lockers open 24/7 with the code"),
        (f"{P['free_days'] + 1}–{P['free_days'] + P['grace_days']}", "Grace", "Still free; clear warning; one-tap free extension"),
        (f"+{P['extension_days']}", "Extension", "Once per parcel, no reason needed"),
        ("After that", "Fee", f"¥{P['fee_per_day']:g}/day, capped at ¥{P['fee_cap']:g}; waived for hardship; frozen during a dispute"),
        (f"{P['return_after_days']}+", "Return", "Returned to sender only after a final notice"),
    ])
    rows = ops.fee_rows()
    m = ops.metrics()
    ui.kpis([
        {"label": "Parcels waiting", "value": len(rows), "accent": True},
        {"label": "In grace / extended", "value": sum(r["stage"] in ("grace", "extended") for r in rows)},
        {"label": "Fees charged today (¥)", "value": m["Fees charged (¥)"]},
        {"label": "Fees waived by fairness rules (¥)", "value": m["Fees waived by fairness rules (¥)"]},
    ])
    ui.section("Every waiting parcel, with the reason for its fee", f"Day {ops.station.day}")
    ui.table_view(["Code", "Resident", "Days", "Reminders reached", "Locker", "Stage", "Fee", "Reason"],
                  [(r["code"], r["name"], r["days"], r["notices"], r["locker"] or "counter",
                    STAGE_TONE[r["stage"]], f"¥{r['fee']:g}", r["reason"]) for r in rows])

    if not rows:
        return
    c1, c2 = st.columns([1, 1])
    with c1:
        ui.section("One parcel, explained", "What the resident sees")
        labels = {f"{r['code']} · {r['name']}": r["code"] for r in rows}
        code = labels[st.selectbox("Parcel", list(labels), key="v4_fair_code")]
        p = ops.station.parcels.get(code)
        info = ops.fee_for(code)
        lang = st.radio("Language", ["English", "中文"], horizontal=True, key="v4_fair_lang")
        st.info(explain(p, info, ops, lang == "中文"))
        if st.button("Use the free extension (+3 days)", key="v4_extend", use_container_width=True):
            flash(*ops.extend(code))
        notes = ops.planner.notices(code)
        st.caption(f"Reminder log for {code} (max 1 a day, 4 a parcel):")
        ui.table_view(["Day", "Hour", "Kind", "Channel", "Reached?"],
                      [(n["day"], f"{n['hour']:02d}:00", n["kind"], n["channel"], "yes" if n["delivered"] else "NO")
                       for n in notes] or [("—", "—", "no reminders yet", "—", "—")])
    with c2:
        ui.section("Resident preferences", "Set by the resident or at the counter")
        r = ops.residents[p.name]
        with st.form("v4_prefs"):
            channel = st.selectbox("Reminder channel", cc.CHANNELS, index=cc.CHANNELS.index(r.channel))
            night = st.checkbox("I work night shifts", r.night_shift)
            q1, q2 = st.columns(2)
            qs = q1.number_input("No messages from (hour)", 0, 23, r.quiet_start)
            qe = q2.number_input("…until (hour)", 0, 23, r.quiet_end)
            conc = st.checkbox("Hardship concession (fees waived)", r.concession)
            step = st.checkbox("Needs a step-free (bottom-row) locker", r.step_free)
            low = st.checkbox("Prefers no app: paper slip + help at the counter", r.low_digital)
            if st.form_submit_button("Save preferences", use_container_width=True):
                r.channel, r.night_shift, r.quiet_start, r.quiet_end = channel, night, int(qs), int(qe)
                r.concession, r.step_free, r.low_digital = conc, step, low
                ops.log.add(ops.minute, "Counter", f"Preferences updated for {r.name}")
                flash(True, f"Saved preferences for {r.name}")
        st.caption("Concessions are granted by the building manager on request; no proof of income is stored.")
    ui.section("Latest reminders sent", "The planner never sends twice in a day or during quiet hours")
    ui.table_view(["Day", "Hour", "Resident", "Code", "Kind", "Channel", "Reached?"],
                  [(n["day"], f"{n['hour']:02d}:00", n["name"], n["code"], n["kind"], n["channel"],
                    "yes" if n["delivered"] else "NO") for n in ops.planner.log[-10:][::-1]])


def explain(p, info: dict, ops: cc.CedarOps, zh: bool) -> str:
    start = p.arrived + info["fee_starts_day"]
    if zh:
        stage = {"free": "免费期", "grace": "宽限期（仍然免费）", "extended": "已延期（仍然免费）",
                 "fee": "收费期", "return": "即将退回"}[info["stage"]]
        fee = f"当前费用：¥{info['fee']:g}（上限 ¥{cc.POLICY['fee_cap']:g}）。" if info["stage"] in ("fee", "return") else "目前不收费。"
        return (f"{p.name}，您的包裹 {p.code} 现在处于「{stage}」。从第 {start} 天开始才可能收费。{fee}"
                "如需更多时间，可免费延期一次（3天）。对费用有疑问，可随时在柜台或应用中申诉。")
    fee = (f"Current fee: ¥{info['fee']:g} (never more than ¥{cc.POLICY['fee_cap']:g}). {info['reason']}."
           if info["stage"] in ("fee", "return") else "No fee right now.")
    return (f"Hi {p.name}, parcel {p.code} is in the '{info['stage']}' stage. A fee can only start on day {start}. "
            f"{fee} Need more time? One free 3-day extension is yours. You can dispute any fee at the counter or in the app.")


# ---------------------------------------------------------------------------------------------
def page_disputes(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · DISPUTES", "Fair disputes that protect residents and the attendant",
            "Disputes wait in a first-come queue and get an answer within 2 days. The rules suggest the outcome from "
            "the reminder log, so the attendant is not left to decide alone. A fee is frozen while its dispute is open. "
            "Complaints about staff are reviewed with the evidence, not turned into an automatic suspension.",
            ["Queue (FIFO)", "HashTable", "Evidence from logs"])
    day = ops.station.day
    c1, c2 = st.columns([1, 1.3])
    with c1:
        ui.section("Open a dispute", "At the counter or in the app")
        codes = [f"{p.code} · {p.name}" for p in ops.station.parcels.values()]
        with st.form("v4_dispute"):
            pick = st.selectbox("Parcel", codes)
            kind = st.selectbox("Type", cc.DISPUTE_TYPES)
            note = st.text_area("What happened (short)", "I work nights and never saw a reminder.")
            if st.form_submit_button("Open dispute", type="primary", use_container_width=True):
                code = pick.split(" · ")[0]
                if ops.disputes.open_for(code):
                    flash(False, "This parcel already has an open dispute")
                d = ops.disputes.open(code, pick.split(" · ")[1], kind, note, day)
                ops.log.add(ops.minute, "Counter", f"Dispute {d.id} opened ({kind})")
                flash(True, f"Dispute {d.id} opened. Any fee on {code} is frozen until it is answered.")
        if st.button("Escalate disputes older than 3 days to the platform", use_container_width=True):
            moved = ops.disputes.escalate_overdue(day)
            flash(bool(moved), f"Escalated {len(moved)} dispute(s) with evidence packs" if moved else "Nothing is overdue")
    with c2:
        ui.section("Dispute queue", "First come, first answered")
        ds = ops.disputes.all()
        ui.table_view(["ID", "Code", "Resident", "Type", "Opened", "Status", "Outcome"],
                      [(d.id, d.code, d.resident, d.kind, f"day {d.opened_day}", d.status, d.outcome or "—") for d in ds]
                      or [("—", "—", "—", "—", "—", "no disputes", "—")])
    open_ds = [d for d in ops.disputes.all() if d.status == "open"]
    if not open_ds:
        return
    ui.section("Review the next dispute", "Evidence first, then a decision")
    d = open_ds[0]
    p = ops.station.parcels.get(d.code)
    r = ops.residents.get(d.resident) or cc.Resident(d.resident)
    days = day - p.arrived if p else 0
    delivered = ops.planner.delivered_count(d.code)
    suggestion = ops.disputes.suggest(d, delivered, days, r.concession)
    st.markdown(f"**{d.id}** · {d.kind} · {d.resident} · parcel {d.code} · waited {days} days · "
                f"reminders reached them: **{delivered}** · resident note: “{d.note}”")
    st.success("Suggested by the rules: " + suggestion)
    notes = ops.planner.notices(d.code)
    ui.table_view(["Day", "Kind", "Channel", "Reached?"],
                  [(n["day"], n["kind"], n["channel"], "yes" if n["delivered"] else "NO") for n in notes]
                  or [("—", "no reminders recorded", "—", "—")])
    followed = st.checkbox("The attendant followed the written policy", True, key="v4_followed")
    b1, b2, b3 = st.columns(3)
    for col, outcome in ((b1, "Fee waived"), (b2, "Fee reduced by half"), (b3, "Fee explained and kept")):
        if col.button(outcome, key=f"v4_res_{outcome}", use_container_width=True):
            ops.disputes.resolve(d.id, outcome, day, followed)
            ops.log.add(ops.minute, "Building manager", f"Dispute {d.id}: {outcome}")
            flash(True, f"{d.id} resolved: {outcome}")
    reply = draft_reply(d, suggestion)
    st.text_area("Reply to the resident (edit before sending)", reply, height=110, key="v4_reply")
    if st.button("Polish this reply with the AI Copilot", key="v4_ai_reply"):
        st.session_state.v4_ai_text = polish_with_ai(reply)
    if st.session_state.get("v4_ai_text"):
        st.info(st.session_state.v4_ai_text)
        st.caption("AI only drafts the wording. A person decides the outcome and sends the message.")


def draft_reply(d: cc.Dispute, suggestion: str) -> str:
    return (f"Hello {d.resident.split()[0]}, thank you for telling us about parcel {d.code}. "
            f"We checked our reminder log. {suggestion} "
            "If you work irregular hours, you can choose when we message you and use one free extension per parcel. "
            "Reply to this message if anything is still unclear. — Cedar Street parcel station")


def polish_with_ai(text: str) -> str:
    settings = ai_helper.settings_from_env()
    if ai_helper.pick_provider("copilot", settings) is None:
        return "No AI key connected, so the rule-based draft above is used (no-key fallback kept from Version 3)."
    ok, answer, _cid, used = ai_helper.ask(
        "copilot", "Rewrite this message to a resident so it is warm, short and clear. Keep every fact and "
                   "promise exactly as written; do not add new promises or numbers:\n\n" + text, settings, [], "", None)
    return answer if ok else "The AI is not reachable right now; the rule-based draft above is used."


# ---------------------------------------------------------------------------------------------
def page_safety(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · SAFETY DESK", "Nothing alive goes in a locker — and if it does, we move fast",
            "Prevention at intake, honest sensors (a silent sensor is UNKNOWN, never 'safe'), and a timed escalation "
            "ladder. A sensor can raise an alarm, but only a person who checked on site can close one.",
            ["Sensor health", "Escalation timer", "HashTable events", "intake_check()"])
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Shift clock", f"minute {ops.minute}")
    if t2.button("+1 minute", use_container_width=True):
        flash(True, " · ".join(f"{e} escalated to EMERGENCY" for e in ops.advance(1)) or "1 minute passed")
    if t3.button("+5 minutes", use_container_width=True):
        flash(True, " · ".join(f"{e} escalated to EMERGENCY" for e in ops.advance(5)) or "5 minutes passed")
    t4.metric("Open safety events", len(ops.safety.open_events()))

    ui.section("Scenarios to practise", "Each one follows the written procedure")
    lock_online = ops.offline.online
    s1, s2, s3 = st.columns(3)
    if s1.button("A resident hears crying from L105", use_container_width=True):
        e = ops.safety.report_living_being("L105", ops.minute, "resident report", lock_online)
        ops.log.add(ops.minute, "Resident", "Reported a sound from a locker", "L105")
        flash(False, f"{e.id} CRITICAL: suspected living being in L105. Acknowledge within 3 minutes.")
    if s2.button("Heat AND sound in L206", use_container_width=True):
        ops.sensors["T-L206"].value, ops.sensors["S-L206"].value = 41.0, 1
        e = ops.safety.combine("L206", ops.minute, list(ops.sensors.values()), lock_online)
        flash(False, f"{e.id} CRITICAL: two sensors agree in L206")
    if s3.button("Heat only in L310 (sunny afternoon)", use_container_width=True):
        ops.sensors["T-L310"].value = 37.0
        e = ops.safety.sensor_reading(ops.sensors["T-L310"], ops.minute)
        flash(True, f"{e.id} WARNING: check L310 in person within 15 minutes")

    for e in ops.safety.open_events():
        color = st.error if e.severity == "critical" else st.warning
        color(f"{e.id} · {e.kind.replace('_', ' ')} · locker {e.locker or '—'} · {e.severity.upper()} · {e.status} · "
              f"raised at minute {e.minute}")
        for minute, text in e.timeline:
            st.markdown(f"- minute {minute}: {text}")
        a1, a2 = st.columns([1, 2])
        if e.status == "open" and a1.button("Acknowledge (I am on my way)", key=f"ack_{e.id}", use_container_width=True):
            ops.safety.acknowledge(e.id, "Attendant", ops.minute)
            flash(True, f"{e.id} acknowledged")
        with a2.form(f"close_{e.id}"):
            who = st.text_input("Checked on site by", "Attendant", key=f"who_{e.id}")
            finding = st.text_input("What was found", "Kitten removed, given water, animal welfare called",
                                    key=f"find_{e.id}")
            false_alarm = st.checkbox("False alarm (nothing alive / no danger)", key=f"fa_{e.id}")
            if st.form_submit_button("Close after the on-site check"):
                try:
                    ops.safety.resolve(e.id, ops.minute, who, finding, false_alarm, ops.sensors)
                    if e.locker and ops.locker(e.locker):
                        ops.log.add(ops.minute, who, f"Closed {e.id}: {finding}", e.locker)
                    flash(True, f"{e.id} closed")
                except ValueError as err:
                    flash(False, str(err))

    c1, c2 = st.columns([1.3, 1])
    with c1:
        ui.section("Sensors: what they can and cannot tell us", f"Silent for more than {cc.STALE_AFTER_MIN} min = UNKNOWN")
        rows = []
        for s in ops.sensors.values():
            state = cc.sensor_state(s, ops.minute)
            can, cannot = cc.SENSOR_LIMITS[s.kind]
            rows.append((s.id, s.locker or "site", s.value if s.value is not None else "—",
                         {"ok": "OK", "unknown": "UNKNOWN", "fault": "FAULT"}[state], s.false_alarms, can, cannot))
        ui.table_view(["Sensor", "Where", "Value", "State", "False alarms", "Can detect", "Cannot detect"], rows)
        with st.form("v4_fault"):
            sid = st.selectbox("Simulate a failure", list(ops.sensors))
            broken = st.checkbox("Sensor broken / disabled", True)
            if st.form_submit_button("Apply"):
                ops.sensors[sid].fault = broken
                ops.log.add(ops.minute, "System", f"Sensor {sid} {'FAULT' if broken else 'repaired'}")
                flash(True, f"{sid} is now {'FAULT — shown as unknown risk, not as safe' if broken else 'working'}")
    with c2:
        ui.section("Escalation ladder", "For a suspected animal or person")
        ui.table_view(["Who", "When"], [(who, "at once" if m == 0 else f"if no acknowledgement in {m} min")
                                         for who, m in cc.CONTACTS])
        st.caption("The locker is opened by the first person on site: remote unlock if the network is up, "
                   "otherwise the building manager's master key. Nobody waits for the sender's permission.")
        ui.section("Intake screen", "Prohibited contents")
        with st.form("v4_intake"):
            label = st.text_input("Label / description", "pet carrier — small kitten")
            dec_cols = st.columns(2)
            declared = {cat: dec_cols[i % 2].checkbox(f"Declared: {cat}", False, key=f"dec_{cat}")
                        for i, cat in enumerate(cc.PROHIBITED)}
            if st.form_submit_button("Check before intake"):
                res = cc.intake_check(label, declared)
                st.session_state.v4_intake_res = res
        res = st.session_state.get("v4_intake_res")
        if res:
            (st.success if res["decision"] == "accept" else st.error)(
                f"{res['decision'].upper()}: {res['reason']}" + (f" ({', '.join(res['categories'])})" if res["categories"] else ""))
            st.caption("The station cannot open every parcel. This screen plus the declaration lowers the risk; it is not proof.")


# ---------------------------------------------------------------------------------------------
def page_incidents(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · INCIDENTS & OFFLINE", "Theft, vandalism and outages without chaos",
            "Evidence is preserved in a hash-chained access log, the platform gets an evidence pack, residents get a "
            "notice with no names, and pickup keeps working when the network or camera fails.",
            ["Hash-chained LinkedList", "Offline HashTable", "Sync Queue"])
    if ops.camera_down():
        st.warning("Reduced-security mode: the camera is down. Valuable parcels are kept at the counter, and the "
                   "attendant does a second check before night pickups.")
    if ops.help_mode:
        st.info("Help mode is ON: the counter is locked while the attendant helps a resident. Lockers open only with a valid code.")
    c1, c2 = st.columns(2)
    with c1:
        ui.section("Attendant steps away", "This is how the theft in the story is prevented")
        if st.button("Help mode OFF" if ops.help_mode else "Help mode ON (I am helping someone)", use_container_width=True):
            flash(True, ops.set_help_mode(not ops.help_mode))
        ui.section("Report vandalism", "Locker out of service + evidence")
        with st.form("v4_tamper"):
            lid = st.selectbox("Locker", [lk.id for lk in ops.lockers], index=4)
            what = st.text_input("What happened", "Screen scratched with a key")
            if st.form_submit_button("Report tamper"):
                st.session_state.v4_pack = ops.report_tamper(lid, what)
                st.session_state.v4_notice = "tamper"
        ui.section("Report a missing parcel")
        codes = [p.code for p in ops.station.pending()]
        with st.form("v4_theft"):
            code = st.selectbox("Pickup code", codes or ["—"], key="v4_theft_code")
            if st.form_submit_button("Report theft") and codes:
                st.session_state.v4_pack = ops.report_theft(code)
                st.session_state.v4_notice = "theft"
    with c2:
        ui.section("Network outage", "Pickup keeps working")
        if ops.offline.online:
            if st.button("Simulate network down", use_container_width=True):
                flash(False, ops.go_offline())
        else:
            st.error("OFFLINE — pickups checked against the local code list")
            with st.form("v4_offline"):
                code = st.text_input("Pickup code", key="v4_off_code")
                pin = st.text_input("PIN from the SMS or paper slip", key="v4_off_pin")
                if st.form_submit_button("Open locker (offline)"):
                    flash(*ops.offline_pickup(code, pin))
            if st.button("Network is back — sync", use_container_width=True):
                flushed = ops.go_online()
                flash(True, f"Online again: {len(flushed)} action(s) synced to the platform")
            st.caption(f"Actions waiting to sync: {len(ops.offline.sync_queue)}")
            with st.expander("Printed offline sheet (kept in the attendant's drawer)"):
                ui.table_view(["Code", "Resident", "PIN on their slip"],
                              [(p.code, p.name, cc.OfflineMode.pin_for(p.code)) for p in ops.station.pending()])
    pack = st.session_state.get("v4_pack")
    if pack:
        ui.section("Evidence pack (sent to the platform)", "Only the time window and locker involved")
        st.code(json.dumps(pack, indent=2, ensure_ascii=False)[:3000], language="json")
        kind = st.session_state.get("v4_notice", "tamper")
        n1, n2 = st.columns(2)
        n1.info(cc.community_notice(kind, "en"))
        n2.info(cc.community_notice(kind, "zh"))
    ui.section("Access log", "Every entry is chained to the one before; editing history breaks the chain")
    entries = ops.log.entries.to_list()
    st.caption("Chain check: " + ("valid ✅" if ops.log.verify() else "BROKEN ❌ — the log was edited"))
    ui.table_view(["Minute", "Actor", "Action", "Locker", "Hash"],
                  [(e["minute"], e["actor"], e["action"], e["locker"] or "—", e["hash"]) for e in entries[-12:][::-1]])


# ---------------------------------------------------------------------------------------------
def locker_grid(ops: cc.CedarOps) -> str:
    rows = []
    for r in range(4, 0, -1):
        cells = []
        for lk in [x for x in ops.lockers if x.row == r]:
            if lk.status != "ok":
                bg, txt = "#7f1d1d", "out"
            elif lk.parcel:
                bg, txt = ("#0e7490" if lk.accessible else "#334155"), lk.parcel[-3:]
            else:
                bg, txt = ("#134e4a" if lk.accessible else "#1e293b"), ""
            ring = "border:2px solid #5eead4;" if lk.accessible else "border:1px solid #475569;"
            cells.append(f"<div title='{lk.id}' style='flex:1;min-width:44px;height:44px;margin:2px;border-radius:6px;"
                         f"background:{bg};{ring}color:#e2e8f0;font-size:11px;display:flex;flex-direction:column;"
                         f"align-items:center;justify-content:center'><b>{lk.id}</b>{txt}</div>")
        rows.append(f"<div style='display:flex'>{''.join(cells)}</div>")
    return ("<div style='padding:6px'>" + "".join(rows) +
            "<div style='color:#94a3b8;font-size:12px;margin-top:6px'>Bottom row (teal border) = step-free lockers, "
            "kept for wheelchair and pram users. Red = out of service.</div></div>")


def page_access(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · ACCESS & PRIVACY", "Usable without an app, safe without watching everyone",
            "Step-free lockers are kept for the people who need them, pickup works with a paper slip, and personal "
            "data and footage are limited, time-boxed and logged.",
            ["assign_locker()", "Retention rules", "Reason-logged access"])
    st.markdown(locker_grid(ops), unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        ui.section("App-free and step-free pickup")
        for item in cc.APP_FREE_OPTIONS:
            st.markdown(f"- {item}")
        needs = [r for r in ops.residents.values() if r.step_free or r.low_digital]
        ui.table_view(["Resident", "Needs", "Locker"],
                      [(r.name, ", ".join(x for x, y in (("step-free", r.step_free), ("no app", r.low_digital)) if y),
                        next((ops.locker_of.get(p.code) for p in ops.station.pending() if p.name == r.name), "—"))
                       for r in needs] or [("—", "—", "—")])
    with c2:
        ui.section("Privacy rules")
        for rule in cc.PRIVACY_RULES:
            st.markdown(f"- {rule}")
        ui.section("Request to view camera footage")
        with st.form("v4_footage"):
            role = st.selectbox("Role", ["Attendant", "Building manager", "Platform investigator", "Police"])
            reason = st.text_input("Reason", "")
            if st.form_submit_button("Request access"):
                flash(*cc.view_footage(ops.log, ops.minute, role, reason))


# ---------------------------------------------------------------------------------------------
def page_metrics(ops: cc.CedarOps) -> None:
    ui.hero("VERSION 4 · TRUST METRICS", "Measuring safety and trust, not only throughput",
            "These numbers tell the community, the platform and the attendant whether the station is fair and safe.",
            ["trust_metrics()"])
    m = ops.metrics()
    items = list(m.items())
    ui.kpis([{"label": k, "value": v, "accent": i == 0} for i, (k, v) in enumerate(items[:4])])
    ui.kpis([{"label": k, "value": v} for k, v in items[4:]])
    ui.section("Why these numbers", "What each one protects")
    ui.table_view(["Metric", "Who it protects", "Good looks like"], [
        ("Fees waived by fairness rules", "Shift workers, people on low income", "Fees only when warnings really arrived"),
        ("Max reminders to one parcel", "Everyone (no spam)", f"≤ {cc.POLICY['max_reminders_total']}"),
        ("Disputes answered within 2 days", "Residents and the attendant", "All of them"),
        ("Safety alerts acknowledged", "Animals, people in danger", f"≤ {cc.SafetyDesk.ACK_LIMIT_MIN} minutes"),
        ("Sensors reporting", "Everyone — unknown is not safe", "All sensors OK; faults fixed within a day"),
        ("Open safety events", "Attendant (not left alone with a problem)", "0 at the end of every shift"),
    ])
