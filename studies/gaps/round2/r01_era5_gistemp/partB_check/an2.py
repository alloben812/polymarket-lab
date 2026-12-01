import csv,re,json,statistics as st,datetime,collections,random,math
exec(open('an_load.py').read())
out=[]
def P(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
# ---- Task 3
nov=[(d,v) for d,v in day.items() if d.startswith('2026-11')]
P('Nov 2026 daily rows',len(nov),'statuses',collections.Counter(dstat[d] for d,_ in nov))
m=sum(v for _,v in nov)/len(nov)
P('mean anom 1-28 Nov (1991-2020 base):',round(m,4),' min/max',min(v for _,v in nov),max(v for _,v in nov))
fin=[v for d,v in nov if dstat[d]=='FINAL']; P('mean of FINAL days only',round(sum(fin)/len(fin),4),len(fin))
first14=[v for d,v in nov][:14]; last14=[v for d,v in nov][14:]
P('1-14 mean',round(sum(first14)/14,4),'15-28 mean',round(sum(last14)/14,4))
# offsets to preindustrial from file column 5 of daily
P('Oct 15-Nov 5 daily anoms:',[(d[5:],v) for d,v in sorted(day.items()) if '2026-10-20'<=d<='2026-11-05'])
# validation
def mmean(ym):
    vs=[v for d,v in day.items() if d.startswith(ym)]
    return sum(vs)/len(vs),len(vs)
keys=sorted(mon)[-36:]
P('\nMonth, mean(daily), published monthly, diff, ndays')
diffs=[]
for k in keys:
    a,n=mmean(k); diffs.append(a-mon[k]); P(k,round(a,4),mon[k],round(a-mon[k],4),n)
P('last 36 months: mean diff',round(st.mean(diffs),5),'sd',round(st.stdev(diffs),5),'max abs',round(max(abs(x) for x in diffs),4))
alld=[mmean(k)[0]-mon[k] for k in sorted(mon) if k>='1990']
P('since 1990: n',len(alld),'mean',round(st.mean(alld),5),'sd',round(st.stdev(alld),5),'max abs',round(max(abs(x) for x in alld),4))
# partial month bias: mean days1-28 minus full-month mean for Novembers
pb=[]
for y in range(1940,2026):
    vs=[day[f'{y}-11-{d:02d}'] for d in range(1,31)]
    pb.append(st.mean(vs[:28])-st.mean(vs))
P('Nov days1-28 minus full Nov mean, 1940-2025: mean',round(st.mean(pb),4),'sd',round(st.stdev(pb),4),'min',round(min(pb),4),'max',round(max(pb),4),'; last 10y sd',round(st.stdev(pb[-10:]),4))
# unusualness
allm=sorted(((v,k) for k,v in mon.items()),reverse=True)
P('Top 8 ERA5 monthly anoms:',[(k,v) for v,k in allm[:8]])
P('n months exceeding 1.1504:',sum(1 for v,k in allm if v>m),'of',len(allm))
novs=sorted(((mon[f'{y}-11'],y) for y in range(1940,2026)),reverse=True)
P('Top Novembers',novs[:5])
ch=[(mon[f'{y}-11']-mon[f'{y}-10'],y) for y in range(1940,2026)]
P('Oct->Nov ERA5 change: mean',round(st.mean(c for c,_ in ch),3),'sd',round(st.stdev(c for c,_ in ch),3),'max',max(ch),'min',min(ch),' 2026 (partial)',round(m-mon['2026-10'],3),'z',round((m-mon['2026-10']-st.mean(c for c,_ in ch))/st.stdev(c for c,_ in ch),2))
allch=[mon[k]-mon[kp] for kp,k in zip(sorted(mon)[:-1],sorted(mon)[1:])]
P('all month-to-month ERA5 changes n',len(allch),'sd',round(st.stdev(allch),4),'max',round(max(allch),3),'min',round(min(allch),3),'n>=0.25:',sum(1 for c in allch if c>=0.25), 'n>=0.29',sum(1 for c in allch if c>=0.2455))
prev3=st.mean([mon['2026-08'],mon['2026-09'],mon['2026-10']])
P('Nov minus mean(Aug-Oct 2026 ERA5)',round(m-prev3,3))
gaps=[]
ks=sorted(mon)
for i in range(3,len(ks)):
    gaps.append((mon[ks[i]]-st.mean(mon[ks[j]] for j in range(i-3,i)),ks[i]))
P('ERA5 month minus mean of preceding 3 months: Nov-2026 est',round(m-prev3,3),'; months with larger jump:',[(k,round(v,3)) for v,k in sorted(gaps,reverse=True)[:6]],'sd',round(st.stdev(v for v,_ in gaps),3),'z',round((m-prev3)/st.stdev(v for v,_ in gaps),2))
# YTD
y26=[mon[f'2026-{i:02d}'] for i in range(1,11)]; P('ERA5 2026 Jan-Oct mean',round(st.mean(y26),4))
for y in (2023,2024,2025):
    vs=[mon[f'{y}-{i:02d}'] for i in range(1,11)]; ann=[mon[f'{y}-{i:02d}'] for i in range(1,13)]
    P(y,'ERA5 Jan-Oct',round(st.mean(vs),4),'annual',round(st.mean(ann),4))
# NASA minus ERA5 offsets
P('\nNASA(copy)-ERA5 offset by month, 2024-01..2026-10')
off=[(k,round(vg[k]-mon[k],3)) for k in sorted(vg) if k>='2024-01']
P(off)
ann={}
for y in (2023,2024,2025):
    ann[y]=(st.mean(vg[f'{y}-{i:02d}'] for i in range(1,13)),st.mean(mon[f'{y}-{i:02d}'] for i in range(1,13)))
    P(y,'NASA annual',round(ann[y][0],3),'ERA5 annual',round(ann[y][1],3),'offset',round(ann[y][0]-ann[y][1],3))
P('2026 Jan-Oct offset',round(st.mean(vg[f'2026-{i:02d}'] for i in range(1,11))-st.mean(y26),3))
for y in (2024,2025):
    P(y,'Jan-Oct offset',round(st.mean(vg[f'{y}-{i:02d}'] for i in range(1,11))-st.mean(mon[f'{y}-{i:02d}'] for i in range(1,11)),3),' Nov offset',round(vg[f'{y}-11']-mon[f'{y}-11'],3),' Dec offset',round(vg[f'{y}-12']-mon[f'{y}-12'],3))
# refit regression 2016-11..2026-10
xs=[];ys=[]
for k in sorted(vg):
    if '2016-11'<=k<='2026-10': xs.append(mon[k]);ys.append(vg[k])
n=len(xs);mx=st.mean(xs);my=st.mean(ys)
b=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs);a=my-b*mx
res=[y-(a+b*x) for x,y in zip(xs,ys)]
s=math.sqrt(sum(r*r for r in res)/(n-2))
P('\nrefit n',n,'a',round(a,4),'b',round(b,4),'resid sd',round(s,4),'last 12 residuals',[round(r,3) for r in res[-12:]],'mean last 12',round(st.mean(res[-12:]),3))
# Nov-only regression
P('regression prediction Nov (m=%.4f): %.4f'%(m,a+b*m))
open('reg.json','w').write(json.dumps(dict(a=a,b=b,s=s,m=m)))
open('an2_out.txt','w').write('\n'.join(out))
