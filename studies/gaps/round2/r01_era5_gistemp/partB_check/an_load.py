D='/home/user/polymarket-lab/data/r01_era5_gistemp/'
def rd_era(f):
    o=[]
    for l in open(f):
        if l.startswith('#') or not l.strip(): continue
        p=l.strip().split(',')
        if p[0]=='date': continue
        o.append(p)
    return o
mon={p[0][:7]:float(p[3]) for p in rd_era(D+'raw/era5_monthly_global.csv')}
day={};dstat={}
for p in rd_era(D+'raw/era5_daily_global.csv'): day[p[0]]=float(p[3]);dstat[p[0]]=p[-1]
vg={r['date'][:7]:float(r['value']) for r in csv.DictReader(open(D+'raw/volgat_gistemp_monthly.csv'))}
gh={r['Year']:float(r['Mean']) for r in csv.DictReader(open(D+'raw/gh_datasets_monthly.csv')) if r['Source']=='GISTEMP'}
