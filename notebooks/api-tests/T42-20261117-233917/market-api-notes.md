# T42 sandbox API verification and usage notes

**19/19 distinct method-and-path operations verified** across 15 paths (12 GET, 5 POST, 1 PUT, 1 DELETE).

20/20 verification cases returned a successful response. Latest and round-specific results use the same operation and count as two verification cases. The table also shows repeated calls, including polling.

| Operation | Observed HTTP codes and counts | When to use it |
|---|---|---|
| `GET /v1/version` | 200 × 4 | Check reachability, API version, market mode and server time at startup. |
| `GET /v1/profile` | 200 × 6 | Confirm the key belongs to the intended team and read its display identity. |
| `POST /v1/profile` | 200 × 2 | Save the team name and university. This run resaved the existing values and read them back. |
| `GET /v1/state` | 200 × 1436 | Poll phase, countdown, lots, RFQs, open offers, inventory and the most recent result together. |
| `GET /v1/calendar` | 200 × 4 | Load the market rules, phase lengths, round count, bag size and valuation factors at game start. |
| `GET /v1/lots` | 200 × 1 | Read the inventory alone. Use `kg_available` to determine what can be offered now. |
| `GET /v1/rfqs` | 200 × 2 | Read current buyer IDs, names, specs and demand. Capture this during `ROUND_OPEN`. |
| `POST /v1/appraisals` | 201 × 1 | Submit one estimate per lot once in `APPRAISAL`. The request takes an array under `items`. |
| `GET /v1/appraisals` | 200 × 2 | Confirm the write after submitting or reconnecting. The response `items` is keyed by lot ID. |
| `POST /v1/offers` | 201 × 1 | Create a single offer in `ROUND_OPEN`. A successful write reserves the offered stock. |
| `GET /v1/offers` | 200 × 1 | List the current round offers and obtain their IDs. Read after a timeout or restart before sending anything again. |
| `PUT /v1/offers/{offer_id}` | 200 × 1 | Update the price or quantity of one open offer. Read back the edited values. |
| `DELETE /v1/offers/{offer_id}` | 200 × 1 | Cancel an open offer and free its reserved inventory. |
| `POST /v1/offers:batch` | 201 × 5 | Submit the whole round plan. `replace_existing: true` replaces the current set of open offers. |
| `GET /v1/results` | 200 × 1 | Read the latest clearing result. Use `my_offers` for own outcomes and `market_summary` for all-team RFQ totals. |
| `GET /v1/results?round={round_id}` | 200 × 1 | Recover the result for a specific round in the current game. |
| `GET /v1/standings` | 200 × 2 | Read team revenue, sold and remaining quantities, and average price. Compare with the state snapshot at close. |
| `GET /v1/leaderboard` | 200 × 2 | Read rank and check the `frozen` and `final` flags. |
| `POST /v1/sandbox/reset` | 200 × 1 | Start a fresh practice game. This ends the current sandbox game and can change its inventory. |
| `GET /v1/sandbox/reveal` | 200 × 1, 409 × 2 | Read true lot qualities, true values and scores after `CLOSED`. Before close this returned `409 NOT_AVAILABLE`. |

## State changes checked

- Pass · public sandbox version.
- Pass · profile persisted on same value save (post_status=200).
- Pass · reveal waits for close (error=NOT_AVAILABLE).
- Pass · public sandbox version.
- Pass · profile persisted on same value save (post_status=200).
- Pass · reveal waits for close (error=NOT_AVAILABLE).
- Pass · appraisal readback has one value per lot (estimates={'LOT-T42-1': 114.75, 'LOT-T42-2': 87.23, 'LOT-T42-3': 108.16, 'LOT-T42-4': 126.6}).
- Pass · open RFQs match state (http=200).
- Pass · single offer reserved one bag (offer_id=O00070, available_before=360, available_after=300).
- Pass · offer edit visible in state (offer_id=O00070, initial=114.75, edited=115.25).
- Pass · cancel restored stock and kept trade offers (offer_id=O00070, available=360, http=200).
- Pass · explicit round history matches state (round_id=R1, http=200).
- R1 batch · HTTP 201, 3 offers, 540 kg. The subsequent state showed the exact plan.
- R2 batch · HTTP 201, 5 offers, 660 kg. The subsequent state showed the exact plan.
- R3 batch · HTTP 201, 5 offers, 660 kg. The subsequent state showed the exact plan.
- R4 batch · HTTP 201, 3 offers, 480 kg. The subsequent state showed the exact plan.
- R5 batch · HTTP 201, 3 offers, 180 kg. The subsequent state showed the exact plan.

## Client notes

- Use the countdown from `state` rather than a fixed schedule. Use the recorded RFQ ID to join open buyer specs to clearing results.
- Keep login credentials out of logs. Authenticate with the T42 team key and use `version` to confirm sandbox mode before resetting.
- Treat a submitted offer as a reservation. Use `filled_kg` in the clearing result to calculate sales and revenue.
- When replacing a batch, plan from total remaining stock and the round capacity. `kg_available` and `capacity_left_kg` already subtract open offers.
- Clearing price ranges combine different lots and sellers. Compare fills on the same T42 lot before drawing conclusions about a named buyer.
- The separate event LLM gateway was outside this market run. The starter only lists a placeholder gateway URL.

## Evidence files

- [Full trading report](full-run-report.md)
- [Trading API requests and responses](api-events.jsonl)
- [Supplemental API checks](api-verification.jsonl)
- [Trading decisions and round outcomes](decisions.jsonl)
