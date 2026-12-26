"""Compare cleared T42 sale value with submitted appraisals for the same weight."""

import argparse
import json
import time
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'run-conclusion.md'
ZERO = Decimal('0')
BAG_KG = 60


def dec(value):
    return Decimal(str(value))


def money(value):
    return '—' if value is None else f'฿{value:,.2f}'


def signed_money(value):
    if value is None:
        return '—'
    sign = '−' if value < 0 else '+' if value else ''
    return f'{sign}฿{abs(value):,.2f}'


def percent(value):
    return '—' if value is None else f'{value:+.2%}'.replace('-', '−')


def delta(actual, expected):
    return None if expected is None else actual - expected


def sum_known(values):
    total = ZERO
    for value in values:
        if value is None:
            return None
        total += value
    return total


def appraisal_items(result):
    items = result.get('items') or {}
    if isinstance(items, list):
        items = {item['lot_id']: item for item in items}
    return {lot: dec(item['est_value_per_kg']) for lot, item in items.items()
            if isinstance(item, dict) and item.get('est_value_per_kg') is not None}


def recorded_appraisals(summary, folder):
    reveal = summary['final'].get('reveal') or {}
    revealed = appraisal_items({'items': {r['lot_id']: r.get('your_estimate') for r in reveal.get('lots', [])}})
    items = {}
    for line in (folder / 'api-events.jsonl').read_text(encoding='utf-8').splitlines():
        event = json.loads(line)
        request, response = event['request'], event['response']
        if request['path'] == '/v1/appraisals' and response.get('status') in (200, 201):
            items.update(appraisal_items(response.get('json') or {}))
    discrepancies = [f'{lot} appraisal in the submission response ({money(items[lot])}) differed from '
                     f'closeout readback ({money(revealed[lot])})'
                     for lot in items.keys() & revealed.keys() if items[lot] != revealed[lot]]
    return {**items, **revealed}, discrepancies


@dataclass
class Lot:
    lot_id: str
    opening_kg: int
    sold_kg: int
    appraisal: Decimal | None
    actual: Decimal

    @property
    def expected(self):
        if not self.sold_kg:
            return ZERO
        return self.appraisal * self.sold_kg if self.appraisal is not None else None

    @property
    def stock_value(self):
        return self.appraisal * self.opening_kg if self.appraisal is not None else None


@dataclass
class RoundSale:
    kg: int
    expected: Decimal | None
    actual: Decimal


@dataclass
class Run:
    folder: Path
    finished: str
    lots: list[Lot]
    rounds: dict[str, RoundSale]
    market_by_round: dict[str, list[dict]]
    rounds_total: int
    interrupted: bool
    salvage: Decimal | None
    discrepancies: list[str]

    @property
    def kg(self):
        return sum(lot.sold_kg for lot in self.lots)

    @property
    def opening_kg(self):
        return sum(lot.opening_kg for lot in self.lots)

    @property
    def expected(self):
        return sum_known(lot.expected for lot in self.lots)

    @property
    def actual(self):
        return sum(lot.actual for lot in self.lots)

    @property
    def stock_value(self):
        return sum_known(lot.stock_value for lot in self.lots)


def load_run(path, summary):
    final = summary['final']
    appraisals, discrepancies = recorded_appraisals(summary, path.parent)
    filled = defaultdict(int)
    revenues = defaultdict(lambda: ZERO)
    rounds = {}
    for round_data in summary['rounds']:
        round_kg = 0
        round_actual = ZERO
        round_expected = ZERO
        for offer in round_data['offers']:
            kg = offer['filled_kg']
            if kg:
                lot_id = offer['lot_id']
                revenue = kg * dec(offer['price_per_kg'])
                filled[lot_id] += kg
                revenues[lot_id] += revenue
                round_kg += kg
                round_actual += revenue
                appraisal = appraisals.get(lot_id)
                round_expected = (round_expected + kg * appraisal
                                  if round_expected is not None and appraisal is not None else None)
        rounds[round_data['round_id']] = RoundSale(round_kg, round_expected, round_actual)
    lots = [Lot(row['lot_id'], row['kg_total'], filled[row['lot_id']], appraisals.get(row['lot_id']),
                revenues[row['lot_id']]) for row in summary['opening_lots']]
    known = {lot.lot_id for lot in lots}
    for lot in sorted(set(filled) - known):
        discrepancies.append(f'{lot} has fills but no opening inventory record')
        lots.append(Lot(lot, 0, filled[lot], appraisals.get(lot), revenues[lot]))

    standings = final.get('standings') or {}
    sold_kg = sum(lot.sold_kg for lot in lots)
    actual = sum(lot.actual for lot in lots)
    if 'kg_sold' in standings and standings['kg_sold'] != sold_kg:
        discrepancies.append(f'Team standings show {standings["kg_sold"]:,} kg sold, while captured fills total {sold_kg:,} kg')
    if 'revenue_thb' in standings and abs(dec(standings['revenue_thb']) - actual) > Decimal('0.01'):
        discrepancies.append(f'Team standings show {money(dec(standings["revenue_thb"]))}, '
                             f'while captured fills total {money(actual)}')
    missing = [lot.lot_id for lot in lots if lot.appraisal is None and lot.sold_kg]
    if missing:
        discrepancies.append('Submitted appraisal missing for sold lots ' + ', '.join(missing))

    final_state = final.get('state') or {}
    reveal_lots = (final.get('reveal') or {}).get('lots') or []
    value_by_lot = {r['lot_id']: dec(r['true_value_per_kg']) for r in reveal_lots
                    if r.get('true_value_per_kg') is not None}
    leftovers = [r for r in final_state.get('lots', []) if r['kg_remaining']]
    ratio = final_state.get('salvage_ratio')
    salvage = None
    if reveal_lots and ratio is not None and all(r['lot_id'] in value_by_lot for r in leftovers):
        salvage = dec(ratio) * sum((r['kg_remaining'] * value_by_lot[r['lot_id']] for r in leftovers), ZERO)

    market = {r['round_id']: r.get('market_summary', []) for r in summary['rounds']}
    return Run(path.parent, summary['finished_local'], lots, rounds, market, summary['rounds_total'],
               bool(summary.get('interrupted')), salvage, discrepancies)


def recorded_runs():
    result = []
    for path in ROOT.glob('T42-*/run-summary.json'):
        try:
            summary = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError:
            continue
        complete = summary.get('rounds_completed') == summary.get('rounds_total')
        if not summary.get('finished_local') or not (complete or summary.get('interrupted')):
            continue
        result.append(load_run(path, summary))
    return sorted(result, key=lambda run: run.finished)


def comparison_line(label, kg, opening_kg, expected, actual, *, show_appraisal_rate=False):
    diff = delta(actual, expected)
    cells = [label, f'{dec(kg) / BAG_KG:,g} / {dec(opening_kg) / BAG_KG:,g}', money(expected)]
    if show_appraisal_rate:
        cells.append(money(expected / kg if kg and expected is not None else None))
    cells += [money(actual), money(actual / kg if kg else None), signed_money(diff),
              percent(diff / expected if expected else None)]
    return '| ' + ' | '.join(cells) + ' |'


def round_cell(sale):
    if not sale.kg:
        return '—'
    diff = (sale.actual - sale.expected) / sale.expected if sale.expected else None
    bags = dec(sale.kg) / BAG_KG
    unit = 'bag' if bags == 1 else 'bags'
    return f'{bags:,g} {unit} · {percent(diff)}'


def round_table(runs):
    headers = ['Round', *(f'Run {i}' for i in range(1, len(runs) + 1)), 'All runs']
    ids = [f'R{i}' for i in range(1, max((run.rounds_total for run in runs), default=0) + 1)]
    lines = ['', '## Bags sold and price vs appraisal by round', '',
             '| ' + ' | '.join(headers) + ' |',
             '|---|' + '---:|' * (len(headers) - 1)]
    for rid in ids:
        sales = [run.rounds[rid] for run in runs if rid in run.rounds]
        pooled = RoundSale(sum(s.kg for s in sales), sum_known(s.expected for s in sales),
                           sum((s.actual for s in sales), ZERO))
        cells = [rid]
        for run in runs:
            if rid in run.rounds:
                cells.append(round_cell(run.rounds[rid]))
            else:
                cells.append('Interrupted' if run.interrupted else '—')
        cells.append((round_cell(pooled) if sales else '—') + ('*' if len(sales) < len(runs) else ''))
        lines.append('| ' + ' | '.join(cells) + ' |')
    return lines + ['', 'Percentages compare trade revenue with the submitted appraisal value for the bags '
                    'sold in each round. All-runs percentages pool the same revenue and appraisal bases. '
                    'A dash marks a round with no fills. An asterisk marks a pooled round with a missing clearing record.']


def market_line(label, rows):
    bought = sum(r['bought_kg'] for r in rows)
    wanted = sum(r['wanted_kg'] for r in rows)
    lows = [dec(r['price_min']) for r in rows if r['bought_kg'] and r['price_min'] is not None]
    highs = [dec(r['price_max']) for r in rows if r['bought_kg'] and r['price_max'] is not None]
    priced = [r for r in rows if r['bought_kg'] and r['price_avg'] is not None]
    priced_kg = sum(r['bought_kg'] for r in priced)
    avg = sum((r['bought_kg'] * dec(r['price_avg']) for r in priced), ZERO) / priced_kg if priced_kg else None
    return (f'| {label} | {dec(bought) / BAG_KG:,g} / {dec(wanted) / BAG_KG:,g} | '
            f'{money(min(lows, default=None))} | {money(avg)} | {money(max(highs, default=None))} |')


def market_tables(runs):
    by_round = defaultdict(list)
    for run in runs:
        for rid, rows in run.market_by_round.items():
            by_round[rid].extend(rows)
    all_rows = [r for group in by_round.values() for r in group]
    header = '| {scope} | Bags bought / requested | Low/kg | Weighted average/kg | High/kg |'
    divider = '|---|---:|---:|---:|---:|'
    lines = ['', '## Market buy prices and fill by round', '',
             'Paid prices and volumes across all teams from the clearing API. The average weights each RFQ’s '
             'published average by bought kg. RFQs with no purchases count toward demand and have no paid price.', '',
             header.format(scope='Round'), divider]
    for rid, rows in sorted(by_round.items(), key=lambda item: int(item[0][1:])):
        run_count = sum(bool(run.market_by_round.get(rid)) for run in runs)
        label = f'{rid} ({run_count} runs)' if run_count < len(runs) else rid
        lines.append(market_line(label, rows))
    lines.append(market_line('**All recorded rounds**', all_rows))
    lines += ['', '### Market buy prices by run', '', header.format(scope='Run'), divider]
    for i, run in enumerate(runs, 1):
        label = f'Run {i}'
        plot = Path('price-model') / f'market-buy-price-range-run-{i}.png'
        if (ROOT / plot).exists():
            label = f'[{label}]({plot.as_posix()})'
        if run.interrupted:
            label += ' (recorded rounds)'
        lines.append(market_line(label, [r for group in run.market_by_round.values() for r in group]))
    return lines


def render(runs):
    header = ('| Run | Bags sold / total | Expected value of bags sold | Avg appraisal/kg | '
              'Actual trade revenue | Avg sale/kg | Difference | Difference % |')
    divider = '|---|---:|---:|---:|---:|---:|---:|---:|'
    interrupted = sum(r.interrupted for r in runs)
    coverage = f'Completed API runs covered **{len(runs) - interrupted}**.'
    if interrupted:
        coverage += f' The report also includes retained fills from **{interrupted} interrupted run**.'
    lines = ['# T42 sandbox trades vs submitted appraisals', '', coverage, '',
             'Expected value is each lot’s submitted appraisal multiplied by its filled kilograms. '
             'Actual revenue is the sum of filled kilograms multiplied by the accepted offer price. '
             'Each bag weighs 60 kg. Total bags are the starting inventory. '
             'Difference is actual less expected, and difference % divides by expected.', '',
             '## Run totals', '', header, divider]
    total_kg = sum(r.kg for r in runs)
    opening_kg = sum(r.opening_kg for r in runs)
    expected = sum_known(r.expected for r in runs)
    actual = sum((r.actual for r in runs), ZERO)
    for i, run in enumerate(runs, 1):
        label = f'[Run {i}]({run.folder.name}/full-run-report.md)'
        if run.interrupted:
            label += ' (interrupted)'
        lines.append(comparison_line(label, run.kg, run.opening_kg,
                                     run.expected, run.actual,
                                     show_appraisal_rate=True))
    lines.append(comparison_line('**All runs**', total_kg, opening_kg, expected, actual, show_appraisal_rate=True))
    lines.extend(round_table(runs))
    lines.extend(market_tables(runs))

    for i, run in enumerate(runs, 1):
        status = (f'Interrupted {run.finished} (Bangkok). {len(run.rounds)}/{run.rounds_total} '
                  'clearing records retained. Official closeout, score and reveal are unavailable.'
                  if run.interrupted else f'Closed {run.finished} (Bangkok).')
        lines += ['', f'## Run {i} · {run.folder.name}', '', status, '',
                  '| Lot | Appraisal/kg | Bags sold / total | Expected | Actual trade revenue | Avg sale/kg | Difference | Difference % |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|']
        for lot in run.lots:
            lines.append(comparison_line(f'{lot.lot_id} | {money(lot.appraisal)}', lot.sold_kg, lot.opening_kg,
                                         lot.expected, lot.actual))
        lines.append(comparison_line('**Run total** | —', run.kg, run.opening_kg, run.expected, run.actual))
        if run.discrepancies:
            lines.extend(['', *[f'- {note}.' for note in run.discrepancies]])

    lines += ['', '## Opening inventory and unsold settlement', '',
              '| Run | Opening appraised value | Unsold settlement | Trade revenue + unsold settlement |',
              '|---|---:|---:|---:|']
    for i, run in enumerate(runs, 1):
        payout = run.actual + run.salvage if run.salvage is not None else None
        label = f'Run {i} (interrupted)' if run.interrupted else f'Run {i}'
        lines.append(f'| {label} | {money(run.stock_value)} | {money(run.salvage)} | {money(payout)} |')
    stock_value = sum_known(r.stock_value for r in runs)
    salvage = sum_known(r.salvage for r in runs)
    payout = actual + salvage if salvage is not None else None
    lines += [f'| **All runs** | {money(stock_value)} | {money(salvage)} | {money(payout)} |', '',
              'Unsold settlement uses revealed true values times unsold kilograms and the sandbox salvage ratio. '
              'It is separate from the sales comparison above. Zero-fill lots contribute zero to expected sales. '
              'A dash indicates a rate with a zero denominator or an unavailable value.', '',
              'Appraisals come from successful API responses and are checked against closeout readback where available. '
              'Captured fills are reconciled to team standings. Lot IDs are scoped to each run.', '']
    if (ROOT / 'price-model/price-model-report.md').exists():
        lines += ['[Separate market price model](price-model/price-model-report.md) · '
                  '[Price plot](price-model/price-trends.png) · '
                  '[Saved R6 forecast](price-model/forecast-R6.json) · '
                  '[RFQ price ranges](price-model/rfq-range-analysis.md)', '']
    if (ROOT / 'price-model/appraisal-vs-traded-runs-1-3.png').exists():
        lines += ['[Appraisal vs traded lot prices, Runs 1–3](price-model/appraisal-vs-traded-runs-1-3.png)', '']
    if (ROOT / 'price-model/appraisal-vs-traded-by-round-runs-1-3.png').exists():
        lines += ['[Appraisal vs traded prices by round, Runs 1–3](price-model/appraisal-vs-traded-by-round-runs-1-3.png)', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch', type=int, metavar='RUNS', help='Refresh until this many run records are available.')
    args = parser.parse_args()
    seen = ()
    recorded = 0
    while True:
        signature = tuple(sorted((p, p.stat().st_mtime_ns) for p in ROOT.glob('T42-*/run-summary.json')))
        if signature != seen or not REPORT.exists():
            runs = recorded_runs()
            recorded = len(runs)
            pending = REPORT.with_suffix('.md.tmp')
            pending.write_text(render(runs), encoding='utf-8')
            pending.replace(REPORT)
            print(f'{recorded} run record(s) in {REPORT}', flush=True)
            seen = signature
        if args.watch is None or recorded >= args.watch:
            return
        time.sleep(10)


if __name__ == '__main__':
    main()
