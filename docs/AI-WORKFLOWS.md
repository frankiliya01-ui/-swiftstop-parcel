# AI workflows · Group 3 SwiftStop Parcel

Two Dify Chatflows are connected to the system through the **AI Copilot** page.

| | Group part | Personal part (Iliya Frank) |
|---|---|---|
| Workflow | Care & Send Copilot | **SwiftStop Shift Planner** |
| DSL file | `dify/parcel.yml` (teacher's) | `dify/swiftstop-shift-planner.yml` (mine) |
| Key | `DIFY_PARCEL_KEY` | `DIFY_PLANNER_KEY` |
| Data it sees | Demo snapshot inside the workflow | **The live station**, sent by the app on every question |
| Job | Draft nudges, compare couriers, plan gifts, calm replies | Plan the desk shift: who to nudge, what to return, who can collect together, what ships today |

## 1. How the app talks to Dify

```
AI Copilot page ──▶ ai_helper.ask() ──▶ POST {DIFY_API_BASE}/chat-messages
                                         Authorization: Bearer app-…
                                         {"query": …, "response_mode": "blocking",
                                          "conversation_id": …, "user": "swiftstop-desk"}
                    ◀── {"answer": …, "conversation_id": …}
```

- The `conversation_id` is kept per workflow, so follow-up questions continue the same conversation.
- With no Dify key, the same prompts go to DeepSeek directly (`/chat/completions`).
- With no key at all, the page shows a clear message and still shows the planner's data-structure
  preview. It never crashes.
- Keys come from `.env`, Codespaces secrets, or are pasted on the page (session only, never saved).

## 2. My workflow: SwiftStop Shift Planner

```
Start ──▶ Shift planner engine (Python code node) ──▶ Shift briefing (LLM) ──▶ Briefing (Answer)
```

### What is new compared with the provided workflow

| | Provided `parcel.yml` | My `swiftstop-shift-planner.yml` |
|---|---|---|
| Input | The question only | The question **plus a live JSON snapshot** of the station |
| Code node | Fixed demo values | Parses the snapshot; falls back to demo data if it is missing or broken |
| Output | Advice and drafts | An **action plan** for the shift + ready-to-send nudges |
| Privacy | — | The app sends names, dorms and slots only, **never phone numbers** |

### The five new functions in the code node

| # | Function | Data structure | Rule |
|---|---|---|---|
| 1 | Nudge plan | **Deque** | Parcels waiting 3+ days `appendleft` (longest wait at the front); others `append`. Parcels already nudged today (from the app's hash table) are skipped. Tone: 5+ days Gentle, 3–4 Cheerful, under 3 Playful. |
| 2 | Return watchlist | **Min-heap** on arrival day | Pop the 3 longest-waiting parcels. |
| 3 | Batch pickups | **Union-find** on dorm groups | Waiting parcels whose dorms are in the same pickup group are bundled: one roommate, one trip. |
| 4 | Courier dispatch | **Queue** | Outbound orders, first booked first sent. |
| 5 | Gift countdown | **Min-heap** on days left | Gifts due within 2 days are flagged SHIP TODAY. |

The LLM is told to use **only** the codes, names, slots and numbers in the engine's plan, so it cannot
invent parcels or times.

### One source of truth

The code node's Python is exactly `planner_core.py`. The same file:

- runs inside Dify, pasted verbatim into the code node,
- runs in the app for the on-page preview and for the DeepSeek fallback,
- is tested by `tests/test_ai.py`. One test checks that the code in the YAML is byte-for-byte
  `planner_core.py` and gives the same result.

## 3. Set up in Dify (Cloud or local Docker)

1. **Settings → Model Provider:** add DeepSeek (or another model) with your own key.
2. **Studio → Create App → Import DSL:** upload `dify/parcel.yml`. Repeat for
   `dify/swiftstop-shift-planner.yml`.
3. Open each app. If the model shows as unresolved, open the LLM node and pick your model.
4. **Publish**, then **API Access → Create API key** (starts with `app-`).
5. Give the app the keys: either paste them in **AI Copilot → Connection settings**, or put them in
   `.env` / Codespaces secrets as `DIFY_PARCEL_KEY` and `DIFY_PLANNER_KEY`.
6. Local Docker Dify: set `DIFY_API_BASE=http://localhost/v1`.

## 4. Demo script (2 minutes)

1. Open **AI Copilot → Shift Planner (my workflow)**. Point at the preview: deque, heap, union-find,
   queue and heap results, computed from the live station.
2. Tap **Plan my shift.** The briefing comes back with nudges in the right tones.
3. Go to **Care & Send**, send a nudge to Leo Xu, then come back and plan again: Leo has disappeared
   from the nudge list, because the planner read the "nudged today" hash table.
4. Switch to **Care & Send Copilot** and tap a suggested question to show the group workflow.

## 5. Tests

`tests/test_ai.py` (28 cases) uses a local fake Dify/DeepSeek server, so no key or tokens are needed:
request format, conversation memory, per-workflow keys, snapshot without phone numbers, error messages
for 400/401/404/500 and unreachable servers, DeepSeek fallback, `.env` loading, every data-structure
rule of the planner, and both DSL files (connected nodes, valid variable references, no keys inside).
