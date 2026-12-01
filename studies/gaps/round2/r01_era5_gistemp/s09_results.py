import json
R = json.load(open('out/verdict_numbers.json')); X = json.load(open('out/extra_tables.json'))
T = open('/home/user/polymarket-lab/data/r01_era5_gistemp/md_tables.txt').read().split('=====')
sec = {}
for i in range(1, len(T), 2): sec[T[i]] = T[i + 1].strip()
f = lambda x, n=4: f"{x:.{n}f}"
hit_n = round(R['K3_hit_share'] * R['N_usable']); hit_m = round(R['K3_hit_share_by_month'] * R['n_months'])
md = open('results_template.md').read().replace('@@FOOTER@@', open('footer.md').read())
rep = {
 'N_usable': R['N_usable'], 'N_events_total': R['N_events_total'], 'K1_mean_s': f(R['K1_mean_s']), 'K1_median_s': f(R['K1_median_s']), 'K1_max_s': f(R['K1_max_s']),
 'K2_wins_norm': R['K2_wins_norm'], 'K2_wins_raw': R['K2_wins_raw'], 'hit_n': hit_n, 'hit_pct': f"{100*R['K3_hit_share']:.1f}", 'spent': f"{R['spent']:.0f}", 'K4_total_net': f"{R['K4_total_net']:.2f}",
 'mean_net': f"{R['mean_net_per_event']:.2f}", 'boot5': f"{R['boot5']:.2f}", 'boot95': f"{R['boot95']:.2f}", 'mb_model': f(R['mean_brier_model']), 'mb_norm': f(R['mean_brier_mkt_norm']), 'mb_raw': f(R['mean_brier_mkt_raw']),
 'd_norm': f(R['mean_dBrier_norm']), 'd_raw': f(R['mean_dBrier_raw']), 'real_mid_pct': f"{100*X['market_realised_mid_mean']:.0f}", 'hit_temp': f"{100*X['hit_type']['temp']:.1f}", 'hit_rank': f"{100*X['hit_type']['rank']:.1f}",
 'oos_rmse': f(R['oos_rmse_revised']), 'err_sd': f(X['err']['sd']), 'err_mean': f"{X['err']['mean']:+.3f}", 'mid_n': R['midpoint_n'], 'mid_rmse': f(R['midpoint_rmse']), 'mid_sd': f(R['midpoint_sd']), 'mid_mean': f"{R['midpoint_mean_err']:+.3f}",
 'hit_m': hit_m, 'n_months': R['n_months'], 'hit_m_pct': f"{100*R['K3_hit_share_by_month']:.1f}", 'n_trades': R['n_trades'], 'lad_trade': R['ladders_with_trade'], 'tr_price': f"{X['trades']['mean_price']:.3f}", 'tr_model': f"{X['trades']['mean_model']:.3f}",
 'tr_won': X['trades']['won'], 'tr_n': X['trades']['n'], 'tr_temp_n': X['trades_by_type']['temp']['n'], 'tr_rank_won': X['trades_by_type']['rank']['won'], 'tr_rank_n': X['trades_by_type']['rank']['n'],
 'gross': f"{X['trades']['gross_before_fee']:.2f}", 'fees': f"{X['trades']['fees']:.2f}", 'vol_m': f"{X['sizes']['vol']/1e6:.1f}", 'SPLIT': sec['SPLIT'], 'FIT': sec['FIT'], 'MID': sec['MID'], 'LADDER': sec['LADDER'],
 'c1': f"{100*R['conc_abs']['1']:.1f}", 'c3': f"{100*R['conc_abs']['3']:.1f}", 'c10': f"{100*R['conc_abs']['10']:.1f}", 'pos1': f"{R['top_pos_net'][0]:.2f}", 'pos2': f"{R['top_pos_net'][1]:.2f}",
 'h1net': f"{R['first_half']['total_net']:.2f}", 'h2net': f"{R['second_half']['total_net']:.2f}", 'h1w': R['first_half']['wins'], 'h1n': R['first_half']['n'], 'h2w': R['second_half']['wins'], 'h2n': R['second_half']['n'],
 'ok_n': X['net_if_sum_ok']['n'], 'ok_tot': f"{X['net_if_sum_ok']['total']:.2f}", 'ok_mean': f"{X['net_if_sum_ok']['mean']:.2f}", 'err_rmse': f(X['err']['rmse']), 'err_min': f"{X['err']['min']:+.3f}", 'err_max': f"{X['err']['max']:+.3f}",
 'g1': f"{100*X['err']['frac_gt1s']:.0f}", 'g2': f"{100*X['err']['frac_gt2s']:.0f}", 'v_agree': X['vintage']['n'] - X['vintage']['nonzero'], 'v_n': X['vintage']['n'], 'v_diff': X['vintage']['nonzero'], 'v_max': f"{X['vintage']['maxabs']:.2f}",
}
for k, v in rep.items():
    md = md.replace('@@' + k + '@@', str(v))
assert '@@' not in md, md[md.index('@@'):md.index('@@') + 40]
open('results.md', 'w').write(md)
print(len(md))
