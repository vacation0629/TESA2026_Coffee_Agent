"""Verify documented T42 sandbox operations alongside the trading run."""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BASE = 'http://161.246.199.191:8000'
KEY = os.environ['T42_API_KEY']
LOG = ROOT / 'api-verification.jsonl'


def record(**row):
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'utc': datetime.now(timezone.utc).isoformat(), **row}, ensure_ascii=False) + '\n')


def call(method, route, payload=None, *, authenticated=True):
    time.sleep(0.4)
    headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}
    if authenticated:
        headers['Authorization'] = f'Bearer {KEY}'
    request = urllib.request.Request(BASE + '/v1/' + route, method=method, headers=headers,
                                    data=None if payload is None else json.dumps(payload).encode())
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as response:
        status, raw = response.code, response.read()
    except (OSError, TimeoutError) as error:
        record(method=method, route=route, request=payload, transport_error=str(error).replace(KEY, '[redacted]'))
        return None, {}
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        body = {'text': raw.decode(errors='replace')[:1000]}
    record(method=method, route=route, request=payload, status=status, response=body,
           authenticated=authenticated)
    return status, body


def check(name, passed, **details):
    record(check=name, passed=bool(passed), **details)
    print(f'{name}: {"PASS" if passed else "CHECK"} {details}', flush=True)


def compatible(lot, rfq):
    sample, spec = lot['sample'], rfq['spec']
    return (sample['defect_pct'] <= spec['max_defect_pct'] and
            sample['moisture_pct'] <= spec['max_moisture_pct'] and
            (spec['min_screen'] is None or sample['screen'] >= spec['min_screen']))


def verify_offer_lifecycle(state, bag, estimate):
    existing = state['my_open_offers']
    used = {(o['lot_id'], o['rfq_id']) for o in existing}
    pair = next(((lot, rfq) for lot in state['lots'] for rfq in state['rfqs']
                 if lot['kg_available'] >= bag and rfq['kg'] >= bag
                 and (lot['lot_id'], rfq['rfq_id']) not in used and compatible(lot, rfq)), None)
    if pair is None or (state['capacity_left_kg'] is not None and state['capacity_left_kg'] < bag):
        return False
    lot, rfq = pair
    lot_id = lot['lot_id']
    offer = {'lot_id': lot_id, 'rfq_id': rfq['rfq_id'], 'kg': bag, 'price_per_kg': estimate[lot_id]}
    status, created = call('POST', 'offers', offer)
    offer_id = created.get('offer_id')
    if not offer_id:
        check('single offer created', False, status=status)
        return True
    path = f'offers/{offer_id}'
    new_price = round(offer['price_per_kg'] + .50, 2)
    try:
        after_create = call('GET', 'state')[1]
        available_after = next((x['kg_available'] for x in after_create.get('lots', []) if x['lot_id'] == lot_id), None)
        check('single offer reserved one bag', status == 201 and available_after == lot['kg_available'] - bag,
              offer_id=offer_id, available_before=lot['kg_available'], available_after=available_after)
        edit_status, _ = call('PUT', path, {'price_per_kg': new_price})
        listed = call('GET', 'state')[1].get('my_open_offers', [])
        check('offer edit visible in state', edit_status == 200 and any(
            o['offer_id'] == offer_id and o['price_per_kg'] == new_price for o in listed),
            offer_id=offer_id, initial=offer['price_per_kg'], edited=new_price)
    finally:
        deleted_status, _ = call('DELETE', path)
        after_delete = call('GET', 'state')[1]
        remaining = {x['offer_id'] for x in after_delete.get('my_open_offers', [])}
        available = next((x['kg_available'] for x in after_delete.get('lots', []) if x['lot_id'] == lot_id), None)
        check('cancel restored stock and kept trade offers', deleted_status in (200, 204) and
              remaining == {o['offer_id'] for o in existing} and available == lot['kg_available'],
              offer_id=offer_id, available=available, http=deleted_status)
    return True


def main():
    status, version = call('GET', 'version', authenticated=False)
    check('public sandbox version', status == 200 and version.get('mode') == 'sandbox')
    status, profile = call('GET', 'profile')
    if status != 200 or profile.get('team_id') != 'T42' or version.get('mode') != 'sandbox':
        raise SystemExit('Expected T42 sandbox')
    identity = {k: profile[k] for k in ('team_name', 'university')}
    posted, _ = call('POST', 'profile', identity)
    status, current = call('GET', 'profile')
    check('profile persisted on same value save', posted in (200, 201) and status == 200 and
          all(current.get(k) == v for k, v in identity.items()), post_status=posted)
    rules = call('GET', 'calendar')[1]['rules']
    state = call('GET', 'state')[1]
    if state.get('phase') != 'CLOSED':
        status, early_reveal = call('GET', 'sandbox/reveal')
        check('reveal waits for close', status == 409, error=early_reveal.get('error', {}).get('code'))
    status, appraisals = call('GET', 'appraisals')
    items = appraisals.get('items') or {}
    if isinstance(items, list):
        items = {x['lot_id']: x for x in items}
    estimate = {lot: x['est_value_per_kg'] for lot, x in items.items()}
    check('appraisal readback has one value per lot', status == 200 and appraisals.get('submitted') and
          estimate.keys() == {x['lot_id'] for x in state['lots']}, estimates=estimate)
    for route in ('lots', 'rfqs', 'offers', 'results', 'standings', 'leaderboard'):
        call('GET', route)

    deadline = time.monotonic() + 360
    while time.monotonic() < deadline:
        _, state = call('GET', 'state')
        phase = state.get('phase')
        if phase == 'CLOSED':
            break
        result = state.get('last_results') or {}
        if result.get('round_id') and not getattr(main, 'history_checked', False):
            status, history = call('GET', f"results?round={result['round_id']}")
            check('explicit round history matches state', status == 200 and history == result,
                  round_id=result['round_id'], http=status)
            main.history_checked = True
        if phase == 'ROUND_OPEN' and state.get('seconds_left', 0) > 45:
            if not getattr(main, 'rfqs_checked', False):
                status, result = call('GET', 'rfqs')
                rows = result.get('rfqs') if isinstance(result, dict) else result
                check('open RFQs match state', status == 200 and rows == state['rfqs'], http=status)
                main.rfqs_checked = True
            if state.get('my_open_offers') and estimate and not getattr(main, 'lifecycle_checked', False):
                main.lifecycle_checked = verify_offer_lifecycle(state, rules['bag_kg'], estimate)
        if getattr(main, 'history_checked', False) and getattr(main, 'lifecycle_checked', False):
            return
        time.sleep(5)


if __name__ == '__main__':
    main()
