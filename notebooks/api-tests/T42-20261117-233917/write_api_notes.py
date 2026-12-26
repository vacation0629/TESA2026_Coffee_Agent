"""Build the endpoint coverage and settlement notes from the captured requests."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OPERATIONS = [
    ('GET', 'version', 'Check reachability, API version, market mode and server time at startup.'),
    ('GET', 'profile', 'Confirm the key belongs to the intended team and read its display identity.'),
    ('POST', 'profile', 'Save the team name and university. This run resaved the existing values and read them back.'),
    ('GET', 'state', 'Poll phase, countdown, lots, RFQs, open offers, inventory and the most recent result together.'),
    ('GET', 'calendar', 'Load the market rules, phase lengths, round count, bag size and valuation factors at game start.'),
    ('GET', 'lots', 'Read the inventory alone. Use `kg_available` to determine what can be offered now.'),
    ('GET', 'rfqs', 'Read current buyer IDs, names, specs and demand. Capture this during `ROUND_OPEN`.'),
    ('POST', 'appraisals', 'Submit one estimate per lot once in `APPRAISAL`. The request takes an array under `items`.'),
    ('GET', 'appraisals', 'Confirm the write after submitting or reconnecting. The response `items` is keyed by lot ID.'),
    ('POST', 'offers', 'Create a single offer in `ROUND_OPEN`. A successful write reserves the offered stock.'),
    ('GET', 'offers', 'List the current round offers and obtain their IDs. Read after a timeout or restart before sending anything again.'),
    ('PUT', 'offers/{offer_id}', 'Update the price or quantity of one open offer. Read back the edited values.'),
    ('DELETE', 'offers/{offer_id}', 'Cancel an open offer and free its reserved inventory.'),
    ('POST', 'offers:batch', 'Submit the whole round plan. `replace_existing: true` replaces the current set of open offers.'),
    ('GET', 'results', 'Read the latest clearing result. Use `my_offers` for own outcomes and `market_summary` for all-team RFQ totals.'),
    ('GET', 'results?round={round_id}', 'Recover the result for a specific round in the current game.'),
    ('GET', 'standings', 'Read team revenue, sold and remaining quantities, and average price. Compare with the state snapshot at close.'),
    ('GET', 'leaderboard', 'Read rank and check the `frozen` and `final` flags.'),
    ('POST', 'sandbox/reset', 'Start a fresh practice game. This ends the current sandbox game and can change its inventory.'),
    ('GET', 'sandbox/reveal', 'Read true lot qualities, true values and scores after `CLOSED`. Before close this returned `409 NOT_AVAILABLE`.'),
]


def read_jsonl(name):
    path = ROOT / name
    rows = []
    if path.exists():
        raw = path.read_text(encoding='utf-8')
        for line in raw.splitlines(keepends=True):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                # A live logger can be partway through its last line.
                if line.endswith('\n'):
                    raise
    return rows


def normalized_route(route):
    if route.startswith('results?round='):
        return 'results?round={round_id}'
    return re.sub(r'^offers/[^/]+$', 'offers/{offer_id}', route)


def main():
    primary = read_jsonl('api-events.jsonl')
    checks = read_jsonl('api-verification.jsonl')
    stats = defaultdict(Counter)
    for row in primary:
        request, response = row['request'], row['response']
        stats[request['method'], normalized_route(request['path'].removeprefix('/v1/'))][response.get('status')] += 1
    for row in checks:
        if 'route' in row:
            stats[row['method'], normalized_route(row['route'])][row.get('status')] += 1
    all_operations = {(method, route.partition('?')[0]) for method, route, _ in OPERATIONS}
    successful_cases = [(method, route) for method, route, _ in OPERATIONS
                        if any(code is not None and 200 <= code < 300 for code in stats[method, route])]
    successful_operations = {(method, route.partition('?')[0]) for method, route in successful_cases}
    method_counts = Counter(method for method, _ in all_operations)
    methods = ', '.join(f'{method_counts[method]} {method}' for method in ('GET', 'POST', 'PUT', 'DELETE'))
    path_count = len({route for _, route in all_operations})
    coverage = f'{len(successful_operations)}/{len(all_operations)} distinct method-and-path operations verified'
    lines = [
        '# T42 sandbox API verification and usage notes', '',
        f'**{coverage}** across {path_count} paths ({methods}).', '',
        f'{len(successful_cases)}/{len(OPERATIONS)} verification cases returned a successful response. '
        'Latest and round-specific results use the same operation and count as two verification cases. '
        'The table also shows repeated calls, including polling.', '',
        '| Operation | Observed HTTP codes and counts | When to use it |', '|---|---|---|',
    ]
    for method, route, usage in OPERATIONS:
        counts = stats[method, route]
        observed = ', '.join(f'{code if code is not None else "transport error"} × {count}'
                             for code, count in counts.items()) or 'Pending'
        lines.append(f'| `{method} /v1/{route}` | {observed} | {usage} |')
    lines += ['', '## State changes checked', '']
    for row in checks:
        if 'check' in row:
            details = ', '.join(f'{key}={value}' for key, value in row.items()
                                if key not in {'utc', 'check', 'passed'})
            lines.append(f'- {"Pass" if row["passed"] else "Review"} · {row["check"]}' +
                         (f' ({details}).' if details else '.'))

    decisions = read_jsonl('decisions.jsonl')
    reset_index = max((i for i, e in enumerate(primary)
                       if e['request']['path'] == '/v1/sandbox/reset' and e['response'].get('status') in (200, 201)),
                      default=-1)
    snapshots = [e['response'].get('json', {}) for e in primary[reset_index + 1:]
                 if e['request']['path'] == '/v1/state' and e['response'].get('status') == 200]
    for entry in decisions:
        if entry['event'] != 'offers_submitted' or entry['status'] not in (200, 201):
            continue
        round_id = entry['round_id']
        sent = entry['offers']
        if not sent:
            continue
        key = lambda o: (o['rfq_id'], o['lot_id'], o['kg'], o['price_per_kg'])
        expected = {key(o) for o in sent}
        confirmed = any((s.get('round') or {}).get('round_id') == round_id and
                        expected == {key(o) for o in s.get('my_open_offers', [])} for s in snapshots)
        lines.append(f'- {round_id} batch · HTTP {entry["status"]}, {len(sent)} offers, '
                     f'{sum(o["kg"] for o in sent)} kg. '
                     + ('The subsequent state showed the exact plan.' if confirmed else 'Exact readback unavailable.'))

    lines += ['', '## Client notes', '',
              '- Use the countdown from `state` rather than a fixed schedule. Use the recorded RFQ ID to join open buyer specs to clearing results.',
              '- Keep login credentials out of logs. Authenticate with the T42 team key and use `version` to confirm sandbox mode before resetting.',
              '- Treat a submitted offer as a reservation. Use `filled_kg` in the clearing result to calculate sales and revenue.',
              '- When replacing a batch, plan from total remaining stock and the round capacity. `kg_available` and `capacity_left_kg` already subtract open offers.',
              '- Clearing price ranges combine different lots and sellers. Compare fills on the same T42 lot before drawing conclusions about a named buyer.',
              '- The separate event LLM gateway was outside this market run. The starter only lists a placeholder gateway URL.', '',
              '## Evidence files', '',
              '- [Full trading report](full-run-report.md)',
              '- [Trading API requests and responses](api-events.jsonl)',
              '- [Supplemental API checks](api-verification.jsonl)',
              '- [Trading decisions and round outcomes](decisions.jsonl)', '']
    (ROOT / 'market-api-notes.md').write_text('\n'.join(lines), encoding='utf-8')
    if (ROOT / 'run-summary.json').exists():
        complete_report(snapshots)
    print(f'{coverage}, {len(successful_cases)}/{len(OPERATIONS)} verification cases returned 2xx')


def complete_report(snapshots):
    summary = json.loads((ROOT / 'run-summary.json').read_text(encoding='utf-8'))
    final = summary['final']
    standings = final['standings'] or {}
    true_values = {row['lot_id']: row['true_value_per_kg']
                   for row in (final.get('reveal') or {}).get('lots', [])}
    state = final['state']
    sales_match = (sum(x['sold_kg'] for x in summary['rounds']) == standings.get('kg_sold')
                   and round(sum(x['revenue_thb'] for x in summary['rounds']), 2) == standings.get('revenue_thb'))
    lines = ['## Settlement reconciliation', '',
             f'- Sum of round sales and revenue agrees with final state: {sales_match}.',
             f'- Standings endpoint agrees with final state: {final.get("standings_endpoint") == standings}.']
    leaderboard = final.get('leaderboard') or {}
    team = next((x for x in leaderboard.get('ranking', []) if x.get('team_id') == summary['team_id']), {})
    rank = team.get('rank', (final.get('reveal') or {}).get('score', {}).get('rank'))
    if rank is not None:
        lines.append(f'- Final rank: {rank}.')
    if true_values and all(x['lot_id'] in true_values for x in state.get('lots', [])):
        salvage = sum(x['kg_remaining'] * true_values[x['lot_id']] for x in state['lots']) * state['salvage_ratio']
        lines += [f'- Unsold inventory payout calculated from revealed value: ฿{salvage:,.2f}.',
                  f'- Trade revenue plus unsold inventory payout: ฿{standings["revenue_thb"] + salvage:,.2f}.']
    lines += ['', '| Lot | Sold kg | Remaining kg |', '|---|---:|---:|']
    for lot in state.get('lots', []):
        lines.append(f'| {lot["lot_id"]} | {lot["kg_total"] - lot["kg_remaining"]} | {lot["kg_remaining"]} |')
    requests = {q['rfq_id']: q for s in snapshots if s.get('phase') == 'ROUND_OPEN' for q in s.get('rfqs', [])}
    if requests:
        max_moisture = max(q['spec']['max_moisture_pct'] for q in requests.values())
        for lot in state.get('lots', []):
            moisture = lot['sample']['moisture_pct']
            if lot['kg_remaining'] and moisture > max_moisture:
                lines += ['', f'{lot["lot_id"]} measured {moisture}% moisture, above the highest posted '
                           f'RFQ limit of {max_moisture}% across {len(requests)} requests in this game.']
    if summary['rounds']:
        last_round = summary['rounds'][-1]
        rid = last_round['round_id']
        opening = next((s for s in snapshots if s.get('phase') == 'ROUND_OPEN' and
                        (s.get('round') or {}).get('round_id') == rid), {})
        stock = [lot for lot in opening.get('lots', []) if lot['kg_available']]
        rfqs = opening.get('rfqs', [])
        if not last_round['offer_count'] and stock and rfqs:
            highest_limit = max(q['spec']['max_moisture_pct'] for q in rfqs)
            if all(lot['sample']['moisture_pct'] > highest_limit for lot in stock):
                lot_ids = ', '.join(lot['lot_id'] for lot in stock)
                kg = sum(lot['kg_available'] for lot in stock)
                lines += ['', f'{rid} opened with {kg:,} kg available ({lot_ids}). All remaining stock '
                          f'exceeded the moisture cap on each of the {len(rfqs)} open requests. The agent '
                          'submitted zero offers.']

    grouped = defaultdict(list)
    for round_result in summary['rounds']:
        for offer in round_result['offers']:
            grouped[offer['lot_id'], offer['buyer']].append(offer)
    lines += ['', '## Same lot prices by buyer', '',
              '| Lot | Buyer | Sold kg | Paid range (฿/kg) | Outbid | Above limit | Spec mismatch |',
              '|---|---|---:|---:|---:|---:|---:|']
    for (lot, buyer), offers in sorted(grouped.items()):
        paid = [x['price_per_kg'] for x in offers if x['filled_kg']]
        paid_range = f'{min(paid):.2f}–{max(paid):.2f}' if paid else '—'
        count = Counter(x['status'] for x in offers)
        lines.append(f'| {lot} | {buyer} | {sum(x["filled_kg"] for x in offers)} | {paid_range} | '
                     f'{count["OUTBID"]} | {count["ABOVE_LIMIT"]} | {count["SPEC_MISMATCH"]} |')
    lines += ['', 'See [the API usage notes](market-api-notes.md) for the endpoint checks.', '']
    report_path = ROOT / 'full-run-report.md'
    if report_path.exists():
        report = report_path.read_text(encoding='utf-8').split('## Settlement reconciliation')[0].rstrip()
        report_path.write_text(report + '\n\n' + '\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
