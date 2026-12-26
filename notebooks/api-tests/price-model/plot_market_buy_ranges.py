"""Render one market buy price and appraisal comparison chart per API run."""

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


HERE = Path(__file__).resolve().parent
RUNS = ('T42-20261117-233917', 'T42-repeat-02', 'T42-repeat-03', 'T42-repeat-04')
INK, MUTED = '#152931', '#52636e'
MARKET, T42 = '#126c61', '#355da8'


def submitted_appraisals(folder):
    with (folder / 'api-events.jsonl').open(encoding='utf-8-sig') as stream:
        for line in stream:
            event = json.loads(line)
            request, response = event['request'], event['response']
            if request['method'] == 'POST' and request['path'] == '/v1/appraisals' and response['status'] == 201:
                return {lot: item['est_value_per_kg'] for lot, item in response['json']['items'].items()}
    raise ValueError(f'Could not find accepted appraisals in {folder.name}')


def collect(run):
    folder = HERE.parent / run
    summary = json.loads((folder / 'run-summary.json').read_text(encoding='utf-8-sig'))
    appraisal = submitted_appraisals(folder)
    points = {}
    for result in summary['rounds']:
        rnd = int(result['round_id'][1:])
        rfqs = result['market_summary']
        paid = [rfq for rfq in rfqs if rfq['bought_kg'] and rfq['price_avg'] is not None]
        bought_kg = sum(rfq['bought_kg'] for rfq in rfqs)
        assert sum(rfq['bought_kg'] for rfq in paid) == bought_kg
        low = min((rfq['price_min'] for rfq in paid), default=None)
        high = max((rfq['price_max'] for rfq in paid), default=None)
        average = (sum(rfq['bought_kg'] * rfq['price_avg'] for rfq in paid) / bought_kg
                   if bought_kg else None)
        if average is not None:
            assert low <= average <= high
        expected = sum(offer['filled_kg'] * appraisal[offer['lot_id']] for offer in result['offers'])
        actual = sum(offer['filled_kg'] * offer['price_per_kg'] for offer in result['offers'])
        points[rnd] = {'low': low, 'high': high, 'avg': average, 'bought': bought_kg // 60,
                       'wanted': sum(rfq['wanted_kg'] for rfq in rfqs) // 60,
                       'diff': 100 * (actual / expected - 1) if expected else None}
    return points


def render(num, run):
    points = collect(run)
    fig, (market_ax, appraisal_ax) = plt.subplots(
        2, 1, figsize=(9.15, 7.2), sharex=True, gridspec_kw={'height_ratios': (2.25, 1)})
    fig.subplots_adjust(left=.14, bottom=.19, right=.94, top=.83, hspace=.36)
    fig.text(.14, .948, f'Run {num} · Market buy price range', color=INK, fontsize=20, fontweight='bold')
    coverage = f'{len(points)}/6 rounds recorded'
    fig.text(.14, .908, f'T42 sandbox  /  {coverage}  /  {run}', color=MUTED, fontsize=11)
    market_ax.set_title('Market fills · paid low to high, with weighted average', loc='left',
                        fontsize=11.5, color=INK, pad=10)
    market_ax.set_ylim(60, 143)
    market_ax.set_yticks([60, 80, 100, 120, 140])
    market_ax.set_ylabel('Paid price (THB/kg)', labelpad=10)
    for rnd, point in points.items():
        if point['avg'] is None:
            market_ax.text(rnd, 100, 'No market fills', color=MUTED, ha='center', fontsize=9)
            continue
        low, avg, high = (point[key] for key in ('low', 'avg', 'high'))
        market_ax.errorbar(rnd, avg, yerr=[[avg - low], [high - avg]], fmt='o', color=MARKET,
                           ecolor='#77aaa3', elinewidth=2.6, capsize=5, capthick=2.0, markersize=7,
                           markeredgecolor='white', zorder=3)
        market_ax.annotate(f'{high:.2f}', (rnd, high), xytext=(0, 6), textcoords='offset points',
                           ha='center', color=MUTED, fontsize=8.5)
        market_ax.annotate(f'{low:.2f}', (rnd, low), xytext=(0, -12), textcoords='offset points',
                           ha='center', color=MUTED, fontsize=8.5)
        market_ax.annotate(f'{avg:.2f}', (rnd, avg), xytext=(9, -3), textcoords='offset points',
                           color=MARKET, fontsize=9, fontweight='bold')
    appraisal_ax.set_title('T42 sale price vs. appraisal', loc='left', fontsize=11.5, color=INK, pad=7)
    appraisal_ax.axhspan(-13, 0, color='#eef3f6', zorder=0)
    appraisal_ax.axhline(0, color='#6a7a83', linestyle='--', linewidth=1)
    appraisal_ax.set_ylim(-13, 11)
    appraisal_ax.set_yticks([-10, 0, 10])
    appraisal_ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f'{y:+.0f}%' if y else '0%'))
    appraisal_ax.set_ylabel('Difference (%)', labelpad=12)
    rounds = list(range(1, 7))
    diffs = [points.get(rnd, {}).get('diff') for rnd in rounds]
    appraisal_ax.plot(rounds, [v if v is not None else float('nan') for v in diffs], '-o',
                      color=T42, linewidth=2, markersize=6, markeredgecolor='white', zorder=3)
    for rnd, val in zip(rounds, diffs):
        if rnd in points:
            if val is None:
                appraisal_ax.text(rnd, -4, 'No T42 fills', color=MUTED, ha='center', fontsize=8.5)
            else:
                appraisal_ax.annotate(f'{val:+.2f}%', (rnd, val), xytext=(0, 6), textcoords='offset points',
                                      ha='center', color=T42, fontsize=8.5)
        else:
            for ax in (market_ax, appraisal_ax):
                ax.axvspan(rnd - .35, rnd + .35, color='#e6edf0', alpha=.7, zorder=0)
            market_ax.text(rnd, 101, 'Unavailable', ha='center', color=MUTED, fontsize=8.5)
            appraisal_ax.text(rnd, -4, 'Unavailable', ha='center', color=MUTED, fontsize=8.5)
    labels = [f'R{rnd}\n{points[rnd]["bought"]}/{points[rnd]["wanted"]}' if rnd in points else f'R{rnd}'
              for rnd in rounds]
    appraisal_ax.set_xticks(rounds, labels)
    appraisal_ax.set_xlim(.55, 6.55)
    for ax in (market_ax, appraisal_ax):
        ax.grid(axis='y', color='#dce5e8', linewidth=.7)
        ax.spines[['top', 'right']].set_visible(False)
    fig.text(.14, .115, 'Below each round: market bags bought / requested. One bag is 60 kg.', color=INK, fontsize=9.5)
    fig.text(.14, .083, 'Market average weights paid RFQs by bought kg. T42 compares revenue with appraisal for the same sold kg.',
             color=MUTED, fontsize=9.5)
    if len(points) < 6:
        fig.text(.14, .051, 'The sandbox reset before R6 results were captured.', color=MUTED, fontsize=9.5)
    path = HERE / f'market-buy-price-range-run-{num}.png'
    fig.savefig(path, dpi=180)
    plt.close(fig)
    print(f'{path.name}: {coverage}')


if __name__ == '__main__':
    for number, run_name in enumerate(RUNS, start=1):
        render(number, run_name)
