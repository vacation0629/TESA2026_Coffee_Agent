"""Plot settlement sale prices against the actual submitted appraisals for runs 1–3."""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


HERE = Path(__file__).resolve().parent
RUNS = ('T42-20261117-233917', 'T42-repeat-02', 'T42-repeat-03')
STYLES = (('#087c70', 'o'), ('#355da8', 's'), ('#b5532f', '^'))


def read_run(run):
    path = HERE.parent / run / 'run-summary.json'
    summary = json.loads(path.read_text(encoding='utf-8-sig'))
    if summary['rounds_completed'] != summary['rounds_total'] or not summary['appraisal_submitted']:
        raise ValueError(f'Expected a completed, appraised run: {run}')
    lots = summary['final']['reveal']['lots']
    appraisal = {lot['lot_id']: lot['your_estimate']['est_value_per_kg'] for lot in lots}
    return summary, appraisal


def lot_points(run):
    summary, appraisal = read_run(run)
    kg_by_lot = defaultdict(int)
    revenue_by_lot = defaultdict(float)
    for row in summary['rounds']:
        for offer in row['offers']:
            lot_id, filled_kg = offer['lot_id'], offer['filled_kg']
            if filled_kg:
                kg_by_lot[lot_id] += filled_kg
                revenue_by_lot[lot_id] += filled_kg * offer['price_per_kg']
    standings = summary['final']['standings']
    assert sum(kg_by_lot.values()) == standings['kg_sold']
    assert round(sum(revenue_by_lot.values()), 2) == standings['revenue_thb']
    return [(lot.rsplit('-', 1)[-1], appraisal[lot], revenue_by_lot[lot] / kg, kg // 60)
            for lot, kg in sorted(kg_by_lot.items())]


def main():
    fig, ax = plt.subplots(figsize=(8.5, 7), facecolor='#ffffff')
    fig.subplots_adjust(left=.12, bottom=.18, right=.91, top=.84)
    fig.text(.12, .945, 'Submitted appraisal vs. actual sale price', fontsize=19,
             fontweight='bold', color='#18272f')
    fig.text(.12, .902, 'T42 sandbox  /  Runs 1–3  /  One point per sold lot',
             fontsize=11.5, color='#475866')
    low, high = 74, 136
    ax.fill_between([low, high], [low, low], [low, high], color='#f1f5f7', zorder=0)
    ax.plot([low, high], [low, high], color='#596a73', linestyle='--', linewidth=1.3,
            label='Sale price = appraisal', zorder=1)
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.set_aspect('equal', adjustable='box')
    ax.set_xticks(range(80, 131, 10))
    ax.set_yticks(range(80, 131, 10))
    ax.grid(color='#dbe2e6', linewidth=.8, zorder=0)
    ax.spines[['top', 'right']].set_visible(False)
    ax.set_xlabel('Submitted appraisal (THB/kg)', fontsize=11.5, labelpad=8)
    ax.set_ylabel('Realized sale price (THB/kg)', fontsize=11.5, labelpad=10)
    offsets = {(2, '3'): (7, -12), (3, '2'): (7, 5), (1, '4'): (7, 6),
               (3, '1'): (-19, -12), (1, '1'): (7, -5), (3, '4'): (-20, -5)}
    below, total = 0, 0
    for num, (run, (color, marker)) in enumerate(zip(RUNS, STYLES), start=1):
        points = lot_points(run)
        ax.scatter([p[1] for p in points], [p[2] for p in points], s=[25 + 10 * p[3] for p in points],
                   marker=marker, color=color, edgecolor='white', linewidth=1, zorder=3, label=f'Run {num}')
        for lot, estimate, sale, bags in points:
            below += sale < estimate
            total += 1
            ax.annotate(f'L{lot}', (estimate, sale), xytext=offsets.get((num, lot), (7, 4)),
                        textcoords='offset points', color=color, fontsize=9, fontweight='medium', zorder=4)
            print(f'Run {num} ({run}), lot {lot}, {bags} bags, appraisal {estimate:.2f}, sale {sale:.2f}')
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[1:] + handles[:1], labels[1:] + labels[:1], ncol=2, loc='upper left',
              fontsize=9.5, frameon=True, edgecolor='#e2e7ea')
    fig.text(.12, .075, f'{below} of {total} sold lots plotted below appraisal. Marker size reflects bags sold.',
             fontsize=10, color='#273a43')
    fig.text(.12, .045, 'Sale price is weighted by filled kg. Run 1, Lot 3 had no fills and is omitted.',
             fontsize=9.5, color='#475866')
    fig.savefig(HERE / 'appraisal-vs-traded-runs-1-3.png', dpi=180)
    plt.close(fig)


def round_points(run):
    summary, appraisal = read_run(run)
    points = []
    for row in summary['rounds']:
        expected = sum(o['filled_kg'] * appraisal[o['lot_id']] for o in row['offers'] if o['filled_kg'])
        actual = sum(o['filled_kg'] * o['price_per_kg'] for o in row['offers'] if o['filled_kg'])
        points.append((int(row['round_id'][1:]), 100 * (actual / expected - 1) if expected else float('nan')))
    return points


def plot_by_round():
    fig, ax = plt.subplots(figsize=(9, 5.9), facecolor='#ffffff')
    fig.subplots_adjust(left=.13, bottom=.20, right=.94, top=.79)
    fig.text(.13, .93, 'Sale price vs. appraisal by round', fontsize=19,
             fontweight='bold', color='#18272f')
    fig.text(.13, .875, 'T42 sandbox  /  Runs 1–3  /  Same filled kilograms in both values',
             fontsize=11.5, color='#475866')
    ax.axhspan(-13, 0, color='#f1f5f7', zorder=0)
    ax.axhline(0, color='#596a73', linestyle='--', linewidth=1.3, zorder=1)
    for num, (run, (color, marker)) in enumerate(zip(RUNS, STYLES), start=1):
        x, y = zip(*round_points(run))
        ax.plot(x, y, marker=marker, color=color, markeredgecolor='white', markersize=9,
                linewidth=2, zorder=3, label=f'Run {num}')
    ax.set_xlim(.8, 6.2)
    ax.set_ylim(-13, 8)
    ax.set_xticks(range(1, 7), [f'R{n}' for n in range(1, 7)])
    ax.set_yticks((-12, -8, -4, 0, 4, 8))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f'{y:+.0f}%' if y else '0%'))
    ax.set_ylabel('Difference from appraisal (%)', labelpad=8)
    ax.set_xlabel('Round', labelpad=6)
    ax.grid(axis='y', linewidth=.8, color='#dbe2e6')
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(ncol=3, loc='upper right', fontsize=9.5, frameon=True, edgecolor='#e2e7ea')
    for rnd in (1, 6):
        ax.text(rnd, -10, 'No fills', color='#475866', fontsize=9, ha='center')
    fig.text(.13, .078, '% difference = (trade revenue ÷ appraised value of sold kg − 1) × 100.',
             fontsize=10, color='#273a43')
    fig.text(.13, .047, 'Run 1 and Run 3 almost overlap in R2 at +6.20% and +6.21%.',
             fontsize=9.5, color='#475866')
    fig.savefig(HERE / 'appraisal-vs-traded-by-round-runs-1-3.png', dpi=180)
    plt.close(fig)


if __name__ == '__main__':
    main()
    plot_by_round()
