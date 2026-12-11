# Version 4 · Baseline delta

```text
Base version used:      Version 3 (Dify AI) — our Group 3 release, which already contained
                        Version 1 (basic) and Version 2 (advanced: Care & Send, proxy pickup,
                        road closures, campus map, shift planner).

Files/modules kept:     ds_core.py (all 11 data structures, unchanged)
                        app.py StationState and every Version 1–3 page
                        ai_helper.py, planner_core.py, dify/*.yml (AI Copilot + no-key fallback)
                        campus_map.py, ui.py, check.py, requirements.txt
                        all 95 regression tests

Files/modules changed:  app.py — 5 small edits: import v4_pages; 10 "V4 ·" pages added to the menu; ?board=1 opens the public board;
                        the "Advance one day" button also runs Version 4 reminders and dispute
                        timers; a "missing" parcel status for theft.
                        README.md — Version 4 section. requirements.txt — segno (QR code, optional).

Files/modules added:    cedar_core.py      policy, reminders, disputes, safety, evidence, offline,
                                           accessibility, privacy, trust metrics, CedarOps
                        v4_pages.py        the 10 Version 4 screens + public board view
                        v4_interfaces.py   interfaces + simulated hardware/services
                        tests/test_v4_cedar.py (53 tests)
                        docs/V4-CEDAR-STREET.md, docs/V4-BASELINE-DELTA.md,
                        docs/V4-TEST-REPORT.md, docs/V4-DEMO-SCRIPT.md

Files/modules removed:  None deleted. One behaviour retired for Story 3: the Version 1 "return the
                        oldest parcel after 3 days" button still exists for the campus desk, but the
                        Cedar Street policy holds parcels for 14 days and returns them only after a
                        final notice (pickup_policy stage "return").

Why:                    The story's harm came from a fixed 3-day rule, no dispute path, no safety
                        procedure and a digital-only design — not from the data structures. So we
                        kept the working core and added a policy/safety layer beside it
                        (composition: CedarOps wraps StationState) instead of rewriting it.

Starter code:           The brief's Parcel, Locker, SafetyEvent and pickup_policy appear in
                        app.Parcel and cedar_core.Locker / SafetyEvent / pickup_policy.

Regression evidence:    python3 -m pytest -q  →  148 passed (95 from Versions 1–3, 53 new)
                        python3 check.py      →  self-check passed
```
