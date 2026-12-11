# Architecture note · Group 3 SwiftStop Parcel

## Module map

```
                 ┌──────────────── app.py ────────────────┐
 browser ──────▶ │ main()  →  sidebar radio  →  page_*()  │
 (Streamlit)     │                │                        │
                 │                ▼                        │
                 │         StationState  (session state)   │──▶ ds_core.py
                 │   business rules: add_parcel, serve_…,  │     11 structures
                 │   send_nudge, book_delivery, …          │
                 └────────────────┬────────────────────────┘
                                  ▼
                               ui.py   (cards, tables, structure drawings)
```

| Layer | Where | Rule |
|---|---|---|
| UI | `page_*()` and `care_*()` in `app.py`, helpers in `ui.py` | Reads state, draws it, calls one business method per button |
| Business rules | `StationState` methods in `app.py` | The only code that changes the structures. Returns `(ok, message)` |
| Data structures | `ds_core.py` | Pure Python, no Streamlit, tested by `check.py` and `tests/` |

`get_state()` creates one `StationState` per browser session and keeps it in `st.session_state`, so
data lives in memory and resets on refresh.

## Pages and the structures behind them

| Page | Feature | Structure(s) | Field |
|---|---|---|---|
| Station Overview | Activity log | Singly linked list | `flow` |
| Intake & Shelving | Shelf map, intake | Dynamic array, hash table, trie, BST, min-heap | `shelf`, `parcels`, `name_trie`, `weight_bst`, `overdue_heap` |
| Pickup Queue | Line, pickup, undo, proxy pickup | Circular queue, stack, union-find | `pick_queue`, `undo`, `dorm_groups` |
| Reminders | Urgent first, return oldest | Deque, min-heap | `remind_deque`, `overdue_heap` |
| Care & Send · Nudge | One nudge per parcel per day | Hash table | `nudged` |
| Care & Send · Send | Orders wait for a courier, FIFO | Circular queue | `send_queue` |
| Care & Send · Gifts | Earliest arrival ships first | Min-heap | `gift_heap` |
| Search | By code / name prefix / weight range | Hash table, trie, BST | `parcels`, `name_trie`, `weight_bst` |
| Delivery Route | Shortest route, road closures | Graph (Dijkstra, components) | `route_graph`, `closed_roads` |
| Pickup Groups | Who can collect for whom | Union-find | `dorm_groups` |
| AI Copilot | Dify / DeepSeek chat; Shift Planner reads a live snapshot | Deque, min-heap, union-find, queue (in `planner_core.py`) | `snapshot()` |

## One action traced: "Book this delivery"

1. **Widget:** `care_send()` shows a form. On submit it calls
   `state.book_delivery(sender, recipient, phone, address, service, weight)`.
2. **Rules:** `book_delivery` checks required fields, a 7–15 digit phone, the service and the 0.2–30 kg
   weight. If anything fails it returns `(False, message)` and nothing changes.
3. **State:** on success it builds an order (`OUT-001`), masks the phone, and calls
   `send_queue.enqueue(order)` — O(1) amortised, and the circular array doubles when full.
   It also appends a line to the `flow` linked list.
4. **Output:** `flash()` stores the message and reruns the script. The page reads
   `send_queue.to_list()` and draws the "Waiting for a courier" table. "Assign courier" calls
   `dispatch_next_order()`, which dequeues the oldest order (first booked, first sent).

## Why these structures for the new features

- **Nudges · hash table.** The only question is "when did this pickup code last get a nudge?" A hash
  table answers it in O(1) average. A list would need a scan per click.
- **Outbound orders · queue.** Couriers should take orders in the order they were booked. A circular
  queue gives O(1) enqueue and dequeue with no shifting.
- **Proxy pickup · union-find.** "May this roommate collect for that student?" is exactly "are the two
  dorms in the same set?" `connected()` answers it in almost O(1) thanks to path compression, and the
  groups already exist, so no extra data is needed.
- **Holiday gifts · min-heap.** The station only ever needs the gift with the earliest arrival date.
  A heap gives O(log n) insert and O(1) peek without re-sorting every booking.

## Known limits

In-memory state, single user, no database, no authentication, simulated sending. See `../README.md`.
