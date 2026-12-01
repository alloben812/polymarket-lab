import csv,re,json,statistics as st,datetime,collections
D='/home/user/polymarket-lab/data/r01_era5_gistemp/'
# ---- load series
def rd_era(f):
    out=[]
    for l in open(f):
        if l.startswith('#') or not l.strip(): continue
        p=l.strip().split(',')
        if p[0]=='date': continue
        out.append(p)
    return out
mon={}
for p in rd_era(D+'raw/era5_monthly_global.csv'): mon[p[0][:7]]=float(p[3])
day={}; dstat={}
for p in rd_era(D+'raw/era5_daily_global.csv'):
    day[p[0]]=float(p[3]); dstat[p[0]]=p[-1]
vg={r['date'][:7]:float(r['value']) for r in csv.DictReader(open(D+'raw/volgat_gistemp_monthly.csv'))}
gh={}
for r in csv.DictReader(open(D+'raw/gh_datasets_monthly.csv')):
    if r['Source']=='GISTEMP': gh[r['Year']]=float(r['Mean'])
print('n',len(mon),len(day),len(vg),len(gh),'era last',max(mon),max(day),'vg',min(vg),max(vg),'gh',min(gh),max(gh))
# ---- Task1
def parse(b):
    b=b.replace('ºC','').strip()
    m=re.match(r'^<\s*([\d.]+)$',b)
    if m: return (-9,round(float(m[1])-0.01,2))
    m=re.match(r'^>\s*([\d.]+)$',b)
    if m: return (round(float(m[1])+0.01,2),9)
    m=re.match(r'^([\d.]+)\s*[–-]\s*([\d.]+)$',b)
    return (float(m[1]),float(m[2]))
rows=[r for r in csv.DictReader(open(D+'ladders.csv')) if r['type']=='temp']
ev=collections.OrderedDict()
for r in rows: ev.setdefault((int(r['year']),int(r['month']),r['event']),[]).append(r)
res=[]
for (y,m,e),rs in ev.items():
    win=[r for r in rs if r['final_yes']=='1']
    if len(win)!=1: print('WARN not one winner',e,len(win)); continue
    lo,hi=parse(win[0]['bucket'])
    res.append((y,m,e,win[0]['bucket'],lo,hi))
res.sort()
print('\nALL numeric ladders: month, winner bucket, copy value (volgat), gh value, in bucket?')
mism=[]
for y,m,e,b,lo,hi in res:
    k=f'{y}-{m:02d}'
    v=vg.get(k); g=gh.get(k)
    ok=None if v is None else (lo-1e-9<=v<=hi+1e-9)
    okg=None if g is None else (lo-1e-9<=g<=hi+1e-9)
    print(f'{k} {e[:45]:45s} {b:14s} vg={v} gh={g} vg_in={ok} gh_in={okg}')
    if ok is False: mism.append((k,b,v,g))
print('mismatches vs volgat:',mism)
# 2026 intersection per month
print('\n2026 Jan-Oct')
tot_lo=0;tot_hi=0;tot_v=0
for m in range(1,11):
    lo=-9;hi=9
    for y,mm,e,b,l,h in res:
        if y==2026 and mm==m: lo=max(lo,l);hi=min(hi,h)
    v=vg[f'2026-{m:02d}']; 
    print(m,'bucket intersection',lo,hi,'value',v,'inside' if lo<=v<=hi else 'OUTSIDE', 'dist',round(v-hi,2) if v>hi else round(lo-v,2) if v<lo else 0)
    tot_lo+=lo; tot_hi+=hi if hi<9 else v; tot_v+=v
print('sum lowest',round(tot_lo,2),' sum highest (Oct open-ended, Oct taken at copy value 1.55):',round(tot_hi,2),' copy sum',round(tot_v,2))
