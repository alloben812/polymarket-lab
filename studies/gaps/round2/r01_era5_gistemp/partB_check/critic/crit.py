"""Critic's own recomputation of the decisive arithmetic (RND2-01 part B lead). Standard library only.
Reads only files already saved by the test. Run: python3 -I crit.py /home/user/polymarket-lab"""
import csv, sys, statistics as st
from collections import defaultdict

root = sys.argv[1]
raw = root + '/data/r01_era5_gistemp/raw/'

def rows(path):
    with open(path) as f:
        return [r for r in csv.reader(l for l in f if not l.startswith('#')) if r]

# 1. GISTEMP copies
vol = {}
for r in rows(raw + 'volgat_gistemp_monthly.csv')[1:]:
    y, m = int(r[0][:4]), int(r[0][5:7]); vol[(y, m)] = float(r[1])
dh = {}
for r in rows(raw + 'gh_datasets_monthly.csv')[1:]:
    if r[0] == 'GISTEMP':
        y, m = int(r[1][:4]), int(r[1][5:7]); dh[(y, m)] = float(r[2])

jo = [vol[(2026, m)] for m in range(1, 11)]
print('Jan-Oct 2026 (Volgat):', jo, 'sum %.2f mean %.4f' % (sum(jo), sum(jo) / 10))

def ann(src, y):
    v = [src.get((y, m)) for m in range(1, 13)]
    return None if None in v else sum(v) / 12

print('Annual means (mean of 12 rounded months):')
for y in (2016, 2020, 2023, 2024, 2025):
    a, b = ann(vol, y), ann(dh, y)
    print('  %d Volgat %.4f  datahub %s' % (y, a, 'n/a' if b is None else '%.4f' % b))
print('  2024 months Volgat :', [vol[(2024, m)] for m in range(1, 13)])
print('  2024 months datahub:', [dh[(2024, m)] for m in range(1, 13)])

for rec in (1.28, 1.29, 1.30):
    need_mean = rec - 0.005  # published 2-dec value >= rec (round half up assumed)
    for base in (12.33, 12.66, 12.68, 12.73):
        need = need_mean * 12 - base
        print('  record %.2f, Jan-Oct %.2f -> Nov+Dec >= %.2f (avg %.3f)' % (rec, base, need, need / 2))

# 2. ERA5 daily November
d = rows(raw + 'era5_daily_global.csv')[1:]
nov = [r for r in d if r[0].startswith('2026-11')]
an = [float(r[3]) for r in nov]
print('ERA5 Nov days', len(nov), 'first', nov[0][0], 'last', nov[-1][0], nov[-1][6])
print('  mean anom_1991_2020 1-28 Nov %.4f; FINAL only %.4f' % (st.mean(an), st.mean([float(r[3]) for r in nov if r[6] == 'FINAL'])))
print('  consistency t2m-clim-anom max abs %.5f' % max(abs(float(r[1]) - float(r[2]) - float(r[3])) for r in nov))
# climatology plausibility: same calendar day clim identical across years?
clim = defaultdict(set)
for r in d:
    if r[0][5:7] == '11' and r[0][:4] in ('2023', '2024', '2025', '2026'):
        clim[r[0][5:]].add(r[2])
print('  Nov climatology identical across 2023-2026 for each day:', all(len(v) == 1 for v in clim.values()))
# November absolute t2m by year (days 1-28)
for y in (2015, 2016, 2019, 2020, 2023, 2024, 2025, 2026):
    t = [float(r[1]) for r in d if r[0].startswith('%d-11' % y) and int(r[0][8:10]) <= 28]
    a = [float(r[3]) for r in d if r[0].startswith('%d-11' % y) and int(r[0][8:10]) <= 28]
    print('  Nov %d days1-28 t2m %.3f anom %.4f' % (y, st.mean(t), st.mean(a)))
mx = max(d, key=lambda r: float(r[5]))
print('  highest daily anom vs 1850-1900 in file:', mx[0], mx[5])
mx2 = max((r for r in d if r[0] < '2026-01-01'), key=lambda r: float(r[5]))
print('  highest before 2026:', mx2[0], mx2[5])

# 3. ERA5 annual: would ERA5 (the likely 'consensus' fallback) also have 2026 as record?
mo = {}
for r in rows(raw + 'era5_monthly_global.csv')[1:]:
    mo[(int(r[0][:4]), int(r[0][5:7]))] = float(r[3])
days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
def era_ann(y, extra=None):
    v = [mo.get((y, m), (extra or {}).get(m)) for m in range(1, 13)]
    dd = days[:]; dd[1] = 29 if y % 4 == 0 else 28
    return sum(a * b for a, b in zip(v, dd)) / sum(dd)
for y in (2023, 2024, 2025):
    print('ERA5 annual %d (day-weighted) %.4f' % (y, era_ann(y)))
s10 = sum(mo[(2026, m)] * days[m - 1] for m in range(1, 11))
for novv in (st.mean(an), 0.90):
    need_dec = (era_ann(2024) * 365 - s10 - novv * 30) / 31
    print('ERA5 2026: Jan-Oct day-weighted mean %.4f; with Nov %.3f, Dec needed to tie 2024: %.3f' % (s10 / 304, novv, need_dec))
print('ERA5 2026 months:', [mo[(2026, m)] for m in range(1, 11)])

# 4. NASA Nov from ERA5 Nov on the forecast's own line, and Dec needed
a, b = 0.5917, 0.9734
for novE in (st.mean(an), 1.10, 1.00, 0.90):
    n = a + b * novE
    print('ERA5 Nov %.3f -> NASA Nov %.3f -> Dec needed %.3f (Jan-Oct 12.68, rec 1.28); %.3f (Jan-Oct 12.33)' % (novE, n, 2.62 - n, 2.97 - n))
res = [vol[(2026, m)] - (a + b * mo[(2026, m)]) for m in range(1, 11)]
print('2026 residuals NASA-line by month:', ['%.3f' % x for x in res])
# 5. Fee and break-even
for p in (0.927, 0.94, 0.949, 0.95, 0.966, 0.97):
    fee = 0.01 * p * (1 - p)
    print('price %.3f fee/share %.6f cost %.6f break-even P %.4f net if win %.2f%%' % (p, fee, p + fee, p + fee, (1 / (p + fee) - 1) * 100))
