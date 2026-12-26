"""Build Day 18 buyer and capacity evidence from recorded API responses only."""

import argparse
import csv
import json
import time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path


OUT = Path(__file__).resolve().parent
GROUP = OUT.parent
EVENTS = OUT / 'api-events.jsonl'
REPORT = OUT / 'day18-observations.md'
CSV = OUT / 'day18-rfq-evidence.csv'
ZERO = Decimal(0)
BUCKETS = ('≤0.90×', '>0.90–0.95×', '>0.95–1.00×', '>1.00–1.05×', '>1.05×')


def api_rows(path):
    if not path.exists():
        return
    raw = path.read_bytes()
    for line in raw.splitlines(keepends=True):
        if line.endswith(b'\n'):
            yield json.loads(line)


def dec(n):
    return Decimal(str(n))


def text(n, precision=2):
    return '—' if n is None else f'{n:,.{precision}f}'


def bags(n, bag_kg):
    return '—' if n is None else f'{dec(n) / bag_kg:,g}'


def partial_write(path, content):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(content, encoding='utf-8')
    temp.replace(path)


def kind_for(round_data):
    kind, count = round_data.get('kind'), round_data.get('counts_for_score')
    if kind == 'practice' or count is False:
        return 'practice'
    if kind == 'real' or count is True:
        return 'sandbox real'
    return kind or 'unknown'


def states_and_clears(path):
    rules = {}
    rounds = {}
    clears = {}
    inventory = {}
    phase = None
    signature = None
    reset_seen = False
    for e in api_rows(path):
        request, response = e['request'], e['response']
        method, route = request.get('method'), request.get('path')
        body = response.get('json')
        if not isinstance(body, dict) or not 200 <= (response.get('status') or 0) < 300:
            continue
        if route == '/v1/calendar':
            rules = body.get('rules') or rules
        if method == 'POST' and route == '/v1/sandbox/reset':
            reset_seen = True
            rounds.clear()
            clears.clear()
            inventory.clear()
            signature = None
        if 'phase' not in body or route not in ('/v1/state', '/v1/sandbox/reset'):
            continue
        if not reset_seen:
            # Skip preflight observations from the previous game.
            continue
        lots = body.get('lots') or []
        current_signature = tuple((lot['lot_id'], lot['kg_total'], tuple(sorted(lot['sample'].items())))
                                  for lot in lots)
        if signature and current_signature and signature != current_signature:
            break
        if current_signature and not signature:
            signature = current_signature
            inventory = {lot['lot_id']: lot for lot in lots}
        phase = body['phase']
        rnd = body.get('round') or {}
        rid = rnd.get('round_id')
        if rid and phase == 'ROUND_OPEN':
            row = rounds.setdefault(rid, {'round': rnd, 'rfqs': {}, 'max_reserved_kg': 0,
                                          'capacity': body.get('round_capacity_kg')})
            row['rfqs'].update({q['rfq_id']: q for q in body.get('rfqs', [])})
            row['max_reserved_kg'] = max(row['max_reserved_kg'],
                                         sum(o['kg'] for o in body.get('my_open_offers', [])))
        results = body.get('last_results') or {}
        if results.get('round_id'):
            clears[results['round_id']] = results
        if phase == 'CLOSED':
            break
    return rules, rounds, clears, inventory, phase


def sample_value(sample, rules):
    """Apply the published market formula to the sample, including the grade step."""
    defect, moisture, screen = (sample[k] for k in ('defect_pct', 'moisture_pct', 'screen'))
    grade = next((g for g in rules['defect_steps'] if defect <= g['max_defect_pct']), rules['defect_steps'][-1])
    m = rules['moisture']
    if moisture <= m['ref']:
        moisture_factor = 1
    elif moisture <= m['hard_limit']:
        moisture_factor = ((1 - moisture / 100) / (1 - m['ref'] / 100)
                           - m['penalty_per_pp'] * (moisture - m['ref']))
    else:
        moisture_factor = m['hard_factor']
    sizes = {int(k): v for k, v in rules['screen_factors'].items()}
    screen_factor = sizes[min(max(int(screen), min(sizes)), max(sizes))]
    return rules['p0'] * (1 - defect / 100) * grade['step'] * moisture_factor * screen_factor


def bucket(m):
    for edge, label in zip((.90, .95, 1.00, 1.05), BUCKETS, strict=False):
        if m <= edge:
            return label
    return BUCKETS[-1]


def status_columns(counter):
    return ', '.join(f'{key} {n}' for key, n in sorted(counter.items())) or '—'


def summarize_baseline():
    summaries = list(GROUP.glob('T42-*/run-summary.json'))
    bins = defaultdict(Counter)
    names = defaultdict(Counter)
    cap_counts = Counter()
    kinds = Counter()
    market_types = Counter()
    for path in summaries:
        data = json.loads(path.read_text(encoding='utf-8'))
        _, states, clears, _, _ = states_and_clears(path.with_name('api-events.jsonl'))
        cap_counts.update(state['capacity'] for state in states.values())
        for r in data['rounds']:
            rid = r['round_id']
            kind = kind_for(states.get(rid, {}).get('round') or clears.get(rid, {}))
            kinds[kind] += 1
            market_types.update(x['buyer_type'] for x in r['market_summary'])
            for offer in r['offers']:
                if offer['status'] == 'CANCELLED' or offer.get('markup') is None:
                    continue
                for summary in (bins[kind, offer['buyer_type'], bucket(offer['markup'])], names[kind, offer['buyer']]):
                    summary.update({'offers': 1, 'offered_kg': offer['kg'], 'filled_kg': offer['filled_kg'],
                                    offer['status']: 1})
    lines = ['## Earlier API runs', '',
             f'{len(summaries)} recorded runs. Settled rounds by kind: {status_columns(kinds)}. '
             f'Observed opening rounds by team cap in kg: {status_columns(Counter({str(k): v for k, v in cap_counts.items()}))}. '
             f'RFQ counts by buyer type: {status_columns(market_types)}.', '',
             '| Round kind | Buyer type | Offer price / sample TV | Offers | T42 filled / offered bags | Offer statuses |',
             '|---|---|---|---:|---:|---|']
    for (kind, buyer_type, label), n in sorted(bins.items(), key=lambda item: (item[0][:2], BUCKETS.index(item[0][2]))):
        statuses = status_columns(Counter({key: num for key, num in n.items() if key.isupper()}))
        lines.append(f'| {kind} | {buyer_type} | {label} | {n["offers"]} | '
                     f'{bags(n["filled_kg"], 60)} / {bags(n["offered_kg"], 60)} | {statuses} |')
    lines += ['', '| Round kind | Named buyer | T42 filled / offered bags | Offer statuses |', '|---|---|---:|---|']
    for (kind, buyer), n in sorted(names.items()):
        statuses = status_columns(Counter({key: num for key, num in n.items() if key.isupper()}))
        lines.append(f'| {kind} | {buyer} | {bags(n["filled_kg"], 60)} / {bags(n["offered_kg"], 60)} | {statuses} |')
    lines += ['', 'Offer prices were chosen by the trader. Buyer outcomes reflect which asks and which lots the trader '
              'sent. The observed data does not isolate buyer preferences or the hidden ceiling. '
              'No earlier RFQ had a Specialty buyer and the open states reported no team cap.', '']
    return lines


def day18_rows(rules, states, clears, inventory):
    values = {lot_id: sample_value(lot['sample'], rules) for lot_id, lot in inventory.items()} if rules else {}
    rows = []
    for rid in sorted(set(states) | set(clears), key=lambda value: int(value.lstrip('PR'))):
        state, clear = states.get(rid, {}), clears.get(rid, {})
        opened = state.get('rfqs') or {}
        market = {r['rfq_id']: r for r in clear.get('market_summary', [])}
        own = defaultdict(list)
        for o in clear.get('my_offers', []):
            if o.get('status') == 'CANCELLED':
                continue
            offer = dict(o)
            tv = values.get(o['lot_id'])
            offer['markup'] = o['price_per_kg'] / tv if tv else None
            own[o['rfq_id']].append(offer)
        for q in sorted(opened.keys() | market.keys()):
            rfq = opened.get(q, {})
            row = market.get(q, {})
            own_offers = own[q]
            ratios = [o['markup'] for o in own_offers if o['markup'] is not None]
            statuses = Counter(o['status'] for o in own_offers)
            rows.append({
                'round': rid, 'round_kind': kind_for(state.get('round') or clear),
                'observation': 'settled' if q in market else 'open', 'rfq_id': q,
                'buyer_id': rfq.get('buyer_id'), 'buyer_name': row.get('buyer') or rfq.get('buyer'),
                'buyer_type': row.get('buyer_type') or rfq.get('buyer_type'),
                'wanted_kg': row.get('wanted_kg', rfq.get('kg')), 'bought_kg': row.get('bought_kg'),
                'paid_min_thb_per_kg': row.get('price_min'), 'paid_avg_thb_per_kg': row.get('price_avg'),
                'paid_max_thb_per_kg': row.get('price_max'),
                'own_offered_kg': sum(o['kg'] for o in own_offers) if q in market else None,
                'own_filled_kg': sum(o['filled_kg'] for o in own_offers) if q in market else None,
                'own_statuses': status_columns(statuses), 'own_offer_count': len(own_offers),
                'own_above_limit_count': statuses['ABOVE_LIMIT'],
                'own_markup_min': min(ratios, default=None), 'own_markup_max': max(ratios, default=None),
                'round_cap_kg': state.get('capacity'), 'round_max_reserved_kg': state.get('max_reserved_kg'),
            })
    return rows


FIELDS = (
    'round', 'round_kind', 'observation', 'rfq_id', 'buyer_id', 'buyer_name', 'buyer_type',
    'wanted_kg', 'bought_kg', 'paid_min_thb_per_kg', 'paid_avg_thb_per_kg', 'paid_max_thb_per_kg',
    'own_offered_kg', 'own_filled_kg', 'own_statuses', 'own_offer_count', 'own_above_limit_count',
    'own_markup_min', 'own_markup_max', 'round_cap_kg', 'round_max_reserved_kg',
)


def paid_stats(rows):
    lows = [r['paid_min_thb_per_kg'] for r in rows if r['paid_min_thb_per_kg'] is not None]
    highs = [r['paid_max_thb_per_kg'] for r in rows if r['paid_max_thb_per_kg'] is not None]
    priced = [r for r in rows if r['paid_avg_thb_per_kg'] is not None and r['bought_kg']]
    volume = sum(r['bought_kg'] for r in priced)
    mean = (sum((r['bought_kg'] * dec(r['paid_avg_thb_per_kg']) for r in priced), ZERO) / volume
            if volume else None)
    return min(lows, default=None), mean, max(highs, default=None)


def live_report(rows, states, clears, rules, phase):
    bag_kg = rules.get('bag_kg', 60)
    settled = [r for r in rows if r['observation'] == 'settled']
    pending = [r for r in rows if r['observation'] == 'open']
    lines = ['## Day 18 sandbox', '',
             f'The log contains {len(clears)} clearing records, {len(settled)} settled RFQs and '
             f'{len(pending)} posted RFQs awaiting an observed clear. Last observed phase: {phase or "unavailable"}.',
             'See [RFQ evidence CSV](day18-rfq-evidence.csv) for each request and the observed T42 result. '
             'CSV capacity fields are round values repeated across RFQs.', '',
             '### Team cap and submissions by round', '',
             '| Round | Kind | RFQs | Team cap (bags) | Max reserved seen (bags) | T42 cleared offered bags | T42 filled bags |',
             '|---|---|---:|---:|---:|---:|---:|']
    for rid in sorted(states, key=lambda v: int(v.lstrip('PR'))):
        state = states[rid]
        selected = [r for r in settled if r['round'] == rid]
        submitted = sum(r['own_offered_kg'] for r in selected) if rid in clears else None
        filled = sum(r['own_filled_kg'] for r in selected) if rid in clears else None
        lines.append(f'| {rid} | {kind_for(state["round"])} | {len(state["rfqs"])} | '
                     f'{bags(state["capacity"], bag_kg)} | {bags(state["max_reserved_kg"], bag_kg)} | '
                     f'{bags(submitted, bag_kg)} | {bags(filled, bag_kg)} |')
    lines += ['', '### Named buyer outcomes from settled RFQs', '',
              '| Kind | Buyer type | Buyer | RFQs | Market bought / wanted bags | Paid min / avg / max (฿/kg) | '
              'T42 filled / offered bags | T42 markup low–high | Above-limit offers / all T42 offers |',
              '|---|---|---|---:|---:|---|---:|---|---:|']
    groups = defaultdict(list)
    for row in settled:
        groups[row['round_kind'], row['buyer_type'], row['buyer_name']].append(row)
    for (kind, typ, name), group in sorted(groups.items()):
        wanted = sum(r['wanted_kg'] for r in group)
        bought = sum(r['bought_kg'] for r in group)
        own_offered = sum(r['own_offered_kg'] for r in group)
        own_filled = sum(r['own_filled_kg'] for r in group)
        ratios = [r[k] for r in group for k in ('own_markup_min', 'own_markup_max') if r[k] is not None]
        spread = f'{min(ratios):.3f}–{max(ratios):.3f}×' if ratios else '—'
        prices = ' / '.join(text(value) for value in paid_stats(group))
        reject = sum(r['own_above_limit_count'] for r in group)
        offer_count = sum(r['own_offer_count'] for r in group)
        lines.append(f'| {kind} | {typ} | {name} | {len(group)} | '
                     f'{bags(bought, bag_kg)} / {bags(wanted, bag_kg)} | {prices} | '
                     f'{bags(own_filled, bag_kg)} / {bags(own_offered, bag_kg)} | {spread} | {reject} / {offer_count} |')
    specialty = [r for r in settled if r['buyer_type'] == 'SPECIALTY']
    specialty_own = sum(r['own_offer_count'] for r in specialty)
    lines += ['', f'Specialty coverage: {len(specialty)} settled RFQs and {specialty_own} T42 offer outcomes.',
              'Market prices cover purchases from all teams. An average weights each RFQ by bought kg. '
              'Zero-fill requests contribute to wanted volume and carry no price. T42 markup uses the published valuation '
              'formula on that lot’s sample. Practice and sandbox real rounds stay separate. '
              'A paid maximum is the highest purchase observed.', '']
    return lines


def generate(baseline):
    rules, rounds, clears, inventory, phase = states_and_clears(EVENTS)
    rows = day18_rows(rules, rounds, clears, inventory)
    temp = CSV.with_suffix('.csv.tmp')
    with temp.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(CSV)
    body = ['# Day 18 buyer and capacity observations', '', *baseline,
            *live_report(rows, rounds, clears, rules, phase)]
    partial_write(REPORT, '\n'.join(body))
    print(f'{len(clears)} Day 18 clear records, {len(rows)} Day 18 RFQs, phase={phase}', flush=True)
    return phase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch', action='store_true', help='Refresh from log changes until close is recorded.')
    command = parser.parse_args()
    baseline = summarize_baseline()
    previous = None
    while True:
        signature = EVENTS.stat().st_size if EVENTS.exists() else 0
        if signature != previous:
            phase = generate(baseline)
            if phase == 'CLOSED':
                return
            previous = signature
        if not command.watch:
            return
        time.sleep(20)


if __name__ == '__main__':
    main()
