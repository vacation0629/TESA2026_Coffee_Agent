"""Recover the interrupted game's observed results without accessing the API."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BANGKOK = timezone(timedelta(hours=7))


def read_log(name):
    return [json.loads(line) for line in (ROOT / name).read_text(encoding='utf-8').splitlines()]


def lot_signature(body):
    return {lot['lot_id']: (lot['kg_total'], lot['sample']) for lot in body['lots']}


def local_time(row):
    return datetime.fromisoformat(row['time_utc']).astimezone(BANGKOK).isoformat(timespec='seconds')


def main():
    events = read_log('api-events.jsonl')
    decisions = read_log('decisions.jsonl')
    started = next(row for row in decisions if row['event'] == 'run_start')
    reset_index = next(i for i, row in enumerate(events)
                       if row['request']['path'] == '/v1/sandbox/reset' and row['response']['status'] == 200)
    reset = events[reset_index]['response']['json']
    original_lots = lot_signature(reset)
    state_events = [row for row in events[reset_index + 1:] if row['request']['path'] == '/v1/state'
                    and row['response']['status'] == 200]
    changed_index = next(i for i, row in enumerate(state_events)
                         if lot_signature(row['response']['json']) != original_lots)
    if not changed_index:
        raise ValueError('No initial game state available')
    previous, transition = state_events[changed_index - 1:changed_index + 1]
    last_state = previous['response']['json']
    replacement = transition['response']['json']
    if last_state['phase'] != 'ROUND_OPEN' or replacement['phase'] != 'SETUP':
        raise ValueError('Expected a game transition from an open round to setup')

    saved_appraisal = next(row for row in decisions if row['event'] == 'appraisal_sent' and row['status'] == 201)
    appraisal = {item['lot_id']: item['est_value_per_kg'] for item in saved_appraisal['items']}
    opening = [{**lot, 'estimate_per_kg': appraisal[lot['lot_id']]} for lot in reset['lots']]
    rounds = [{key: value for key, value in row.items() if key not in {'time_local', 'time_utc', 'event'}}
              for row in decisions if row['event'] == 'round_cleared']
    standings = last_state['standings']
    cleared_fills = [offer for row in rounds for offer in row['offers']]
    sold_kg = sum(offer['filled_kg'] for offer in cleared_fills)
    sold_revenue = round(sum(offer['filled_kg'] * offer['price_per_kg'] for offer in cleared_fills), 2)
    if sold_kg != standings['kg_sold'] or sold_revenue != standings['revenue_thb']:
        raise ValueError('Observed fills do not reconcile to the last standings')

    profile = next(row['response']['json'] for row in events if row['request']['path'] == '/v1/profile'
                   and row['response']['status'] == 200)
    rules = next(row['response']['json']['rules'] for row in events
                 if row['request']['path'] == '/v1/calendar' and row['response']['status'] == 200)
    bag_kg = rules['bag_kg']
    round_id = last_state['round']['round_id']
    round_total = last_state['round']['of']
    changed_at = local_time(transition)
    network_errors = sum('network_error' in row['response'] and previous['time_utc'] < row['time_utc'] < transition['time_utc']
                         for row in events)
    total_appraisal = sum(offer['filled_kg'] * appraisal[offer['lot_id']] for offer in cleared_fills)
    summary = {
        'started_local': started['time_local'], 'finished_local': changed_at, 'market': 'sandbox',
        'team_id': started['team_id'], 'team_profile': profile, 'rounds_total': round_total,
        'rounds_completed': len(rounds), 'appraisal_submitted': True, 'opening_lots': opening,
        'rounds': rounds, 'buyers': [], 'interrupted': True,
        'interruption': {
            'reason': 'Market returned a fresh setup after a connection outage before the prior game closed',
            'last_state_time_local': local_time(previous), 'replacement_time_local': changed_at,
            'last_round_id': round_id, 'last_round_seconds_left': last_state['seconds_left'],
            'transport_errors_before_new_setup': network_errors,
        },
        'final': {'state': last_state, 'standings': standings, 'standings_endpoint': None,
                  'reveal': None, 'leaderboard': None},
        'strategy': {'name': started['strategy'], 'pace': started['pace'],
                     'starting_markup': started['starting_markup'], 'buyer_bias': started['buyer_bias'],
                     'final_discount': started['final_discount'], 'adjustments': rounds[-1]['buyer_adjustments_after']},
        'files': {'api_log': 'api-events.jsonl', 'decisions': 'decisions.jsonl',
                  'summary': 'run-summary.json', 'report': 'full-run-report.md'},
    }
    lines = [
        '# T42 Siam sandbox run 04', '',
        f'The market moved to a new setup at {changed_at}, following {network_errors} refused connections. '
        f'{round_id} still had {last_state["seconds_left"]} seconds left in the last response for this game. '
        f'{len(rounds)}/{round_total} rounds cleared in the captured game. The close and reveal were unavailable.', '',
        f'T42 sold **{sold_kg // bag_kg}/{standings["kg_total"] // bag_kg} bags** for **฿{sold_revenue:,.2f}**. '
        f'Cleared fill totals match the last observed standings. '
        f'The average traded price was ฿{sold_revenue / sold_kg:.2f}/kg versus ฿{total_appraisal / sold_kg:.2f}/kg '
        'appraised for the same filled volume.', '',
        '| Round | Offered bags | Sold bags | Trade revenue (฿) |', '|---|---:|---:|---:|',
    ]
    for row in rounds:
        lines.append(f'| {row["round_id"]} | {row["offered_kg"] // bag_kg} | {row["sold_kg"] // bag_kg} | {row["revenue_thb"]:,.2f} |')
    lines += [f'| {round_id} | 0 | Interrupted | — |', '',
              'The last open round had zero stock and zero offers. The client stopped when the new game lot IDs '
              'differed from its retained appraisals. It submitted no new order or appraisal after that transition.', '',
              '[API events](api-events.jsonl) · [Decisions](decisions.jsonl) · [Recovered summary](run-summary.json)', '']
    (ROOT / 'full-run-report.md').write_text('\n'.join(lines), encoding='utf-8')
    temp = ROOT / 'run-summary.json.tmp'
    temp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(ROOT / 'run-summary.json')


if __name__ == '__main__':
    main()
