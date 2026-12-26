"""Summarize actual cleared RFQs from the T42 API run and two browser captures."""

import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


OUT = Path(__file__).resolve().parent
NOTEBOOKS = OUT.parent.parent
ROOT = NOTEBOOKS.parent.parent
RUN_ID = 'T42-20261117-233917'
BAG_KG = 60


def read_jsonl(path):
    lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
    return [json.loads(line) for line in lines if line.endswith('\n')]


def current_data():
    folders = [OUT.parent / RUN_ID, NOTEBOOKS / f'api-test-{RUN_ID}']
    for _ in range(2):
        for folder in folders:
            try:
                events = read_jsonl(folder / 'api-events.jsonl')
                decisions = read_jsonl(folder / 'decisions.jsonl')
                break
            except FileNotFoundError:
                continue
        else:
            continue
        break
    else:
        raise FileNotFoundError(RUN_ID)

    reset = max(i for i, event in enumerate(events)
                if event['request']['path'] == '/v1/sandbox/reset' and event['response']['status'] in (200, 201))
    requests = {}
    for event in events[reset + 1:]:
        body = event['response'].get('json') or {}
        for rfq in body.get('rfqs', []):
            requests[rfq['rfq_id']] = rfq

    rows = []
    own = []
    for decision in decisions:
        if decision['event'] != 'round_cleared':
            continue
        for offer in decision['offers']:
            if offer.get('status') != 'CANCELLED':
                own.append(offer)
        for result in decision['market_summary']:
            rfq_id = result['rfq_id']
            request = requests[rfq_id]
            assert request['kg'] == result['wanted_kg'] and request['buyer'] == result['buyer'], rfq_id
            rows.append({'run': 'API run', 'round': int(decision['round_id'][1:]),
                         'buyer_id': request['buyer_id'], **result})
    opening = next(x['lots'] for x in decisions if x['event'] == 'fresh_game_started')
    signature = [(lot['kg_total'] // BAG_KG, lot['sample']['moisture_pct'],
                  lot['sample']['defect_pct'], lot['sample']['screen']) for lot in opening]
    return rows, own, signature


def historical_data(name, label):
    path = ROOT / 'analysis' / f'coffee-market-{name}-run.json'
    capture = json.loads(path.read_text(encoding='utf-8'))
    rows = []
    for round_data in capture['rounds']:
        for request, result in zip(round_data['requests'], round_data['market'], strict=True):
            rfq, buyer, buyer_type, wanted = request[:4]
            assert [buyer, buyer_type, wanted] == result[:3], (path.name, rfq)
            bought, offers = result[3:5]
            low, high, mean = result[5:8] if len(result) >= 8 else (None, None, None)
            rows.append({'run': label, 'round': round_data['round'], 'rfq_id': rfq,
                         'buyer_id': f'B{buyer}', 'buyer': f'{buyer} {capture["buyers"][buyer].removeprefix(buyer + " ")}',
                         'buyer_type': buyer_type.upper(), 'wanted_kg': wanted * BAG_KG, 'bought_kg': bought * BAG_KG,
                         'offers': offers, 'price_min': low, 'price_max': high, 'price_avg': mean})
    return rows, capture['lots']


def stats(rows):
    priced = [row for row in rows if row['bought_kg'] and row['price_avg'] is not None]
    bought_priced = sum(row['bought_kg'] for row in priced)
    widths = [round(row['price_max'] - row['price_min'], 2) for row in priced]
    return {
        'count': len(rows),
        'wanted': sum(row['wanted_kg'] for row in rows),
        'bought': sum(row['bought_kg'] for row in rows),
        'no_fill': sum(not row['bought_kg'] for row in rows),
        'high': max((row['price_max'] for row in priced), default=None),
        'low': min((row['price_min'] for row in priced), default=None),
        'weighted_avg': sum(row['bought_kg'] * row['price_avg'] for row in priced) / bought_priced if bought_priced else None,
        'rfq_avg': sum(row['price_avg'] for row in priced) / len(priced) if priced else None,
        'median_width': median(widths) if widths else None,
    }


def money(value):
    return '—' if value is None else f'{value:.2f}'


def data_line(label, a):
    return (f'| {label} | {a["bought"] // BAG_KG}/{a["wanted"] // BAG_KG} | {a["no_fill"]}/{a["count"]} | '
            f'{money(a["low"])} | {money(a["weighted_avg"])} | {money(a["high"])} | '
            f'{money(a["rfq_avg"])} | {money(a["median_width"])} |')


def main():
    current, own, stock = current_data()
    repeat, repeat_lots = historical_data('new', 'Browser repeat')
    older, older_lots = historical_data('prior', 'Earlier browser run')
    for row in current + repeat + older:
        low, high, mean = (row[k] for k in ('price_min', 'price_max', 'price_avg'))
        assert (row['bought_kg'] == 0 and low is None and mean is None and high is None
                or row['bought_kg'] > 0 and None not in (low, mean, high) and low <= mean <= high), row
        row['price_width'] = round(high - low, 2) if high is not None else None
        row['fill_rate'] = round(row['bought_kg'] / row['wanted_kg'], 6)
    columns = ['run', 'round', 'rfq_id', 'buyer_id', 'buyer', 'buyer_type', 'wanted_kg', 'bought_kg',
               'fill_rate', 'offers', 'price_min', 'price_avg', 'price_max', 'price_width']
    with (OUT / 'rfq-market-prices.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(current + repeat + older)

    round_numbers = sorted({r['round'] for r in current})
    a = stats(current)
    largest = sorted((r for r in current if r['price_width'] is not None),
                     key=lambda r: r['price_width'], reverse=True)[:5]
    no_offer = sum(r['bought_kg'] == 0 and r['offers'] == 0 for r in current)
    rejected = a['no_fill'] - no_offer
    layout = {(r['rfq_id'], r['buyer_id'], r['buyer_type'], r['wanted_kg']) for r in current}
    repeat_layout = {(r['rfq_id'], r['buyer_id'], r['buyer_type'], r['wanted_kg'])
                     for r in repeat if r['round'] in round_numbers}
    older_layout = {(r['rfq_id'], r['buyer_id'], r['buyer_type'], r['wanted_kg'])
                    for r in older if r['round'] in round_numbers}
    repeat_stock = [(r['sacks'], r['m'], r['d'], r['screen']) for r in repeat_lots]
    repeat_by_slot = {(r['rfq_id'], r['buyer_id'], r['buyer_type'], r['wanted_kg']): r for r in repeat}
    comparable = [(r, repeat_by_slot[k]) for r in current
                  if (k := (r['rfq_id'], r['buyer_id'], r['buyer_type'], r['wanted_kg'])) in repeat_by_slot
                  and r['price_avg'] is not None and repeat_by_slot[k]['price_avg'] is not None]
    mean_abs_price_diff = (sum(abs(live['price_avg'] - other['price_avg']) for live, other in comparable)
                           / len(comparable)) if comparable else None
    group_cols = ('| Slice | Bought/wanted sacks | No fill/RFQs | Low | Wtd avg | High | '
                  'Equal RFQ avg | Median RFQ spread |')
    divider = '|---|---:|---:|---:|---:|---:|---:|---:|'
    report = [
        '# Actual RFQ prices and fills', '',
        f'The API run had {a["count"]} settled RFQs in {len(round_numbers)} rounds. Buyers filled '
        f'{a["bought"] / a["wanted"]:.1%} of asked weight. The volume-weighted paid average was '
        f'฿{a["weighted_avg"]:.2f}/kg, and the pooled paid range was ฿{a["low"]:.2f}–{a["high"]:.2f}/kg.', '',
        f'{a["no_fill"]} RFQs had no paid price. {no_offer} had no offers and {rejected} had at least one offer. '
        'The API gives no losing-offer prices or per-RFQ buyer caps. A blank is a missing paid observation, '
        'and the high is the largest price actually paid.', '',
        '## By round', '', group_cols, divider,
    ]
    for n in round_numbers:
        report.append(data_line(f'R{n}', stats([r for r in current if r['round'] == n])))
    report.append(data_line('All rounds', a))
    report += ['', 'Prices in THB/kg. Low and high pool all paid RFQ extrema in a slice. '
               'Wtd avg weights the API RFQ average by bought kg. Equal RFQ avg gives one vote to each RFQ that traded. '
               'Median RFQ spread is the median of each paid RFQ’s own high minus low. '
               'A zero spread can reflect a single recorded price.', '',
               '## By buyer class and buyer', '', group_cols, divider]
    by_type = defaultdict(list)
    by_buyer = defaultdict(list)
    for r in current:
        by_type[r['buyer_type']].append(r)
        by_buyer[r['buyer_id']].append(r)
    for kind, rows in sorted(by_type.items()):
        report.append(data_line(f'**{kind}**', stats(rows)))
        for key, rows in sorted(by_buyer.items()):
            if rows[0]['buyer_type'] == kind:
                report.append(data_line(f'{key} · {rows[0]["buyer"]}', stats(rows)))
    report += ['', 'Different buyers may have bought different mixes of lots. These averages describe the prices paid '
               'in the recorded fills.', '',
               '### Buyer classes by round', '', group_cols, divider]
    for n in round_numbers:
        for kind, rows in sorted(by_type.items()):
            in_round = [r for r in rows if r['round'] == n]
            if in_round:
                report.append(data_line(f'R{n} · {kind}', stats(in_round)))
    report += ['',
               '## Widest price spreads within an RFQ', '',
               '| RFQ | Buyer | Sacks bought | Low | Wtd avg | High | Spread |',
               '|---|---|---:|---:|---:|---:|---:|']
    for row in largest:
        report.append(f'| {row["rfq_id"]} | {row["buyer"]} | {row["bought_kg"] // BAG_KG} | '
                      f'{row["price_min"]:.2f} | {row["price_avg"]:.2f} | {row["price_max"]:.2f} | '
                      f'{row["price_width"]:.2f} |')
    report += ['', '## Historical comparison', '',
               f'- The browser repeat shares {len(layout & repeat_layout)}/{len(layout)} cleared RFQ layouts with the API run '
               f'(same RFQ ID, buyer ID/type and wanted bags). Opening stock and sample values match: {stock == repeat_stock}.',
               f'- The earlier browser run shares {len(layout & older_layout)}/{len(layout)} RFQ layouts. '
               f'Its opening bag counts were {", ".join(str(x["sacks"]) for x in older_lots)}. '
               'Use this run as a different market layout. Treat the browser repeat as a matched scenario.',
               f'- {len(comparable)} matched RFQs traded in both the API run and the browser repeat. '
               f'Their paid averages differed by ฿{money(mean_abs_price_diff)}/kg on average in absolute terms.',
               '', '| Round | API Wtd avg | Browser repeat Wtd avg | Earlier browser Wtd avg |',
               '|---|---:|---:|---:|']
    for n in round_numbers:
        means = [money(stats([r for r in run if r['round'] == n])['weighted_avg'])
                 for run in (current, repeat, older)]
        report.append(f'| R{n} | ' + ' | '.join(means) + ' |')

    same_lot = defaultdict(list)
    for o in own:
        same_lot[o['lot_id'], o['buyer']].append(o)
    report += ['', '## T42 offers by lot and buyer', '',
               '| Lot | Buyer | Bought sacks | Paid range | Lowest ABOVE_LIMIT ask |',
               '|---|---|---:|---:|---:|']
    for (lot, buyer), offers in sorted(same_lot.items()):
        paid = [r['price_per_kg'] for r in offers if r['filled_kg']]
        rejected_asks = [r['price_per_kg'] for r in offers if r['status'] == 'ABOVE_LIMIT']
        paid_range = f'{min(paid):.2f}–{max(paid):.2f}' if paid else '—'
        report.append(f'| {lot} | {buyer} | {sum(r["filled_kg"] for r in offers) // BAG_KG} | '
                      f'{paid_range} | {money(min(rejected_asks, default=None))} |')
    report += ['', 'An ABOVE_LIMIT ask is evidence about the particular lot and RFQ at that price. '
               'A fill is an observed paid ask. Buyer rankings can change with the RFQ and lot.', '',
               '## Sources', '',
               '- [One row per settled RFQ across the three observed runs](rfq-market-prices.csv).',
               f'- API results from `{RUN_ID}/decisions.jsonl` and request metadata from `api-events.jsonl` after reset.',
               '- Browser results from `analysis/coffee-market-new-run.json` and `analysis/coffee-market-prior-run.json`. ',
               '- API RFQ averages are documented as weighted by kg in `เรียกตลาดด้วย-Python.ipynb`. '
               'Published means are rounded at source, so recomputed aggregates are approximate.', '']
    (OUT / 'rfq-range-analysis.md').write_text('\n'.join(report), encoding='utf-8')
    print(f'API RFQs={len(current)}, browser repeat RFQs={len(repeat)}, earlier browser RFQs={len(older)}')


if __name__ == '__main__':
    main()
