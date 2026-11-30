"""Independent C-1 audit. Read-only Gamma GETs; run with Python 3.9+ (without -O)."""
import itertools
import json
import re
from collections import Counter
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
D = Decimal
COUNTS = Counter()
FORWARD_IDS = set()
FORWARD_TOKENS = set()
RECORDED = {}

# Transcribed independently from the original BLS releases. October 2026 had
# no all-items or core 12-month print because October 2025 levels are missing.
JOLTS = {'july': 7271, 'august': 7079, 'september': 7523}
EMPLOYMENT = {'2026-08': (162000, '4.1'), '2026-09': (29000, '4.2'), '2026-10': (165000, '4.1')}
CPI = {
    '2026-07': (None, '3.4', None, '2.5'),
    '2026-08': ('0.4', '3.4', '0.3', '2.4'),
    '2026-09': ('0.6', '3.7', '0.3', '2.6'),
    '2026-10': ('0.4', None, '0.3', None),
}
CPI_FIELDS = ['headline_mom', 'headline_yoy', 'core_mom', 'core_yoy']


@lru_cache(maxsize=None)
def gamma(slug):
    assert re.fullmatch(r'[a-z0-9-]+', slug), slug
    request = Request('https://gamma-api.polymarket.com/events/slug/' + slug,
                      headers={'Accept': 'application/json', 'User-Agent': 'pmlab-public-mapping-audit'})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def in_interval(value, market):
    lo, hi = market['lower'], market['upper']
    return ((lo is None or value > lo or value == lo and market['lower_inclusive'])
            and (hi is None or value < hi or value == hi and market['upper_inclusive']))


def label_bounds(label, series):
    # Interpret Gamma's actual group labels on the already published unit/precision.
    s = label.strip().replace('%', '').replace('$', '').replace(' ', '')
    if series == 'fomc_change_bps':
        if label == 'No change':
            return D(0), D(0), True, True
        bps = D(re.search(r'\d+', label)[0])
        v = -bps if 'decrease' in label else bps
        if '+' in label:
            return (None, v, False, True) if v < 0 else (v, None, True, False)
        return v, v, True, True
    elif series in ('fomc_annual_cut_units', 'fomc_annual_hike_units'):
        s = s.split('(')[0]
    elif series == 'fomc_target_range_reached':
        s = s.replace('↓', '≤').replace('↑', '≥')
    elif series == 'annual_unemployment_rate_threshold':
        s = '≥' + s
    elif s.startswith('Above'):
        return D(s[5:]), None, False, False
    if series in ('JTS000000000000000JOL', 'nonfarm_payroll_change', 'APU0000708111'):
        parts = re.split(r'to|–|(?<=M)-|(?<=\d)-', s)
        scale = D(1000) if series != 'APU0000708111' else D(1)
        if len(parts) == 2:
            return tuple(D(p.rstrip('Mk')) * scale for p in parts) + (True, False)
        x = D(re.search(r'-?\d+(?:\.\d+)?', s)[0]) * scale
        if s.startswith(('<', 'Lessthan')):
            return None, x, False, False
        assert s.endswith(('+', 'ormore')), label
        return x, None, True, False
    x = D(re.search(r'-?\d+(?:\.\d+)?', s)[0])
    if s.startswith('≤'):
        return None, x, False, True
    if s.startswith('≥') or s.endswith('+'):
        return x, None, True, False
    return x, x, True, True


def same_bounds(recorded, expected):
    fields = ('lower', 'upper', 'lower_inclusive', 'upper_inclusive')
    assert tuple(recorded[k] for k in fields) == expected, (recorded['slug'], expected)
    COUNTS['numeric_bounds'] += 1


def check_paths(event, market, gamma_event):
    choices = ('Cut', 'Pause', 'Hike')
    fixed = ('Pause',) if event['slug'] == 'fed-decisions-oct-jan' else ()
    future = list(itertools.product(choices, repeat=2 - len(fixed)))
    rules = market['december_branches']
    listed = {m['groupItemTitle'] for m in gamma_event['markets']}
    for choice in choices:
        winners = []
        for tail in future:
            full = '-'.join((*fixed, choice, *tail))
            winner = full if full in listed else 'Other'
            if winner == market['label']:
                winners.append('-'.join(tail))
        row = rules[choice]
        answer = 'No' if not winners else 'Yes' if len(winners) == len(future) else 'pending'
        assert answer == row['answer_at_release'] and set(winners) == set(row['future_paths_yielding_yes']), market['slug']
        COUNTS['path_market_branches'] += 1


def prices(market):
    assert market['closed'] and market['umaResolutionStatus'] == 'resolved', market['slug']
    p = dict(zip(json.loads(market['outcomes']), json.loads(market['outcomePrices'])))
    assert sorted(p.values()) == ['0', '1'], (market['slug'], p)
    return p


def check_event(event, kind, family):
    src = gamma(event['slug'])
    assert str(src['id']) == str(event['event_id'])
    observed = {m['slug']: m for m in src['markets']}
    stored = {m['slug'] for m in event['markets']}
    assert len(stored) == len(event['markets'])
    if kind == 'history':
        assert stored == set(observed), event['slug']
    else:
        RECORDED.setdefault(event['slug'], set()).update(stored)
    for m in event['markets']:
        raw = observed[m['slug']]
        outcomes = json.loads(raw['outcomes'])
        tokens = dict(zip(outcomes, json.loads(raw['clobTokenIds'])))
        if 'tokens' in m:
            assert tokens == m['tokens'] and set(tokens) == {'Up', 'Down'}
        else:
            assert tokens == {'Yes': m['yes_token'], 'No': m['no_token']}, m['slug']
        cid = raw['conditionId']
        assert cid == m.get('condition_id', m.get('conditionId')) and str(raw['id']) == m['market_id']
        assert raw['question'] == m['question']
        desc = m['description'] if 'description' in m else event['market_descriptions'][m['description_index']]
        assert raw['description'] == desc, m['slug']
        if kind == 'forward':
            assert cid not in FORWARD_IDS and not FORWARD_TOKENS.intersection(tokens.values()), m['slug']
            COUNTS['live_open_forward_rows'] += int(raw['active'] and not raw['closed'])
            FORWARD_IDS.add(cid)
            FORWARD_TOKENS.update(tokens.values())
        series = event['series']
        if series == 'JTU5100LDL':
            assert m['threshold'] == 447 and m['equal'] == '50-50'
        elif series == 'fomc_scheduled_decision_path':
            check_paths(event, m, src)
        elif series == 'fomc_unrounded_change_bps':
            if m['label'] == 'Other' or event['slug'] == 'fed-rate-cut-by-629':
                expected = (None, D(0), False, False)
            elif m['label'].endswith('Pause'):
                expected = (D(0), D(0), True, True)
            else:
                expected = (D(0), None, False, False)
            same_bounds(m, expected)
        else:
            same_bounds(m, label_bounds(raw['groupItemTitle'], series))
        if series == 'fomc_target_range_reached':
            source_bound = 'upper' if 'upper bound' in raw['question'] else 'lower'
            assert source_bound + ' bound' in raw['question']
            assert m['measurement'] == source_bound + ' bound percent'
            assert m['early_decision']['then'] == 'Yes' and m['early_decision']['otherwise'] == 'pending'
        if series in ('fomc_annual_cut_units', 'fomc_annual_hike_units'):
            assert event['prior_count'] == int('hike' in series)
            assert m['early_decision']['then'] == ('Yes' if m['upper'] is None else 'No')
            assert m['early_decision']['otherwise'] == 'pending'
        if kind == 'history' or kind == 'forward' and m.get('closed'):
            p = prices(raw)
            for key in ('resolved_prices', 'final_payouts'):
                if key in m:
                    assert p == m[key]
            if 'outcome_prices' in m:
                assert dict(zip(m['outcomes'], m['outcome_prices'])) == p
        COUNTS[f'{family}_{kind}_rows'] += 1


def check_bls_history(family, h):
    event = h.get('event', h)
    if family == 'jolts':
        value = JOLTS[h['reference_month']]
    elif family == 'employment':
        value = EMPLOYMENT[h['reference_month']][int(event['series'] == 'unemployment_rate')]
    else:
        value = CPI[h['reference_month']][CPI_FIELDS.index(h['statistic'])]
    raw_markets = gamma(event['slug'])['markets']
    winners = [m for m in raw_markets if prices(m)['Yes'] == '1']
    assert len(winners) == 1
    winner = winners[0]
    if value is None:
        assert h['predicted_market_id'] is None and h['value'] is None
        assert winner['groupItemTitle'] == {'headline_yoy': '3.7%', 'core_yoy': '2.6%'}[h['statistic']]
        assert h['winner_market_id'] == winner['id']
        COUNTS['missing_october_cpi'] += 1
        return
    value = D(value)
    assert h.get('value', h.get('official_value')) == value
    matched = [m['market_id'] for m in event['markets'] if in_interval(value, m)]
    assert matched == [winner['id']] and matched == [h.get('predicted_market_id', h.get('matched_market_id'))]
    COUNTS['bls_published_matches'] += 1


def check_fed_history(data):
    # Decisions and actual rate dissents in FRB statements; the three-window
    # starting levels are 3.75, 3.75 and 4.00 percent, respectively.
    independent = [
        ('No change', '3', 'Pause–Pause–Pause', 'No', 'No'),
        ('25 bps increase', '0', 'Other', 'No', 'Yes'),
        ('No change', '2', 'Other', 'No', 'Yes'),
    ]
    releases = (
        ('2026-07-29', D('3.75'), D('3.5'), D('3.75'), 9, ['Hammack', 'Kashkari', 'Logan']),
        ('2026-09-16', D('3.75'), D('3.75'), D('4'), 12, []),
        ('2026-10-28', D('4'), D('3.75'), D('4'), 10, ['Cook', 'Hammack']),
    )
    assert len(data['historical_validation']) == len(independent)
    for h, targets, release in zip(data['historical_validation'], independent, releases):
        fields = ('date', 'agency_previous_upper_percent', 'agency_lower_percent',
                  'agency_upper_percent', 'agency_supporting_votes', 'agency_dissenters')
        assert tuple(h[key] for key in fields) == release
        assert h['agency_change_bps'] == 100 * (release[3] - release[1])
        assert h['agency_rate_dissents'] == len(release[5])
        for key, target in zip(('decision', 'dissents', 'three_meeting_path', 'cumulative_cut', 'cumulative_hike'), targets):
            check = h[key]
            slug = check['source'].split('slug=')[-1]
            markets = gamma(slug)['markets']
            if key.startswith('cumulative'):
                m = next(m for m in markets if m['slug'] == check['slug'])
                assert prices(m)[target] == '1' and m['conditionId'] == check['condition_id']
            else:
                recorded = {m['slug']: m for m in check['outcomes']}
                assert set(recorded) == {m['slug'] for m in markets}
                for m in markets:
                    record = recorded[m['slug']]
                    assert m['conditionId'] == record['condition_id'] and m['id'] == record['market_id']
                    assert m['groupItemTitle'] == record['label']
                    assert dict(zip(record['outcomes'], record['outcome_prices'])) == prices(m)
                    COUNTS['fed_historical_group_rows'] += 1
                winners = [m for m in markets if prices(m)['Yes'] == '1']
                assert len(winners) == 1 and winners[0]['groupItemTitle'] == target and winners[0]['slug'] == check['yes_market']
            COUNTS['fed_resolutions'] += 1
    duplicate = data['excluded_historical_duplicate']
    early = gamma(duplicate['event'])
    assert str(early['id']) == '432066'
    winning = [m for m in early['markets'] if prices(m)['Yes'] == '1']
    assert len(winning) == 1 and winning[0]['groupItemTitle'] == 'No change'
    assert winning[0]['closedTime'].startswith('2026-05-19')


def check_discrete_partition(event, grid):
    for number in grid:
        assert sum(in_interval(number, m) for m in event['markets']) == 1, (event['slug'], number)
        COUNTS['forward_partition_points'] += 1


def main():
    for family in ('jolts', 'employment', 'cpi', 'fomc'):
        data = json.loads((ROOT / (family + '.json')).read_text(), parse_float=D)
        expected_dates = {'jolts': '01T15:00', 'employment': '04T13:30', 'cpi': '10T13:30', 'fomc': '09T19:00'}
        assert data['release_at_utc'] == '2026-12-' + expected_dates[family] + ':00Z'
        for group in ('events', 'related_events', 'conditional_events', 'outside_release_window_events'):
            for event in data.get(group, []):
                check_event(event, 'forward', family)
        for h in data.get('history', []):
            check_event(h.get('event', h), 'history', family)
            check_bls_history(family, h)
        if family == 'fomc':
            check_fed_history(data)
        for event in data['events']:
            series = event['series']
            if family == 'jolts': grid = range(0, 20001)
            elif family == 'cpi': grid = (D(t) / 10 for t in range(-1000, 1001))
            elif series == 'nonfarm_payroll_change': grid = range(-1000000, 1000001, 1000)
            elif series == 'unemployment_rate': grid = (D(t) / 10 for t in range(1001))
            elif series == 'fomc_rate_dissents': grid = range(13)
            elif series == 'fomc_change_bps': grid = range(-1000, 1001, 25)
            elif series == 'fomc_upper_percent': grid = (D(t) / 4 for t in range(41))
            else: grid = (D(t) / 2 for t in range(-200, 201))
            check_discrete_partition(event, grid)
    for slug, stored in RECORDED.items():
        live = {m['slug'] for m in gamma(slug)['markets'] if m['active'] and not m['closed']}
        assert live <= stored, (slug, live - stored)
    assert len(FORWARD_IDS) == 176 and len(FORWARD_TOKENS) == 352
    assert (COUNTS['bls_published_matches'], COUNTS['missing_october_cpi'], COUNTS['fed_resolutions']) == (21, 2, 15)
    print(dict(sorted(COUNTS.items())))
    print(f'{len(FORWARD_IDS)} distinct forward conditions; {len(FORWARD_TOKENS)} distinct forward tokens')


if __name__ == '__main__':
    main()
