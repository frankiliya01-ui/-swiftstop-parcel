# Version 4 · The Locker on Cedar Street

Group 3 · SwiftStop Parcel. Version 4 is built on our Version 3 (Dify AI) release. It adds a policy, safety
and operations layer for Story 3, and keeps every earlier feature working.

## 1. Problem frame

One rule, "collect within 3 days or pay a redelivery fee", hurt everyone in the story:

| Who | What went wrong | Root cause in the old system |
|---|---|---|
| Night-shift tenant | Fee on day 5 she could not afford | Deadline fixed for day workers; warning was a sign nobody reads |
| Attendant | Lost 2 days' pay after following the rule | No dispute process; the platform punished the station by default |
| Residents | Parcel stolen while the attendant helped someone | The counter stayed open when she stepped away |
| Kitten | Left in a hot locker | No intake rule, no sensor, no procedure, nobody to call |
| Older residents, parents | Cannot use the app, cannot reach lockers | Digital-only, no step-free plan |
| Station | Screen vandalised, camera broken since spring | No tamper response, no sensor health check |

**Goal:** fair to people who are late, firm about safety, resilient to theft, vandalism and outages, and
humane to animals and staff.

**Not in scope:** opening and inspecting every parcel (impossible), replacing the platform's own systems,
real hardware (simulated behind interfaces, see `v4_interfaces.py`).

## 2. What Version 4 adds

| Area | Where in the code | Data structure |
|---|---|---|
| Fair pickup and fee policy | `cedar_core.pickup_policy()` | — (pure function) |
| Reminders without spam | `cedar_core.ReminderPlanner` | Min-heap (schedule), hash table (log) |
| Disputes | `cedar_core.DisputeDesk` | Queue (FIFO), hash table |
| Prohibited contents | `cedar_core.intake_check()` | Keyword table |
| Sensors and safety escalation | `Sensor`, `sensor_state()`, `SafetyDesk` | Hash table of events |
| Theft, vandalism, evidence | `AccessLog`, `evidence_pack()`, `community_notice()` | Linked list with a hash chain |
| Outage mode | `OfflineMode` | Hash table (local codes), queue (sync) |
| Accessibility | `Locker`, `assign_locker()`, `APP_FREE_OPTIONS` | Sorted allocation |
| Privacy | `PRIVACY_RULES`, `view_footage()` | Access log |
| Trust metrics | `trust_metrics()` | — |
| Everything joined to the station | `cedar_core.CedarOps` | Composition (no rewrite of Version 3) |
| Screens | `v4_pages.py`: 10 new pages + a public board view | — |
| Policy simulator, heat map, public board, fee helper | `simulate_policies()`, `heat_map()`, `public_board()`, `fee_facts()` | Seeded random, grid, aggregates |
| Hardware and outside services | `v4_interfaces.py` | Protocols + simulated classes |

## 3. Requirements and acceptance tests

Each requirement has at least one automated test in `tests/test_v4_cedar.py`.

| # | Requirement | Acceptance test |
|---|---|---|
| R1 | Days 0–3 free, days 4–5 grace (free), fee only after that | `test_free_then_grace_then_capped_fee` |
| R2 | The story's tenant (day 5) pays nothing | `test_night_shift_worker_on_day_five_pays_nothing` |
| R3 | Fee capped at ¥5 | `test_free_then_grace_then_capped_fee` |
| R4 | No fee unless at least 2 reminders reached the resident | `test_no_fair_warning_no_fee`, `test_failed_sms_resident_is_not_charged` |
| R5 | One free 3-day extension a parcel | `test_extension_moves_the_fee_start`, `test_extension_only_once` |
| R6 | Hardship waiver; fee frozen while disputed | `test_hardship_and_open_dispute_waive_or_freeze_the_fee` |
| R7 | Max 1 reminder a day and 4 a parcel; quiet hours respected | `test_max_one_reminder_a_day_and_four_a_parcel`, `test_quiet_hours_are_respected_for_night_shift` |
| R8 | Paper slips for residents who do not use the app | `test_low_digital_resident_gets_paper_slips` |
| R9 | Disputes answered in order; unanswered after 3 days go to the platform | `test_dispute_freezes_fee_and_is_answered_in_order`, `test_unanswered_dispute_goes_to_platform_with_evidence` |
| R10 | Complaints about staff are reviewed, not auto-punished | `test_staff_complaint_is_reviewed_not_auto_punished` |
| R11 | Declared live animals / hazards refused; suspicious labels held and checked | `test_intake_screen`, `test_declared_animal_is_refused_and_hazard_refused` |
| R12 | A silent sensor is UNKNOWN, never safe | `test_silent_sensor_is_unknown_not_safe` |
| R13 | Suspected living being = critical at once; emergency call after 3 min without acknowledgement | `test_no_acknowledgement_in_three_minutes_calls_emergency` |
| R14 | Remote unlock, or master key when offline | `test_heat_and_sound_together_are_critical`, `test_report_without_network_sends_master_key` |
| R15 | Only a person on site can close an alarm; false alarms counted, sensor stays on | `test_only_a_person_can_close_an_alarm`, `test_false_alarm_is_counted_but_sensor_stays_on` |
| R16 | Pickup works offline with code + PIN; actions sync later | `test_offline_pickup_with_code_and_pin_then_sync` |
| R17 | Tamper: locker out of service, evidence preserved, tamper-evident log | `test_tamper_report_takes_locker_out_and_preserves_evidence`, `test_access_log_is_tamper_evident` |
| R18 | Theft with camera down still has evidence; stolen parcel gets no fees | `test_theft_with_camera_down_relies_on_log_and_stops_reminders` |
| R19 | Counter locks when the attendant steps away | `test_help_mode_locks_the_counter` |
| R20 | Step-free lockers kept for people who need them | `test_step_free_resident_gets_bottom_row_and_others_keep_it_free` |
| R21 | Footage viewing needs a role and reason, and is logged; notices name nobody | `test_footage_needs_role_and_reason_and_is_logged`, `test_community_notice_has_no_names` |
| R22 | Earlier features still work | 95 regression tests from Versions 1–3 |
| R23 | The policy is measurably fairer than the old rule | `test_simulator_is_repeatable_and_v4_charges_far_fewer_people` |
| R24 | Hot lockers take no new parcels; a working sensor beats the estimate | `test_heat_map_blocks_sunny_lockers_in_the_afternoon_only`, `test_new_parcels_avoid_hot_lockers` |
| R25 | The public board shows no personal data | `test_public_board_has_no_personal_data` |
| R26 | Fee facts need code + PIN; AI answers only from facts | `test_fee_facts_need_the_right_pin_and_hide_the_phone`, `test_ai_prompt_is_grounded_on_the_facts` |

## 4. Pickup, fee and grace policy (Question 1)

| Days waiting | Stage | What happens |
|---|---|---|
| 0–3 | Free | Lockers open 24/7 with the code, so night workers can collect at any hour |
| 4–5 | Grace | Still free; a clear warning with the exact date a fee could start |
| +3 | Extension | Once a parcel, self-service, no reason needed |
| After that | Fee | ¥1 a day, **capped at ¥5** |
| 14+ | Return | Only after a final notice |

Three fairness rules sit on top: **no fair warning, no fee** (at least 2 reminders must have reached the
resident); **hardship waiver** (granted by the building manager, no proof of income stored); and **fee frozen
during a dispute**. The station holds the parcel instead of the courier taking it away on day 4, so no
redelivery fee is created in the first place.

## 5. Reminders without spam (Question 2)

- A plan of 4 messages: arrival, day 2, day 4 (grace, with the extension offer), day 6 (final, with the cap).
- Max 1 a day and 4 a parcel. The planner is a min-heap ordered by send time.
- Residents choose the channel (app, SMS, paper slip, attendant call) and their own quiet hours. Night-shift
  residents get messages in the late afternoon.
- Every reminder records whether it was **delivered**. That record is what the fee rule and disputes use.
- Education happens at the moments that matter: the arrival message, the sign by the lockers (EN/中文), and the
  "lockers are for parcels only" notice.

## 6. Prohibited contents and the emergency procedure (Question 3)

**Prevention.** Couriers and customers declare contents (live animals, hazardous, perishable, sharp). Declared
live animals and hazards are refused. If the label only *suggests* a prohibited item ("kitten", "宠物"), the
parcel is held at the counter and the attendant asks the courier or sender first, because it may be a false
alarm ("pet supplies"). The station cannot open every parcel, so this lowers the risk but does not prove anything.

**Response to a suspected animal or person in a locker** (`SafetyDesk.report_living_being`):

| Minute | Action |
|---|---|
| 0 | CRITICAL. Attendant, on-call manager and building manager paged **at the same time** |
| 0 | Locker unlocked remotely; first person on site opens it. If the network is down, the building manager brings the master key |
| 0 | Sender/resident contacted. **Nobody waits for permission to open** |
| 3 | If nobody has acknowledged, animal welfare / 110 or 119 is called automatically |
| Close | Only a person who checked on site can close the event, writing what they found |

## 7. Sensors: useful, misleading, and monitored (Question 4)

| Sensor | Can detect | Cannot detect |
|---|---|---|
| Temperature | Air temperature in one locker | Whether anything is alive. A normal reading does **not** mean an animal is safe |
| Sound | Crying or scratching | Quiet animals; it also hears traffic and phones (false alarms) |
| Door | Open, closed or forced | What is inside |
| Camera | Who stands at the lockers | Inside lockers; fails in the dark or when covered |
| Light | Whether the site is lit | People or parcels |
| Network | Whether lockers can reach the platform | Anything else |

Rules that stop false confidence:

1. A sensor that has not reported for 10 minutes shows **UNKNOWN**, never "safe".
2. One sensor alone raises a **warning** with an on-site check within 15 minutes. Heat **and** sound in the same
   locker raise a **critical** event.
3. A sensor can open an alarm but cannot close one.
4. False alarms are counted. The sensor stays on, and maintenance checks it after 3 false alarms.
5. Camera down = reduced-security mode: valuable parcels stay at the counter, with a second check before night pickups.

## 8. Vandalism, theft and outages (Question 5)

- **Vandalism:** the locker is taken out of service, its parcel moves to the counter, and an evidence pack is
  made. The pack contains only the time window and locker involved, plus a footage hold if the camera worked.
- **Theft:** the parcel is marked missing (no reminders or fees), its locker is frozen, the resident is told,
  and a platform claim is filed with the evidence pack.
- **Access log:** each entry includes the hash of the entry before it, so editing history is detectable
  (`AccessLog.verify()`).
- **Help mode:** when the attendant steps away to help someone (the moment the story's theft happened), the
  counter locks and lockers open only with a valid code.
- **Network outage:** pickups are checked against a local table of code + PIN hashes. The PIN is on the SMS or
  paper slip, and the attendant keeps a printed sheet. Actions wait in a queue and sync when the network returns.
- **Community communication:** prepared notices in English and Chinese that never name or show a person.

## 9. Accessibility plan

- The bottom row of 10 lockers is step-free. Residents who need it get those first, and everyone else is placed
  in the upper rows first, so the bottom row stays free for the people who need it.
- A clear 1.5 m space in front of the lockers for wheelchairs and prams.
- App-free pickup: a code by SMS or on a paper slip, or counter pickup with code + ID during help hours.
- Proxy pickup by a neighbour in the same building group (Version 3 feature, kept).
- Large-print bilingual signs; a voice-call reminder for residents who ask.

## 10. Privacy and evidence plan

- Phone numbers are masked everywhere and never sent to the AI workflow.
- Camera footage is deleted after 30 days unless an incident puts a hold on one clip.
- Only the building manager, a platform investigator or the police can view footage, with a written reason.
  Every view is logged.
- Community notices name nobody. Dispute records keep only the code, the reason and the outcome.
- Sensors measure lockers, not people: no speech recording, no cameras inside lockers.

## 11. Measuring safety and trust (Question 6)

The **Trust Metrics** page reports:

- fees charged vs fees waived by the fairness rules;
- the most reminders sent to any one parcel;
- disputes answered within 2 days, and how many are open;
- the average minutes to acknowledge a safety alert;
- open safety events;
- sensors reporting vs unknown or faulty.

Throughput (parcels per day) is still on the Station Overview, but it is no longer the only number.

## 12. Standout features

| Feature | Page | What it proves |
|---|---|---|
| **Policy simulator** | V4 · Policy Simulator | 1,000 simulated residents (day workers, night shift, SMS never arrives, low income, older/no app) go through the old 3-day rule and Version 4. With seed 7: the old rule charges **288 people ¥2,304**; Version 4 charges **25 people ¥36**, and nobody whose SMS failed or who has a hardship waiver pays. Same seed gives the same result, so the numbers can be checked. |
| **Heat-risk map** | V4 · Heat Map | Each locker's temperature is estimated from the weather, the hour and the sun side (a working sensor's reading wins). Lockers at 35°C or more are blocked for new parcels, and parcels already inside are flagged to move. It protects parcels; it is never a reason to think a locker is safe for a living being. |
| **Public trust board** | V4 · Public Board, or the app link with `?board=1` | What residents see from a QR code on the station sign: safety status, sensors, hot lockers blocked, fees charged vs waived, disputes on time, and what changed since the incident, in English or 中文. Aggregates only, no names (tested). |
| **"Why was I charged?" helper** | V4 · Ask About My Fee | A resident enters the pickup code + PIN and asks in English or 中文. The answer is built from the real fee facts. With an AI key, the Copilot rewrites it in friendly words, but its prompt allows **only** those facts, so it cannot invent numbers or promise refunds. Without a key, the rule-based answer is shown. |

## 13. Where AI is used (and where it is not)

The AI Copilot only **drafts wording**: polishing a dispute reply, and explaining a fee to a resident from grounded facts. The rules decide fees and
outcomes, and a person sends the message. With no key, the rule-based draft is used (the Version 3 no-key
fallback is kept). AI never decides safety actions.

## 14. How to run Version 4

Same as before:

```bash
pip install -r requirements.txt
python3 -m streamlit run app.py
python3 -m pytest -q        # 148 tests
```

The ten Version 4 pages are at the top of the menu (they start with "V4 ·").
