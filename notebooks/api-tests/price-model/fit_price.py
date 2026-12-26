"""Fit and forecast settled RFQ market prices from local sandbox logs."""

import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean


HERE = Path(__file__).resolve().parent
NOTEBOOKS = HERE.parents[1]
PROJECT = NOTEBOOKS.parents[1]
RUN = 'T42-20261117-233917'
P0 = 120.0


def live_dir():
    for path in (HERE.parent / RUN, NOTEBOOKS / f'api-test-{RUN}'):
        if (path / 'decisions.jsonl').is_file():
            return path
    raise FileNotFoundError('T42 API run logs')


def live_rows():
    events = []
    for line in (live_dir() / 'decisions.jsonl').read_text(encoding='utf-8-sig').splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # Logger may be writing the final line.
        if row['event'] == 'round_cleared':
            events.append(row)
    rows = [(int(event['round_id'][1:]), rfq['buyer_type'], rfq['bought_kg'], rfq['price_avg'])
            for event in events for rfq in event['market_summary']]
    return events, rows


def history_rows(filename):
    data = json.loads((PROJECT / 'analysis' / filename).read_text(encoding='utf-8-sig'))
    return [(r['round'], rfq[1].upper(), rfq[3] * 60, rfq[7] if len(rfq) >= 8 else None)
            for r in data['rounds'] for rfq in r.get('market', [])]


def weighted_rounds(rows, buyer_type=None):
    seen = defaultdict(list)
    for rnd, kind, kg, price in rows:
        if (buyer_type is None or kind == buyer_type) and kg > 0 and price is not None:
            seen[rnd].append((kg, price))
    return {r: sum(kg * p for kg, p in values) / sum(kg for kg, _ in values)
            for r, values in sorted(seen.items())}


def fitted(points):
    # x=0 is R1. Points are given equal weight after forming the volume-weighted market price per round.
    pairs = [(rnd - 1, price / P0) for rnd, price in points.items()]
    xbar = mean(x for x, _ in pairs)
    ybar = mean(y for _, y in pairs)
    m = -sum((x - xbar) * (y - ybar) for x, y in pairs) / sum((x - xbar) ** 2 for x, _ in pairs)
    b = ybar + m * xbar
    # Constrained line ends at 0.80 in R6 and starts between 1.10 and 1.20. Minimize SSE over b.
    unconstrained_b = sum((1 - x / 5) * (y - 0.8 * x / 5) for x, y in pairs) / sum(
        (1 - x / 5) ** 2 for x, _ in pairs)
    hyp_b = min(1.2, max(1.1, unconstrained_b))
    return {'linear': (b, m), 'prior-round': (pairs[-1][1], 0), 'mean': (ybar, 0),
            'proposed-drop': (hyp_b, (hyp_b - .8) / 5)}


def forecast(cutoff):
    output = HERE / f'forecast-R{cutoff + 1}.json'
    if output.exists():
        return
    events, rows = live_rows()
    observed = weighted_rounds([row for row in rows if row[0] <= cutoff])
    if cutoff not in observed:
        return
    assert sorted(observed) == list(range(1, cutoff + 1))
    b_m = fitted(observed)
    generated = datetime.now(timezone.utc).isoformat()
    target_observed = any(int(r['round_id'][1:]) > cutoff for r in events)
    payload = {
        'created_utc': generated, 'target_already_settled_in_local_log': target_observed,
        'training_rounds': list(observed), 'target_round': cutoff + 1,
        'last_training_result_utc': next(r['time_utc'] for r in events if r['round_id'] == f'R{cutoff}'),
        'p0_thb_per_kg': P0, 'observed_thb_per_kg': observed, 'models': {
            name: {'b': b, 'm': m, 'prediction_index': b - m * cutoff,
                   'prediction_thb_per_kg': (b - m * cutoff) * P0,
                   'training_sse_index_squared': sum((price / P0 - b + m * (rnd - 1)) ** 2
                                                     for rnd, price in observed.items())}
            for name, (b, m) in b_m.items()}}
    with output.open('x', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(json.dumps(payload))


def score_models(points_by_run):
    """One-round-ahead holdouts, restarting each model at the beginning of each run."""
    errors = defaultdict(list)
    for points in points_by_run:
        for target, actual in points.items():
            train = {rnd: price for rnd, price in points.items() if rnd < target}
            if len(train) < 2:
                continue
            for model, (b, m) in fitted(train).items():
                predicted = (b - m * (target - 1)) * P0
                errors[model].append(abs(actual - predicted))
    return {name: (len(values), mean(values), mean(error ** 2 for error in values) ** .5)
            for name, values in errors.items()}


def own_offers(events):
    """Read the agent's own asks and use revealed TV if available, or the appraisal otherwise."""
    run = live_dir()
    summary_path = run / 'run-summary.json'
    truth = {}
    if summary_path.is_file():
        try:
            data = json.loads(summary_path.read_text(encoding='utf-8-sig'))
        except json.JSONDecodeError:
            data = {}
        for lot in (data.get('final', {}).get('reveal') or {}).get('lots', []):
            truth[lot['lot_id']] = lot['true_value_per_kg']
    items = []
    for row in events:
        rnd = int(row['round_id'][1:])
        for offer in row['offers']:
            ratio = offer['price_per_kg'] / truth[offer['lot_id']] if offer['lot_id'] in truth else offer['markup']
            items.append((rnd, offer['lot_id'], ratio, offer['filled_kg']))
    return items, truth


def render():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    events, raw = live_rows()
    current = weighted_rounds(raw)
    baseline = [weighted_rounds(history_rows(name)) for name in
                ('coffee-market-prior-run.json', 'coffee-market-new-run.json')]
    frozen = json.loads((HERE / 'forecast-R6.json').read_text(encoding='utf-8'))
    models = frozen['models']
    own, truth = own_offers(events)
    fig, axes = plt.subplots(1, 2, figsize=(12.3, 4.8), layout='constrained')
    rounds = list(range(1, 7))
    market_axis, own_axis = axes
    for label, points, color in zip(('Earlier different layout', 'Earlier matched layout'), baseline,
                                    ('#8d959f', '#527caa')):
        market_axis.plot(list(points), list(points.values()), marker='.', color=color, alpha=.8, label=label)
    market_axis.plot(list(current), list(current.values()), 'o-', color='#12604f', label='API run observed')
    linear = models['linear']
    proposed = models['proposed-drop']
    market_axis.plot(rounds, [(linear['b'] - linear['m'] * (r - 1)) * P0 for r in rounds],
                     '--', color='#103730', label='R1–R5 least-squares fit')
    market_axis.plot(rounds, [(proposed['b'] - proposed['m'] * (r - 1)) * P0 for r in rounds],
                     ':', color='#b45430', label='Constrained 1.10× → 0.80×')
    market_axis.scatter([6], [linear['prediction_thb_per_kg']], marker='x', color='#103730', s=75, zorder=5,
                        label='Frozen R6 prediction')
    market_axis.set_ylabel('Market paid price (THB/kg)')
    market_axis.set_title('Settled RFQ prices weighted by bought kg', loc='left', fontweight='bold')
    market_axis.legend(fontsize=8)
    index_axis = market_axis.secondary_yaxis('right', functions=(lambda price: price / P0, lambda idx: idx * P0))
    index_axis.set_ylabel('Index vs. ฿120/kg base price')
    colors = ['#12604f', '#7f4d8b', '#bf694d', '#527caa']
    lots = sorted({row[1] for row in own})
    for index, (lot, color) in enumerate(zip(lots, colors)):
        lot_rows = [row for row in own if row[1] == lot]
        offset = (index - (len(lots) - 1) / 2) * .065
        own_axis.scatter([r + offset for r, _, _, k in lot_rows if not k], [p for _, _, p, k in lot_rows if not k],
                         facecolors='none', edgecolors=color, marker='o')
        own_axis.scatter([r + offset for r, _, _, k in lot_rows if k], [p for _, _, p, k in lot_rows if k],
                         color=color, label=f'Lot {lot.rsplit("-", 1)[-1]}')
    own_axis.axhline(.8, linestyle=':', color='#b45430', label='0.80× unsold payout rate')
    own_axis.axhline(1.0, linestyle='--', color='#8d959f', linewidth=1)
    own_axis.set_ylabel('T42 ask / ' + ('revealed lot TV' if truth else 'lot TV estimate'))
    own_axis.set_title('T42 asks by lot · filled dot = some kg sold', loc='left', fontweight='bold')
    own_axis.legend(fontsize=8)
    for axis in axes:
        axis.set_xticks(rounds)
        axis.set_xlabel('Round')
        axis.grid(axis='y', alpha=.2)
        axis.spines[['top', 'right']].set_visible(False)
    fig.savefig(HERE / 'price-trends.png', dpi=180)
    plt.close(fig)

    def fmt(data, rnd):
        return f'{data[rnd]:.2f}' if rnd in data else '—'

    train_actual = {int(r): p for r, p in frozen['observed_thb_per_kg'].items()}
    current_type = {kind: weighted_rounds(raw, kind) for kind in ('COMMERCIAL', 'INSTANT')}
    full_fit = fitted(current)['linear']
    full_sse = sum((p / P0 - full_fit[0] + full_fit[1] * (r - 1)) ** 2 for r, p in current.items())
    train_m = linear['m']
    actual = current.get(6)
    created_here = datetime.fromisoformat(frozen['created_utc']).astimezone(timezone(timedelta(hours=7)))
    lines = [
        '# Coffee sandbox price trend and Round 6 forecast', '',
        f'The Round 6 least-squares forecast was **฿{linear["prediction_thb_per_kg"]:.2f}/kg**. '
        + (f'Round 6 settled at **฿{actual:.2f}/kg**.' if actual is not None else 'Round 6 is awaiting settlement.'), '',
        '![Market prices and T42 lot-level asks](price-trends.png)', '',
        '## Observed round points', '',
        '| Round | API market | Commercial | Instant | API vs. R1 | Earlier matched layout | Earlier different layout |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ]
    for rnd in rounds:
        rebased = f'{current[rnd] / current[1]:.3f}×' if rnd in current else '—'
        lines.append(f'| R{rnd} | {fmt(current, rnd)} | {fmt(current_type["COMMERCIAL"], rnd)} | '
                     f'{fmt(current_type["INSTANT"], rnd)} | {rebased} | {fmt(baseline[1], rnd)} | {fmt(baseline[0], rnd)} |')
    lines += ['',
              'Prices are in THB/kg. Each round point is `sum(RFQ price_avg × bought_kg) / sum(bought_kg)` over RFQs '
              'with sales. Zero-fill RFQs have no observed sale price. Market results pool all teams and a changing mix of lots. '
              'The appraisal workbook and notebook value a lot as `TV = P0 × G(defects) × M(moisture) × S(screen)`. Aggregate RFQ '
              'results omit other teams’ lot grades and true values, so the market index divides prices by the published '
              '`P0 = ฿120/kg` (`สูตร!B4` in [the workbook](../../ใบประเมินมูลค่า.xlsx)). The table also rebases the API '
              'market to R1. The market indexes measure average paid price relative to a reference price.', '',
              '## Least-squares slope', '',
              'For `y = b − mx`, `x = round − 1` and `y = market paid price / P0`. Each settled round gets equal '
              'weight in the fit after weighting its RFQ prices by bought kg.', '',
              f'- Through R5, **b = {linear["b"]:.6f}, m = {train_m:+.6f}**, a slope of **฿{-train_m * P0:+.2f}/kg per round**. '
              f'SSE = {linear["training_sse_index_squared"]:.6f} in index units squared.',
              f'- Through R{max(current)}, **b = {full_fit[0]:.6f}, m = {full_fit[1]:+.6f}**, a slope of '
              f'**฿{-full_fit[1] * P0:+.2f}/kg per round**. SSE = {full_sse:.6f}.',
              f'- The best constrained line with R1 in 1.10–1.20× and R6 at 0.80× has b = {proposed["b"]:.2f}, '
              f'm = {proposed["m"]:.3f}, and R1–R5 SSE = {proposed["training_sse_index_squared"]:.6f}. '
              f'The market started at {current[1]/P0:.3f}× base price. 0.80× is also the game’s unsold payout rate '
              'on lot TV, which is a separate quantity from settled market price.', '',
              '## Frozen R6 forecast and simpler baselines', '',
              f'The forecast snapshot was created at {created_here:%Y-%m-%d %H:%M:%S} Bangkok time using only '
              f'{", ".join(f"R{r}" for r in train_actual)}. The local log had '
              + ('already recorded the target at generation.' if frozen['target_already_settled_in_local_log'] else
                 'only settled through R5 at generation.') + ' [Frozen forecast JSON](forecast-R6.json)', '',
              '| Model | R6 prediction (THB/kg) | R6 absolute error | Previous runs rolling MAE | Previous runs rolling RMSE |',
              '|---|---:|---:|---:|---:|']
    scores = score_models(baseline)
    for key, label in [('linear', 'Least-squares line'), ('prior-round', 'Previous round'),
                       ('mean', 'Mean of prior rounds'), ('proposed-drop', 'Constrained drop')]:
        price = models[key]['prediction_thb_per_kg']
        error = f'{abs(price - actual):.2f}' if actual is not None else '—'
        _, mae, rmse = scores[key]
        lines.append(f'| {label} | {price:.2f} | {error} | {mae:.2f} | {rmse:.2f} |')
    best_historical = min(scores, key=lambda k: scores[k][1])
    labels = {'linear': 'The least-squares line', 'mean': 'The mean of prior rounds',
              'prior-round': 'The previous round price', 'proposed-drop': 'The constrained decline'}
    lines += ['', 'Forecast errors use the unrounded prices.', '',
              f'{labels[best_historical]} had the lowest historical MAE. The comparison uses '
              f'{scores[best_historical][0]} one-round-ahead predictions '
              'from R3 through R6 of two earlier browser runs. Models use only earlier rounds from the same run. '
              'The earlier matched run repeats the API run’s RFQ layout and opening lots, so it offers a comparable replay '
              'rather than separate evidence about market composition.', '',
              '## T42 offer prices against the same lot value', '',
              '| Lot | R1 ask / TV | All filled asks / TV | Last filled round |', '|---|---:|---:|---:|']
    for lot in sorted({o[1] for o in own}):
        initial = [ratio for rnd, code, ratio, kg in own if code == lot and rnd == 1]
        filled = [(rnd, ratio) for rnd, code, ratio, kg in own if code == lot and kg > 0]
        def interval(ratios):
            return f'{min(ratios):.3f}–{max(ratios):.3f}×' if ratios else '—'
        lines.append(f'| {lot} | {interval(initial)} | {interval([p for _, p in filled])} | '
                     + (f'R{max(r for r, _ in filled)} |' if filled else '— |'))
    lines += ['', 'Ratios use ' + ('revealed sandbox TV' if truth else 'the recorded sample TV estimate') +
              '. T42 deliberately reduced its quote multipliers, so this cohort shows its own bidding policy and '
              'observed fills. The right plot distinguishes rejected or unfilled asks from offers with some fill.', '',
              'Sources: `decisions.jsonl` and `run-summary.json` from the T42 API run, plus '
              '`analysis/coffee-market-new-run.json` and `analysis/coffee-market-prior-run.json`.', '']
    (HERE / 'price-model-report.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cutoff', type=int, default=5, choices=range(2, 6))
    parser.add_argument('--report', action='store_true', help='Plot and score the frozen R6 forecast')
    args = parser.parse_args()
    if args.report:
        render()
    else:
        forecast(args.cutoff)
