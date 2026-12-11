# Test report · Group 3 SwiftStop Parcel

Standards come from `GROUP-LEADER-GUIDE.md` section 4. Automated results below were produced on
Python 3.13 with `python check.py --en` and `pytest -q`.

## Automated results

```
$ python check.py --en
11/11 passed

$ pytest -q
...................................................................................  [100%]
83 passed
```

| File | Cases | Covers |
|---|---|---|
| `test_ds_core.py` | 6 | Core operations of all 11 structures |
| `test_boundaries.py` | 9 | Empty pops, bad index, queue wrap-around, duplicate keys, equal heap priorities, BST range edges, unreachable graph nodes, duplicate unions |
| `test_station.py` | 11 | Shelf full, duplicate pickup, unknown code, undo round trip, undo after slot reused, urgent reminder first, return longest-waiting (regression), returned parcel not picked up (regression), same-name recipients, road closure splits campus, road closure reroutes |
| `test_ai.py` | 28 | Dify/DeepSeek request format, conversation memory, per-workflow keys, live snapshot without phone numbers, error messages (400/401/404/500, unreachable), fallback order, `.env` loading, all five Shift Planner rules, both DSL files |
| `test_proxy.py` | 12 | Same dorm allowed, same group allowed, other group refused, allowed after merging groups, unknown code, collected parcel, empty name, owner, unknown dorm, owner already in queue, repeated click, undo |
| `test_care.py` | 17 | Nudge sent and remembered, repeated nudge refused, nudge next day allowed, unknown/picked parcel, unknown tone, price rule, FIFO dispatch, empty dispatch, 4 invalid phones, missing fields, bad weight, phone masking, queue growth, gifts ship earliest first, date limits (past/today/365/366), missing recipient/address |

Against the starter code from the advanced package, the station tests fail exactly where the starter
was wrong (5 failures: two bugs, same-name search, two road-closure tests) and all pass on this version.

## Functional acceptance

| Check | Result |
|---|---|
| Every sidebar page loads with no exception (11 pages, empty and with data) | ☑ checked in a headless page run |
| Every button, form, selectbox, slider and tab has a visible effect | ☐ manual check in browser |
| New records appear in the right table (orders, gifts, messages, log) | ☑ |
| Invalid input gives a clear message, not a crash | ☑ (see edge cases in `FEATURES.md`) |
| Refresh resets data predictably | ☑ in-memory session state |

## Data-structure correctness

| Check | Result |
|---|---|
| Structure fits the feature (hash table / queue / min-heap) | ☑ reasons in `ARCHITECTURE.md` |
| Insert, search, update, delete correct | ☑ `test_ds_core.py`, `test_boundaries.py` |
| Boundaries: empty, duplicate, maximum size, missing item, invalid number, repeated click | ☑ all six covered in `test_care.py` and `test_station.py` |
| Complexity claims match the implementation | ☑ O(1) hash/queue, O(log n) heap |

## Regression

| Check | Result |
|---|---|
| All pages still open after the new features | ☑ |
| Existing features still work (26 earlier tests still pass) | ☑ |
| No new exception in the terminal | ☐ confirm during the live run |

## Feasibility (clean laptop)

| Question | Result |
|---|---|
| Starts within 60 s after install? | ☐ |
| Browser opens at http://127.0.0.1:8501/? | ☐ |
| Works without the cloud? | ☐ |
| Python version and packages documented? | ☑ Python 3.10+, `streamlit>=1.36,<2.0` |
| A teammate can repeat setup from the README alone? | ☐ |

Tester: __________  Machine: __________  Date: __________

## Release gate

- [ ] Functional, data-structure, regression and usability checks pass
- [ ] A teammate deployed from the package on a clean laptop
- [ ] README commands are copy-paste correct
- [ ] Known limitations are in the final demo notes

Leader sign-off: __________  Date: __________
