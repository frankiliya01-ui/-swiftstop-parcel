# Group 3 · SwiftStop Parcel (advanced)

Team lead: Iliya Frank · Members: see `docs/FEATURES.md`

A campus parcel station that does intake and shelving, the pickup line, reminders, care messages, outbound
delivery, holiday gifts, search, delivery routes and dorm pickup groups. Every feature is backed by one of
the 11 course data structures.

## Version 4 · The Locker on Cedar Street (Story 3)

Version 4 adds a fair pickup policy, disputes, a safety desk (prohibited contents, sensors, emergency
procedure), theft/vandalism/outage handling, accessibility and privacy rules, and trust metrics. The ten new
pages start with **"V4 ·"** in the menu. Open the app link with `?board=1` for the residents' public board. Read `docs/V4-CEDAR-STREET.md` (design),
`docs/V4-BASELINE-DELTA.md` (what was kept/changed), `docs/V4-TEST-REPORT.md` and `docs/V4-DEMO-SCRIPT.md`.

## Run it

From the package root (`structlab-groups-advanced/`):

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python run.py 3
```

Or double-click `START-windows.bat` / `START-mac.command` and choose **3**. Open <http://127.0.0.1:8501/>.

Run only this project:

```bash
cd group3-parcel
python -m streamlit run app.py
```

No laptop? GitHub Codespaces works in a browser, even on an iPad:

```bash
pip install -r requirements.txt
python3 -m streamlit run app.py --server.enableCORS false --server.enableXsrfProtection false
```

If `pip install` is slow in China, add `-i https://pypi.tuna.tsinghua.edu.cn/simple`.

## Check it

```bash
cd group3-parcel
python check.py --en      # 11/11 data structures pass
pip install pytest
pytest -q                 # 83 passed
```

## Files

```
group3-parcel/
├── app.py            # pages + StationState (all business rules)
├── ds_core.py        # the 11 data structures (shared, unchanged)
├── ui.py             # cards, tables and structure drawings
├── check.py          # 11-line self-check of the structures
├── requirements.txt
├── .streamlit/config.toml
├── ai_helper.py      # connects the AI Copilot page to Dify / DeepSeek
├── planner_core.py   # my Shift Planner engine (also the Dify code node)
├── dify/
│   ├── parcel.yml                    # teacher's workflow (group part)
│   └── swiftstop-shift-planner.yml   # my workflow (personal part)
├── .env.example      # key template; copy to .env, never commit
├── tests/            # 83 pytest cases
└── docs/
    ├── AI-WORKFLOWS.md   # both Dify workflows, setup, demo script
    ├── ARCHITECTURE.md   # module map, data flow, one traced action
    ├── FEATURES.md       # feature ownership + design notes
    ├── TEST-REPORT.md    # standards, checklist and results
    └── USABILITY.md      # observation sheet for 3 testers
```

## What changed from the starter

| Change | Why |
|---|---|
| Fixed: notified parcels were never in the overdue heap | Leo Xu (8 days) was never returned by "Return longest-waiting parcel" |
| Fixed: a parcel returned while its owner was in line could still be picked up | `serve_pickup()` now serves only parcels still waiting |
| Fixed: a design note on Pickup Groups had a Chinese title | English UI rule; restored `ui.note()` default to "Design note" |
| New: close / reopen roads | Delivery Route shows rerouting and the campus splitting into components |
| New: same-name recipients | The trie keeps a list of codes per name, so every parcel is found |
| Rebuilt: Care & Send on data structures | Nudges use a hash table (one per parcel per day), orders use a queue with "assign courier", gifts use a min-heap by arrival date |
| New: proxy pickup | A roommate or floor neighbour can collect a parcel; union-find checks they are in the same pickup group |
| New: AI Copilot page | Connects the teacher's Dify workflow `parcel.yml` (group part) and my own workflow `swiftstop-shift-planner.yml` (personal part); see `docs/AI-WORKFLOWS.md` |
| Tests: 0 → 83 | Every business rule and boundary case above is checked |

## AI Copilot setup

1. Import `dify/parcel.yml` and `dify/swiftstop-shift-planner.yml` in Dify (**Studio → Create App →
   Import DSL**), select your model in each LLM node, **Publish**, and create an **API key** for each.
2. Copy `.env.example` to `.env` and fill in `DIFY_PARCEL_KEY` and `DIFY_PLANNER_KEY`, or paste the keys
   in **AI Copilot → Connection settings**. A DeepSeek key works too, as a fallback.
3. Open **AI Copilot**. Without any key the page still opens and shows the planner's data-structure
   preview.

## Known limitations

- All data is in memory and resets on refresh. Single user, no login, no database.
- Prices are demo estimates. No courier or message is really sent.
- Gift dates use the real calendar; the rest of the station uses a simulated day counter.
- Undo is refused if the parcel's slot was reused; the undo record is then discarded.
- The weight BST is never pruned, so collected parcels still appear in weight search (their status is shown).
- Union-find can merge pickup groups but not split them.
- The AI answers are drafts. The Care & Send Copilot uses demo data inside its workflow; only the Shift
  Planner reads the live station.
