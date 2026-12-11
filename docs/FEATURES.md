# Feature ownership · Group 3 SwiftStop Parcel

Leader: **Iliya Frank** — keeps the integration branch, reviews every pull request, signs off the release.

| Feature | Owner | Reviewer (outside Group 3) | Status |
|---|---|---|---|
| A · Gentle / playful / cheerful pickup nudges | [Name] | [Name, Group __] | Built, 5 tests pass |
| B · Same-city send | [Name] | [Name, Group __] | Built, 9 tests pass |
| B · Holiday gift scheduling | [Name] | [Name, Group __] | Built, 3 tests pass |
| Road closures (Delivery Route) | [Name] | [Name, Group __] | Built, 2 tests pass |
| Same-name recipient search | [Name] | [Name, Group __] | Built, 1 test passes |
| Proxy pickup | [Name] | [Name, Group __] | Built, 12 tests pass |
| AI Copilot page + teacher's workflow (group) | Iliya Frank | [Name, Group __] | Built, 28 AI tests pass |
| Shift Planner workflow (personal) | Iliya Frank | [Name, Group __] | Built, DSL + engine tested |
| Bug fixes + regression tests | Iliya Frank | [Name, Group __] | Done, 2 regression tests |

Every owner hands in: this design note (filled in), a working increment, the test checklist in
`TEST-REPORT.md`, a screenshot of the feature, and a check that all pages still open.

## Design notes

### A · Pickup nudges

| | |
|---|---|
| Input | A waiting parcel, a tone (Gentle / Playful / Cheerful), a channel (App notification / SMS) |
| Output | A message preview, then "sent" with the message added to "Sent messages" |
| State change | `nudged[code] = today`; history list; one line in the activity log |
| Structure | Hash table `nudged`: pickup code → day of last nudge, O(1) average lookup |
| Edge cases | Parcel already picked up or unknown → refused · same parcel twice on one day → refused ("keeps it friendly") · next day → allowed · unknown tone → refused |

### B · Same-city send

| | |
|---|---|
| Input | Sender, recipient, phone, address, service, weight |
| Output | Order `OUT-001` in "Waiting for a courier"; "Assign courier" moves the oldest to "On the way" |
| State change | `send_queue.enqueue(order)`; `dispatch_next_order()` dequeues into `dispatched` |
| Structure | Circular queue: FIFO, O(1) both ends, grows when full |
| Price rule | ¥12 same-city, ¥8 otherwise, plus ¥1.5 per kg over 5 kg (demo estimate) |
| Edge cases | Empty name or address → refused · phone not 7–15 digits or contains letters → refused · weight outside 0.2–30 kg → refused · assign with empty queue → refused · more than 8 orders → queue grows · phone shown masked (138****1234) |

### B · Holiday gift scheduling

| | |
|---|---|
| Input | Occasion, bundle, recipient, address, arrival date, note |
| Output | Gift `GIFT-001` in "Scheduled", "Next to ship" banner, "Ship" moves it to "Shipped" |
| State change | `gift_heap.push(date, gift)`; `ship_next_gift()` pops the earliest |
| Structure | Min-heap keyed by arrival date: O(log n) push/pop, O(1) peek |
| Edge cases | Date in the past → refused · today → allowed · more than 365 days ahead → refused · empty recipient or address → refused · empty note → "—" · ship with nothing scheduled → refused |

### Proxy pickup

| | |
|---|---|
| Input | A waiting parcel, the collector's name, the collector's dorm |
| Output | Parcel handed over and its slot released, or a clear refusal |
| State change | Parcel marked picked; slot freed; one undo step pushed; log line "X collected … for Y" |
| Structure | Union-find `dorm_groups`: `connected(collector_dorm, owner_dorm)` in almost O(1) |
| Edge cases | Collector from another group → refused (merge on Pickup Groups first) · owner using proxy → refused, use the queue · owner already in the queue → refused · empty name, unknown dorm, unknown or collected parcel → refused · repeated click → refused · proxy pickup can be undone |

## Shift Planner add-ons (personal part, Dec 4)

- **Send these nudges** (AI Copilot → Shift Planner): one tap sends every nudge the planner listed, each in its planned tone (Gentle / Cheerful / Playful), through Care & Send. The hash table blocks a second nudge to the same parcel on the same day.
- **Courier trip on the campus map**: every courier order now has a campus drop point. The planner builds one trip from the Station with Dijkstra, always driving to the nearest remaining drop point next, and highlights it on the campus graph with the total minutes. Closed roads (Delivery Route page) are avoided, and any drop point they cut off is reported.
- **Campus Map** (new page): a real street / satellite map of the Xiaoheshan campus. Pins show the station, each dorm's waiting parcels (green < 3 days, orange 3–4, red 5+), courier drop-offs, the numbered courier trip in teal and closed roads in red. Pins can be dragged to the exact building; the popup shows the new position.
