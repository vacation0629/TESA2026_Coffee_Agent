import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = 'http://161.246.199.191:8000'
KEY = os.environ.get('T42_API_KEY')
if not KEY:
    raise SystemExit('T42_API_KEY environment variable is required')
ROOT = Path(__file__).resolve().parent
API_LOG = ROOT / 'api-events.jsonl'
DECISION_LOG = ROOT / 'decisions.jsonl'
SUMMARY_JSON = ROOT / 'run-summary.json'
REPORT_MD = ROOT / 'full-run-report.md'
BAG = 60
PACE = 2.0
START_MARKUP = {'COMMERCIAL': 1.09, 'INSTANT': 1.04}
BUYER_BIAS = {'B3': 0.020, 'B4': 0.000, 'B5': 0.000, 'B6': 0.015}
FINAL_DISCOUNT = 0.14


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def local_stamp():
    return datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(timespec='seconds')


def append_jsonl(path, obj):
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n')


def api_call(method, path, payload=None, tries=5):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
    headers = {'Authorization': 'Bearer ' + KEY, 'Accept': 'application/json', 'User-Agent': 'T42-local-api-run/1.0'}
    if body is not None:
        headers['Content-Type'] = 'application/json'
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
        started = time.monotonic()
        status, response_headers, parsed = None, {}, None
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode('utf-8', 'replace')
                status = resp.status
                response_headers = dict(resp.headers)
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', 'replace')
            status = e.code
            response_headers = dict(e.headers)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            elapsed = round(time.monotonic() - started, 3)
            row = {'time_utc': now_utc(), 'elapsed_s': elapsed,
                   'request': {'method': method, 'path': path, 'json': payload},
                   'response': {'status': None, 'network_error': f'{type(e).__name__}: {str(e)[:300]}'}}
            append_jsonl(API_LOG, row)
            last = e
            if attempt + 1 < tries:
                time.sleep(min(8, 1 + attempt * 2))
                continue
            raise
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {'raw': raw[:4000]}
        elapsed = round(time.monotonic() - started, 3)
        row = {'time_utc': now_utc(), 'elapsed_s': elapsed,
               'request': {'method': method, 'path': path, 'json': payload},
               'response': {'status': status,
                            'headers': {k: v for k, v in response_headers.items()
                                        if k.lower() in ('retry-after', 'content-type')},
                            'json': parsed}}
        append_jsonl(API_LOG, row)
        last = (status, parsed)
        if (status == 429 or (status is not None and status >= 500)) and attempt + 1 < tries:
            wait = response_headers.get('Retry-After')
            try:
                wait = float(wait) if wait else 1 + attempt * 2
            except (TypeError, ValueError):
                wait = 1 + attempt * 2
            time.sleep(min(10, max(0.5, wait)))
            continue
        return status, parsed
    return last


def record(event, **fields):
    append_jsonl(DECISION_LOG, {'time_local': local_stamp(), 'time_utc': now_utc(), 'event': event, **fields})


def grade(rules, defect):
    for step in rules['defect_steps']:
        if defect <= step['max_defect_pct']:
            return step['grade'], step['step']
    step = rules['defect_steps'][-1]
    return step['grade'], step['step']


def tv_for(rules, sample):
    d, m, s = sample['defect_pct'], sample['moisture_pct'], sample['screen']
    g = (1 - d / 100) * grade(rules, d)[1]
    moisture = rules['moisture']
    if m <= moisture['ref']:
        mf = 1.0
    elif m <= moisture['hard_limit']:
        mf = ((1 - m / 100) / (1 - moisture['ref'] / 100)
              - moisture['penalty_per_pp'] * (m - moisture['ref']))
    else:
        mf = moisture['hard_factor']
    screens = {int(k): v for k, v in rules['screen_factors'].items()}
    sf = screens[min(max(int(s), min(screens)), max(screens))]
    return rules['p0'] * g * mf * sf


def eligible(lot, rfq):
    sample, spec = lot['sample'], rfq['spec']
    return (sample['defect_pct'] <= spec['max_defect_pct']
            and sample['moisture_pct'] <= spec['max_moisture_pct']
            and (spec['min_screen'] is None or sample['screen'] >= spec['min_screen']))


def markup_for(rfq, round_number, rounds_total, adjustments):
    progress = 0 if rounds_total <= 1 else (round_number - 1) / (rounds_total - 1)
    base = START_MARKUP[rfq['buyer_type']] + BUYER_BIAS.get(rfq.get('buyer_id'), 0.0)
    value = base - FINAL_DISCOUNT * progress + adjustments.get(rfq.get('buyer_id', rfq['buyer']), 0.0)
    return min(1.22, max(0.82, value))


def plan_offers(state, tv, rounds_total, adjustments):
    round_number = state['round']['number']
    rounds_left = max(1, rounds_total - round_number + 1)
    lots = state['lots']
    rfqs = state['rfqs']
    budget = {}
    for lot in lots:
        available_bags = lot['kg_available'] // BAG
        if available_bags <= 0:
            budget[lot['lot_id']] = 0
        elif rounds_left == 1:
            budget[lot['lot_id']] = available_bags
        else:
            budget[lot['lot_id']] = min(available_bags, max(1, math.ceil(available_bags * PACE / rounds_left)))
    rfq_left = {q['rfq_id']: q['kg'] // BAG for q in rfqs}
    eligible_map = {lot['lot_id']: [q for q in rfqs if eligible(lot, q)] for lot in lots}
    # Allocate scarce or narrowly eligible lots first, then split offers across RFQs (max 3 bags per pair).
    lot_order = sorted(lots, key=lambda lot: (len(eligible_map[lot['lot_id']]), -tv[lot['lot_id']]))
    offers, plan_notes = [], []
    for lot in lot_order:
        remaining = budget[lot['lot_id']]
        candidates = sorted(eligible_map[lot['lot_id']],
                            key=lambda q: (-markup_for(q, round_number, rounds_total, adjustments),
                                           -rfq_left[q['rfq_id']], q['rfq_id']))
        for q in candidates:
            if remaining <= 0:
                break
            bags = min(remaining, rfq_left[q['rfq_id']], 3)
            if bags <= 0:
                continue
            markup = markup_for(q, round_number, rounds_total, adjustments)
            price = round(markup * tv[lot['lot_id']], 2)
            offer = {'rfq_id': q['rfq_id'], 'lot_id': lot['lot_id'],
                     'kg': bags * BAG, 'price_per_kg': price}
            offers.append(offer)
            plan_notes.append({'rfq_id': q['rfq_id'], 'buyer': q['buyer'], 'buyer_id': q.get('buyer_id'),
                               'buyer_type': q['buyer_type'], 'lot_id': lot['lot_id'], 'bags': bags,
                               'tv_estimate': round(tv[lot['lot_id']], 2), 'markup': round(markup, 4),
                               'price_per_kg': price})
            remaining -= bags
            rfq_left[q['rfq_id']] -= bags
    return offers, plan_notes, budget


def render_report(summary):
    lines = [
        '# T42 Siam API sandbox trade run',
        '',
        f"- Started: {summary.get('started_local', 'unknown')} (Asia/Bangkok)",
        f"- Finished: {summary.get('finished_local', 'in progress')} (Asia/Bangkok)",
        f"- Market: `{summary.get('market', 'sandbox')}` · Team: `{summary.get('team_id', 'T42')}`",
        f"- Game: {summary.get('rounds_completed', 0)}/{summary.get('rounds_total', 6)} rounds completed",
        f"- Appraisal submitted: {summary.get('appraisal_submitted', False)}",
        '',
        '## Result',
        '',
    ]
    final = summary.get('final', {})
    standings = final.get('standings', {})
    score = (final.get('reveal') or {}).get('score', {})
    lines += [
        f"- Offer revenue: ฿{standings.get('revenue_thb', 0):,.2f}",
        f"- Sold: {standings.get('kg_sold', 0):,} kg ({standings.get('kg_sold', 0)//BAG} sacks)",
        f"- Remaining: {standings.get('kg_remaining', 0):,} kg ({standings.get('kg_remaining', 0)//BAG} sacks)",
        f"- Price realization (PR): {score.get('pr', 'not available')}",
        f"- Trading score: {score.get('pr_score', 'not available')} / 80",
        f"- Appraisal score: {score.get('appraisal_score', 'not available')} / 20",
        f"- Total score: {score.get('total', 'not available')}",
        '',
        '## Opening lots and appraisal',
        '',
        '| Lot | Sacks | Defects | Moisture | Screen | Estimated TV (฿/kg) | True TV (฿/kg) | Estimate error |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    lots = summary.get('opening_lots', [])
    reveal_lots = {lot['lot_id']: lot for lot in ((final.get('reveal') or {}).get('lots') or [])}
    for lot in lots:
        revealed = reveal_lots.get(lot['lot_id'], {})
        true_value = revealed.get('true_value_per_kg')
        est = lot.get('estimate_per_kg')
        error = '—' if not true_value or not est else f'{(est-true_value)/true_value:+.2%}'
        lines.append(f"| {lot['lot_id']} | {lot['kg_total']//BAG} | {lot['sample']['defect_pct']:.2f}% | {lot['sample']['moisture_pct']:.2f}% | {lot['sample']['screen']} | {est:.2f} | {true_value if true_value is not None else '—'} | {error} |")
    lines += ['', '## Round by round', '', '| Round | Offers | Offered sacks | Sold sacks | Revenue (฿) | Market bought sacks | Market paid range (฿/kg) |', '|---|---:|---:|---:|---:|---:|---:|']
    for row in summary.get('rounds', []):
        lines.append(f"| {row['round_id']} | {row['offer_count']} | {row['offered_kg']//BAG} | {row['sold_kg']//BAG} | {row['revenue_thb']:,.2f} | {row.get('market_bought_kg', 0)//BAG} | {row.get('market_price_range', '—')} |")
    lines += ['', '### T42 offers and outcomes', '']
    for row in summary.get('rounds', []):
        lines += [f"**{row['round_id']}**", '', '| Buyer | Type | RFQ | Lot | Offered sacks | Ask (฿/kg) | Markup | Status | Sold sacks | Revenue (฿) |', '|---|---|---|---|---:|---:|---:|---|---:|---:|']
        if row.get('offers'):
            for o in row['offers']:
                lines.append(f"| {o.get('buyer','?')} | {o.get('buyer_type','?')} | {o['rfq_id']} | {o['lot_id']} | {o['kg']//BAG} | {o['price_per_kg']:.2f} | {o.get('markup','—')} | {o.get('status','pending')} | {o.get('filled_kg',0)//BAG} | {o.get('revenue_thb',0):,.2f} |")
        else:
            lines.append('| — | — | — | — | 0 | — | — | No offer | 0 | 0.00 |')
        lines.append('')
    lines += ['## Buyer level market outcomes', '', 'Market summary prices aggregate all teams for each RFQ; they are not T42 only.', '', '| Buyer | Type | Requests | Wanted sacks | Bought sacks | Market offers | Paid range (฿/kg) |', '|---|---|---:|---:|---:|---:|---:|']
    for b in summary.get('buyers', []):
        lines.append(f"| {b['buyer']} | {b['buyer_type']} | {b['requests']} | {b['wanted_kg']//BAG} | {b['bought_kg']//BAG} | {b['offers']} | {b.get('price_min','—')}–{b.get('price_max','—')} (avg {b.get('price_avg','—')}) |")
    lines += ['', '## Strategy and data files', '',
        f"Pricing used the local **Premium then clear** schedule: starting multipliers Commercial {START_MARKUP['COMMERCIAL']:.2f}, Instant {START_MARKUP['INSTANT']:.2f}, then a linear discount up to {FINAL_DISCOUNT:.2f} by the final round. Buyer-specific adjustments used round outcomes (`ABOVE_LIMIT`, `OUTBID`, and full fills). Quantity was paced across remaining rounds and split across RFQs, with a maximum of 3 sacks per lot/RFQ offer.", '',
        f"- Full API request/response log: `{API_LOG.name}` (Authorization credentials excluded)",
        f"- Local decisions and round summaries: `{DECISION_LOG.name}`",
        f"- Machine-readable summary: `{SUMMARY_JSON.name}`", '']
    return '\n'.join(lines)


started_local = local_stamp()
record('run_start', market=BASE, team_id='T42', strategy='premium_then_clear_adaptive', pace=PACE,
       starting_markup=START_MARKUP, buyer_bias=BUYER_BIAS, final_discount=FINAL_DISCOUNT,
       api_log=API_LOG.name, decision_log=DECISION_LOG.name)

status, profile = api_call('GET', '/v1/profile')
if status != 200 or profile.get('team_id') != 'T42':
    raise SystemExit(f'Expected profile team T42; got HTTP {status}, {profile}')
print(f"Profile confirmed: {profile.get('team_id')} / {profile.get('team_name')} / {profile.get('university')}", flush=True)

status, version = api_call('GET', '/v1/version')
if status != 200 or version.get('mode') != 'sandbox':
    raise SystemExit(f'Expected sandbox mode; got HTTP {status}, {version}')
print('Sandbox API v1 confirmed.', flush=True)

status, before = api_call('GET', '/v1/state')
if status != 200 or before.get('team_id') != 'T42':
    raise SystemExit(f'Could not read T42 market state: HTTP {status}, {before}')
record('pre_reset_state', phase=before.get('phase'), round=before.get('round'),
       revenue=before.get('standings', {}).get('revenue_thb'), kg_sold=before.get('standings', {}).get('kg_sold'),
       appraisal_submitted=before.get('appraisal_submitted'),
       open_offers=len(before.get('my_open_offers') or []))
print(f"Pre-reset state: {before.get('phase')} {before.get('round')} · sold {before.get('standings',{}).get('kg_sold',0)} kg · appraised={before.get('appraisal_submitted')}", flush=True)

status, cal = api_call('GET', '/v1/calendar')
if status != 200:
    raise SystemExit(f'Could not read calendar rules: HTTP {status}, {cal}')
rules = cal['rules']
rounds_total = int(rules['timeline']['rounds'])

status, reset_state = api_call('POST', '/v1/sandbox/reset')
if status not in (200, 201):
    raise SystemExit(f'Sandbox reset failed: HTTP {status}, {reset_state}')
record('fresh_game_started', phase=reset_state.get('phase'), round=reset_state.get('round'),
       lots=reset_state.get('lots'), seconds_left=reset_state.get('seconds_left'))
print(f"Fresh game started: {reset_state.get('phase')} · {len(reset_state.get('lots',[]))} lots · {rounds_total} rounds", flush=True)

opening_state = reset_state
opening_lots = []
tv = {}
appraisal_submitted = False
acted_rounds = set()
seen_results = set()
buyer_adjustments = defaultdict(float)
round_meta = {}
round_results = []
market_rows_all = []


def ensure_appraisal(state):
    global appraisal_submitted, opening_lots, tv
    if state.get('phase') != 'APPRAISAL' or state.get('appraisal_submitted'):
        if state.get('appraisal_submitted'):
            appraisal_submitted = True
        return
    if not tv:
        tv = {lot['lot_id']: tv_for(rules, lot['sample']) for lot in state['lots']}
        opening_lots = [{**lot, 'estimate_per_kg': round(tv[lot['lot_id']], 2)} for lot in state['lots']]
    items = []
    for lot in state['lots']:
        g = grade(rules, lot['sample']['defect_pct'])[0]
        items.append({'lot_id': lot['lot_id'], 'grade': g, 'est_value_per_kg': round(tv[lot['lot_id']], 2)})
    status, answer = api_call('POST', '/v1/appraisals', {'items': items})
    record('appraisal_sent', status=status, items=items, response=answer)
    if status in (200, 201):
        appraisal_submitted = True
        print('Appraisal submitted:', ', '.join(f"{x['lot_id']} ฿{x['est_value_per_kg']:.2f}/kg" for x in items), flush=True)
    else:
        print(f'Appraisal submission failed: HTTP {status} {answer}', flush=True)


def process_result(res):
    rid = res.get('round_id')
    if not rid or rid in seen_results:
        return
    meta = round_meta.get(rid)
    if meta is None:
        return
    seen_results.add(rid)
    buyer_map = meta['buyers']
    offers = []
    sold_kg = revenue = 0
    for o in res.get('my_offers', []):
        q = buyer_map.get(o['rfq_id'], {})
        price = float(o.get('price_per_kg') or 0)
        filled = int(o.get('filled_kg') or 0)
        money = filled * price
        sold_kg += filled
        revenue += money
        ratio = round(price / tv[o['lot_id']], 4) if tv.get(o['lot_id']) else None
        offers.append({**o, 'buyer': q.get('buyer', '?'), 'buyer_id': q.get('buyer_id'),
                       'buyer_type': q.get('buyer_type', '?'), 'markup': ratio, 'revenue_thb': round(money, 2)})
        key = q.get('buyer_id') or q.get('buyer')
        if key:
            old = buyer_adjustments[key]
            if o.get('status') == 'ABOVE_LIMIT':
                buyer_adjustments[key] = max(-0.12, old - 0.05)
            elif o.get('status') == 'OUTBID':
                buyer_adjustments[key] = max(-0.12, old - 0.025)
            elif o.get('status') == 'ACCEPTED' and filled >= o.get('kg', 0):
                buyer_adjustments[key] = min(0.04, old + 0.005)
    market = res.get('market_summary') or []
    market_rows_all.extend(market)
    market_bought = sum(int(x.get('bought_kg') or 0) for x in market)
    prices = [float(x[k]) for x in market for k in ('price_min', 'price_max') if x.get(k) is not None]
    row = {'round_id': rid, 'offer_count': len(offers), 'offered_kg': sum(int(o.get('kg') or 0) for o in offers),
           'sold_kg': sold_kg, 'revenue_thb': round(revenue, 2), 'offers': offers,
           'market_summary': market, 'market_bought_kg': market_bought,
           'market_price_range': f"{min(prices):.2f}–{max(prices):.2f}" if prices else '—',
           'buyer_adjustments_after': dict(buyer_adjustments)}
    round_results.append(row)
    record('round_cleared', **row)
    print(f"{rid} cleared: T42 sold {sold_kg//BAG}/{sum(o.get('kg',0) for o in offers)//BAG} sacks for ฿{revenue:,.2f}; market bought {market_bought//BAG} sacks", flush=True)


# Reset response normally enters SETUP, then APPRAISAL. Poll state once per second, below the API limit.
last_phase = reset_state.get('phase')
last_round_display = None
state = reset_state
reset_last = (reset_state.get('last_results') or {}).get('round_id')
if reset_last:
    seen_results.add(reset_last)
while True:
    if state.get('phase') == 'APPRAISAL' and not state.get('appraisal_submitted'):
        ensure_appraisal(state)
    elif state.get('appraisal_submitted'):
        appraisal_submitted = True
        if not tv and state.get('lots'):
            tv = {lot['lot_id']: tv_for(rules, lot['sample']) for lot in state['lots']}
            opening_lots = [{**lot, 'estimate_per_kg': round(tv[lot['lot_id']], 2)} for lot in state['lots']]

    process_result(state.get('last_results') or {})

    if state.get('phase') == 'ROUND_OPEN' and state.get('round'):
        rnd = state['round']
        rid = rnd['round_id']
        if rid not in acted_rounds:
            if not tv:
                tv = {lot['lot_id']: tv_for(rules, lot['sample']) for lot in state.get('lots', [])}
                opening_lots = [{**lot, 'estimate_per_kg': round(tv[lot['lot_id']], 2)} for lot in state.get('lots', [])]
            rfq_map = {q['rfq_id']: q for q in state.get('rfqs', [])}
            round_meta[rid] = {'buyers': rfq_map, 'round': rnd}
            offers, plan_notes, budget = plan_offers(state, tv, rounds_total, buyer_adjustments)
            record('offers_planned', round_id=rid, number=rnd.get('number'), seconds_left=state.get('seconds_left'),
                   lot_budget_bags=budget, buyer_adjustments=dict(buyer_adjustments), offers=plan_notes)
            if offers:
                status, response = api_call('POST', '/v1/offers:batch', {'offers': offers, 'replace_existing': True})
            else:
                status, response = 200, {'status': 'NO_OFFERS'}
            acted_rounds.add(rid)
            record('offers_submitted', round_id=rid, status=status, offers=offers, response=response)
            offered = sum(x['kg'] for x in offers)
            print(f"{rid} ({rnd['number']}/{rnd['of']}) offer plan: {len(offers)} offers, {offered//BAG} sacks, HTTP {status}; {state.get('seconds_left',0):.0f}s left", flush=True)
            for p in plan_notes:
                print(f"  {p['buyer']} {p['rfq_id']} <- {p['lot_id']} {p['bags']} sacks @ ฿{p['price_per_kg']:.2f}/kg (x{p['markup']:.3f})", flush=True)
            if status >= 400:
                print('  API rejected batch:', json.dumps(response, ensure_ascii=False), flush=True)

    if state.get('phase') == 'CLOSED':
        process_result(state.get('last_results') or {})
        break
    if state.get('phase') != last_phase or (state.get('round') or {}).get('round_id') != last_round_display:
        last_phase = state.get('phase')
        last_round_display = (state.get('round') or {}).get('round_id')
        record('phase_observed', phase=last_phase, round=state.get('round'), seconds_left=state.get('seconds_left'),
               standings=state.get('standings'))
        print(f"Phase: {last_phase} {last_round_display or ''} · {state.get('seconds_left')}s", flush=True)
    time.sleep(1.0)
    status, next_state = api_call('GET', '/v1/state')
    if status != 200:
        record('state_read_error', status=status, response=next_state)
        print(f'State read failed HTTP {status}: {next_state}', flush=True)
        time.sleep(2)
        continue
    state = next_state

# Final captures after close.
final_state_status, final_state = api_call('GET', '/v1/state')
standings_status, final_standings = api_call('GET', '/v1/standings')
reveal_status, reveal = api_call('GET', '/v1/sandbox/reveal')
leaderboard_status, leaderboard = api_call('GET', '/v1/leaderboard')
final = {'state': final_state if final_state_status == 200 else {'http_status': final_state_status, 'body': final_state},
         'standings': (final_state.get('standings') if final_state_status == 200 else None),
         'standings_endpoint': final_standings if standings_status == 200 else {'http_status': standings_status, 'body': final_standings},
         'reveal': reveal if reveal_status == 200 else {'http_status': reveal_status, 'body': reveal},
         'leaderboard': leaderboard if leaderboard_status == 200 else {'http_status': leaderboard_status, 'body': leaderboard}}

# Aggregate the published market-summary rows by named buyer across captured rounds.
buyer_agg = {}
for m in market_rows_all:
    name = m.get('buyer', '?')
    b = buyer_agg.setdefault(name, {'buyer': name, 'buyer_type': m.get('buyer_type', '?'), 'requests': 0,
                                    'wanted_kg': 0, 'bought_kg': 0, 'offers': 0, 'weighted_price': 0.0,
                                    'price_weight_kg': 0, 'price_min': None, 'price_max': None})
    b['requests'] += 1
    b['wanted_kg'] += int(m.get('wanted_kg') or 0)
    b['bought_kg'] += int(m.get('bought_kg') or 0)
    b['offers'] += int(m.get('offers') or 0)
    if m.get('price_avg') is not None and m.get('bought_kg'):
        b['weighted_price'] += float(m['price_avg']) * int(m['bought_kg'])
        b['price_weight_kg'] += int(m['bought_kg'])
    for k in ('price_min', 'price_max'):
        if m.get(k) is not None:
            if k == 'price_min': b[k] = float(m[k]) if b[k] is None else min(b[k], float(m[k]))
            else: b[k] = float(m[k]) if b[k] is None else max(b[k], float(m[k]))
for b in buyer_agg.values():
    b['price_avg'] = round(b.pop('weighted_price') / b.pop('price_weight_kg'), 2) if b['price_weight_kg'] else None
    b.pop('price_weight_kg', None)

summary = {'started_local': started_local, 'finished_local': local_stamp(), 'market': 'sandbox', 'team_id': 'T42',
           'team_profile': profile, 'rounds_total': rounds_total, 'rounds_completed': len(round_results),
           'appraisal_submitted': appraisal_submitted, 'opening_lots': opening_lots,
           'rounds': round_results, 'buyers': sorted(buyer_agg.values(), key=lambda x: x['buyer']),
           'final': final, 'strategy': {'name': 'premium_then_clear_adaptive', 'pace': PACE,
              'starting_markup': START_MARKUP, 'buyer_bias': BUYER_BIAS, 'final_discount': FINAL_DISCOUNT,
              'adjustments': dict(buyer_adjustments)},
           'files': {'api_log': API_LOG.name, 'decisions': DECISION_LOG.name, 'summary': SUMMARY_JSON.name, 'report': REPORT_MD.name}}
SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
REPORT_MD.write_text(render_report(summary), encoding='utf-8')
record('run_finished', rounds_completed=len(round_results), appraisal_submitted=appraisal_submitted,
       revenue_thb=(final.get('standings') or {}).get('revenue_thb'), kg_sold=(final.get('standings') or {}).get('kg_sold'),
       reveal_status=reveal_status)
print('\nRUN COMPLETE', flush=True)
print(f"Rounds captured: {len(round_results)}/{rounds_total} · T42 revenue: ฿{(final.get('standings') or {}).get('revenue_thb',0):,.2f}", flush=True)
print(f'Report: {REPORT_MD}', flush=True)
print(f'API log: {API_LOG}', flush=True)
