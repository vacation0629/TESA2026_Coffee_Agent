"""Attach to one T42 practice game and capture its API traffic and decisions."""

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BASE = 'http://161.246.199.191:8000'
TEAM = 'T42'
KEY = os.environ['T42_API_KEY']
MARKUPS = {'SPECIALTY': 1.04, 'COMMERCIAL': 1.00, 'INSTANT': .98}


def now():
    return datetime.now(timezone.utc).isoformat()


def write_line(name, row):
    with (ROOT / name).open('a', encoding='utf-8') as log:
        log.write(json.dumps(row, ensure_ascii=False).replace(KEY, '[redacted]') + '\n')


def event(name, **fields):
    write_line('decisions.jsonl', {'time_utc': now(), 'event': name, **fields})


def call(method, path, payload=None):
    started = time.monotonic()
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if payload is None else json.dumps(payload).encode(),
                                 headers={'Authorization': f'Bearer {KEY}', 'Accept': 'application/json',
                                          'Content-Type': 'application/json'})
    details = {}
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            status, raw = res.status, res.read()
    except urllib.error.HTTPError as res:
        status, raw = res.code, res.read()
    except (OSError, TimeoutError) as error:
        status, raw = None, b'{}'
        details['network_error'] = str(error).replace(KEY, '[redacted]')
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        body = {'text': raw.decode(errors='replace')[:1000]}
    write_line('api-events.jsonl', {'time_utc': now(), 'elapsed_s': round(time.monotonic() - started, 3),
                                    'request': {'method': method, 'path': path, 'json': payload},
                                    'response': {'status': status, 'json': body, **details}})
    return status, body


def signature(state):
    return {lot['lot_id']: (lot['kg_total'], lot['sample']) for lot in state['lots']}


def grade_and_tv(rules, sample):
    defect, wet = sample['defect_pct'], sample['moisture_pct']
    step = next((x for x in rules['defect_steps'] if defect <= x['max_defect_pct']), rules['defect_steps'][-1])
    moisture = rules['moisture']
    if wet <= moisture['ref']:
        factor = 1.0
    elif wet <= moisture['hard_limit']:
        factor = ((1 - wet / 100) / (1 - moisture['ref'] / 100)
                  - moisture['penalty_per_pp'] * (wet - moisture['ref']))
    else:
        factor = moisture['hard_factor']
    screens = {int(size): value for size, value in rules['screen_factors'].items()}
    screen = min(max(int(sample['screen']), min(screens)), max(screens))
    return step['grade'], rules['p0'] * (1 - defect / 100) * step['step'] * factor * screens[screen]


def eligible(lot, rfq):
    sample, spec = lot['sample'], rfq['spec']
    return (sample['defect_pct'] <= spec['max_defect_pct'] and
            sample['moisture_pct'] <= spec['max_moisture_pct'] and
            (spec['min_screen'] is None or sample['screen'] >= spec['min_screen']))


def plan(state, rules, values, markups):
    bag = int(rules['bag_kg'])
    cap = state.get('capacity_left_kg')
    stock = {lot['lot_id']: int(lot['kg_available']) // bag for lot in state['lots']}
    demand = {q['rfq_id']: int(q['kg']) // bag for q in state['rfqs']}
    cap_bags = sum(stock.values()) if cap is None else int(cap) // bag
    pairs = [(lot, q) for lot in state['lots'] for q in state['rfqs']
             if q['buyer_type'] in markups and stock[lot['lot_id']] and demand[q['rfq_id']] and eligible(lot, q)]
    viable = Counter(lot['lot_id'] for lot, _ in pairs)
    salvage = rules['salvage_ratio']
    offers, metadata = [], []
    for per_pair_limit in (2, None):
        chosen = {(o['lot_id'], o['rfq_id']): o for o in offers}
        for lot, q in sorted(pairs, key=lambda pair: (
                -(markups[pair[1]['buyer_type']] - salvage) * values[pair[0]['lot_id']],
                viable[pair[0]['lot_id']], -demand[pair[1]['rfq_id']], pair[1]['rfq_id'], pair[0]['lot_id'])):
            lot_id, rfq_id = lot['lot_id'], q['rfq_id']
            qty = min(stock[lot_id], demand[rfq_id], cap_bags)
            if per_pair_limit is not None:
                qty = min(qty, per_pair_limit)
            if qty <= 0:
                continue
            buyer_type = q['buyer_type']
            price = round(values[lot_id] * markups[buyer_type], 2)
            offer = chosen.get((lot_id, rfq_id))
            if offer is None:
                offers.append({'lot_id': lot_id, 'rfq_id': rfq_id, 'kg': qty * bag, 'price_per_kg': price})
                metadata.append({'lot_id': lot_id, 'rfq_id': rfq_id, 'buyer': q.get('buyer'),
                                 'buyer_id': q.get('buyer_id'), 'buyer_type': buyer_type,
                                 'markup': markups[buyer_type], 'tv_estimate': round(values[lot_id], 2)})
            else:
                offer['kg'] += qty * bag
            stock[lot_id] -= qty
            demand[rfq_id] -= qty
            cap_bags -= qty
    return offers, metadata, dict(viable)


def observe_state(expected):
    status, state = call('GET', '/v1/state')
    if status != 200 or state.get('team_id') != TEAM or state.get('market') != 'sandbox':
        return None
    return state if signature(state) == expected else None


def order_set(offers):
    return {(o['lot_id'], o['rfq_id'], o['kg'], round(o['price_per_kg'], 2)) for o in offers}


def submit(round_id, offers, expected):
    payload = {'offers': offers, 'replace_existing': False}
    status, body = call('POST', '/v1/offers:batch', payload)
    if status is None or status >= 500:
        for _ in range(2):
            time.sleep(1)
            state = observe_state(expected)
            if (not state or state.get('phase') != 'ROUND_OPEN' or
                    (state.get('round') or {}).get('round_id') != round_id):
                return 'ambiguous', status, body, []
            opened = state.get('my_open_offers') or []
            if opened:
                receipt = order_set(opened) == order_set(offers)
                return ('confirmed_from_state' if receipt else 'ambiguous'), status, body, opened
        if state.get('seconds_left', 0) >= 10:
            status, body = call('POST', '/v1/offers:batch', payload)
    if status in (200, 201):
        receipts = body if isinstance(body, list) else body.get('offers', [])
        return 'accepted', status, body, receipts
    return ('ambiguous' if status is None or status >= 500 else 'rejected'), status, body, []


def summarize_round(result, rfqs, values, markups, rules):
    sold, revenue, offers = 0, 0.0, []
    deltas = {}
    for offer in result.get('my_offers', []):
        q = rfqs.get(offer['rfq_id'], {})
        lot_id = offer['lot_id']
        buyer_type = q.get('buyer_type')
        filled = offer.get('filled_kg', 0)
        cash = filled * offer['price_per_kg']
        sold += filled
        revenue += cash
        offers.append({**offer, 'buyer': q.get('buyer'), 'buyer_id': q.get('buyer_id'), 'buyer_type': buyer_type,
                       'markup': round(offer['price_per_kg'] / values[lot_id], 4), 'revenue_thb': round(cash, 2)})
        delta = {'ABOVE_LIMIT': -.030, 'OUTBID': -.015, 'PARTIAL': -.005, 'ACCEPTED': .005}.get(offer['status'])
        if delta is not None and buyer_type in markups:
            deltas.setdefault(buyer_type, []).append(delta)
    for buyer_type, changes in deltas.items():
        markups[buyer_type] = round(min(1.12, max(rules['salvage_ratio'] + .04,
                                    markups[buyer_type] + sum(changes) / len(changes))), 4)
    return {'round_id': result['round_id'], 'offer_count': len(offers),
            'offered_kg': sum(o['kg'] for o in offers if o['status'] != 'CANCELLED'), 'sold_kg': sold,
            'revenue_thb': round(revenue, 2), 'offers': offers, 'market_summary': result.get('market_summary', []),
            'markups_after': dict(markups)}


def main():
    if (ROOT / 'run-summary.json').exists():
        raise SystemExit('Run summary already exists. Use a separate run folder.')
    started = now()
    status, version = call('GET', '/v1/version')
    if status != 200 or version.get('mode') != 'sandbox':
        raise SystemExit('Sandbox version check failed')
    status, state = call('GET', '/v1/state')
    if status != 200 or state.get('team_id') != TEAM or state.get('market') != 'sandbox':
        raise SystemExit('T42 sandbox state check failed')
    status, calendar = call('GET', '/v1/calendar')
    if status != 200:
        raise SystemExit('Calendar unavailable')
    rules = calendar['rules']
    if state['phase'] == 'CLOSED':
        status, state = call('GET', '/v1/state')
        if status != 200 or state.get('team_id') != TEAM or state.get('phase') != 'CLOSED':
            raise SystemExit('State changed before reset')
        call('GET', '/v1/sandbox/reveal')
        status, state = call('POST', '/v1/sandbox/reset')
        if status not in (200, 201) or state.get('team_id') != TEAM:
            raise SystemExit('Reset did not produce a verified T42 state')
    expected = signature(state)
    if not expected:
        raise SystemExit('No live lots in attached game')
    original_lots = state['lots']
    values = {lot['lot_id']: grade_and_tv(rules, lot['sample'])[1] for lot in original_lots}
    markups = dict(MARKUPS)
    rounds, round_rfqs, handled = {}, {}, set()
    phase_key = None
    appraised = bool(state.get('appraisal_submitted'))
    tried_appraisal = False
    end = time.monotonic() + 1500
    interruption = None
    event('attached', initial_phase=state['phase'], initial_round=state.get('round'), rules=rules)
    print(f"Attached to T42 sandbox {state['phase']}, {rules['bag_kg']} kg per bag, rounds={rules['timeline']['rounds']}", flush=True)
    while time.monotonic() < end:
        phase = state['phase']
        round_id = (state.get('round') or {}).get('round_id')
        if (phase, round_id) != phase_key:
            phase_key = phase, round_id
            event('phase_observed', phase=phase, round_id=round_id, seconds_left=state.get('seconds_left'),
                  standings=state.get('standings'))
        appraised |= bool(state.get('appraisal_submitted'))
        if phase == 'APPRAISAL' and not appraised and not tried_appraisal and state.get('seconds_left', 0) > 4:
            tried_appraisal = True
            items = [{'lot_id': lot['lot_id'], 'grade': grade_and_tv(rules, lot['sample'])[0],
                      'est_value_per_kg': round(values[lot['lot_id']], 2)} for lot in original_lots]
            status, body = call('POST', '/v1/appraisals', {'items': items})
            appraised = status in (200, 201)
            event('appraisal_sent', status=status, items=items, response=body)

        result = state.get('last_results') or {}
        cleared = result.get('round_id')
        if cleared and cleared not in rounds:
            qmap = round_rfqs.get(cleared, {q['rfq_id']: q for q in result.get('market_summary', [])})
            row = summarize_round(result, qmap, values, markups, rules)
            rounds[cleared] = row
            event('round_cleared', **row)
            print(f"{cleared} cleared: {row['sold_kg']} kg, ฿{row['revenue_thb']:.2f}; markups {markups}", flush=True)

        if phase == 'ROUND_OPEN' and round_id:
            round_rfqs[round_id] = {q['rfq_id']: q for q in state['rfqs']}
            if round_id not in handled:
                handled.add(round_id)
                opened = state.get('my_open_offers') or []
                seconds = state.get('seconds_left', 0)
                if opened or seconds < 8:
                    event('round_skipped', round_id=round_id, reason='already_open_offers' if opened else 'late',
                          existing_offers=opened, seconds_left=seconds)
                else:
                    offers, metadata, eligible_counts = plan(state, rules, values, markups)
                    event('offers_planned', round_id=round_id, offers=offers, offer_metadata=metadata,
                          eligible_pair_counts=eligible_counts, inventory={lot['lot_id']: lot['kg_available'] for lot in state['lots']},
                          seconds_left=seconds, capacity_left_kg=state.get('capacity_left_kg'), markups=dict(markups))
                    if offers:
                        disposition, status, response, receipts = submit(round_id, offers, expected)
                        event('offers_submitted', round_id=round_id, disposition=disposition, status=status,
                              offers=offers, receipts=receipts, response=response)
                        print(f'{round_id} batch {disposition}: {sum(o["kg"] for o in offers)} kg, HTTP {status}', flush=True)

        if phase == 'CLOSED':
            break
        time.sleep(1.1)
        status, new_state = call('GET', '/v1/state')
        while status != 200 and time.monotonic() < end:
            time.sleep(3)
            status, new_state = call('GET', '/v1/state')
        if status != 200 or new_state.get('team_id') != TEAM or new_state.get('market') != 'sandbox':
            interruption = 'state_unavailable_or_wrong_market'
            break
        if signature(new_state) != expected:
            interruption = 'game_changed_before_close'
            break
        state = new_state

    reveal = None
    if state['phase'] == 'CLOSED':
        status, body = call('GET', '/v1/sandbox/reveal')
        if status == 200:
            reveal = body
    elif interruption is None:
        interruption = 'monitoring_deadline'
    summary = {'started_utc': started, 'finished_utc': now(), 'team_id': TEAM, 'market': 'sandbox', 'rules': rules,
               'rounds_total': rules['timeline']['rounds'], 'rounds_completed': len(rounds), 'appraisal_submitted': appraised,
               'opening_lots': [{**lot, 'estimate_per_kg': round(values[lot['lot_id']], 2)} for lot in original_lots],
               'rounds': list(rounds.values()), 'interrupted': interruption is not None, 'interruption': interruption,
               'final': {'state': state, 'standings': state.get('standings'), 'reveal': reveal},
               'strategy': {'name': 'buyer_type_adaptive_rules', 'opening_markups': MARKUPS, 'final_markups': markups}}
    tmp = ROOT / 'run-summary.json.tmp'
    tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(ROOT / 'run-summary.json')
    event('run_finished', rounds_completed=len(rounds), final_phase=state['phase'], interruption=interruption,
          standings=state.get('standings'))
    print(f'Run saved to {ROOT / "run-summary.json"}', flush=True)


if __name__ == '__main__':
    main()
