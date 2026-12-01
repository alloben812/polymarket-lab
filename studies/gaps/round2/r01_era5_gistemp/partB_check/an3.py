import csv,re,json,statistics as st,collections,random,math
exec(open('an_load.py').read())
reg=json.load(open('reg.json'));a,b,s,m=reg['a'],reg['b'],reg['s'],reg['m']
out=[]
def P(*x):
    t=' '.join(str(i) for i in x);print(t);out.append(t)
# source agreement vg vs gh
dd=[(k,round(vg[k]-gh[k],2)) for k in vg if k in gh and abs(vg[k]-gh[k])>0.005]
P('volgat vs datahub(gh) copies, months 1999-01..2025-12 differing:',len([k for k in vg if k in gh]),'compared;',len(dd),'differ:',dd)
# ---- Task 4
P('\nYear | NASA Oct->Nov | NASA Nov->Dec | ERA5 Oct->Nov | ERA5 Nov->Dec | diff(ERA5-NASA) ON | diff ND')
rows=[]
for y in range(2000,2026):
    n1=vg[f'{y}-11']-vg[f'{y}-10'];n2=vg[f'{y}-12']-vg[f'{y}-11']
    e1=mon[f'{y}-11']-mon[f'{y}-10'];e2=mon[f'{y}-12']-mon[f'{y}-11']
    rows.append((y,n1,n2,e1,e2))
    P(y,f'{n1:+.2f} {n2:+.2f} {e1:+.3f} {e2:+.3f} {e1-n1:+.3f} {e2-n2:+.3f}')
n1s=[r[1] for r in rows];n2s=[r[2] for r in rows]
P('NASA Oct->Nov 2000-2025: mean %.3f sd %.3f worst %s best %s'%(st.mean(n1s),st.stdev(n1s),min((r[1],r[0]) for r in rows),max((r[1],r[0]) for r in rows)))
P('NASA Nov->Dec 2000-2025: mean %.3f sd %.3f worst %s best %s'%(st.mean(n2s),st.stdev(n2s),min((r[2],r[0]) for r in rows),max((r[2],r[0]) for r in rows)))
P('3 worst Oct->Nov',sorted((round(r[1],2),r[0]) for r in rows)[:3],' 3 worst Nov->Dec',sorted((round(r[2],2),r[0]) for r in rows)[:3])
P('Largest |ERA5 change - NASA change|: ON',max((abs(r[3]-r[1]),r[0],round(r[3],3),round(r[1],2)) for r in rows),' ND',max((abs(r[4]-r[2]),r[0],round(r[4],3),round(r[2],2)) for r in rows))
sd=lambda xs:st.stdev(xs)
P('sd of (ERA5 change - NASA change): ON %.3f ND %.3f'%(sd([r[3]-r[1] for r in rows]),sd([r[4]-r[2] for r in rows])))
# all months pairs disagreement
dis=[]
ks=sorted(vg)
for i in range(1,len(ks)):
    if ks[i] in mon and ks[i-1] in mon:
        dis.append((abs((mon[ks[i]]-mon[ks[i-1]])-(vg[ks[i]]-vg[ks[i-1]])),ks[i-1]+'->'+ks[i],round(mon[ks[i]]-mon[ks[i-1]],3),round(vg[ks[i]]-vg[ks[i-1]],2)))
dis.sort(reverse=True); P('largest ERA5-vs-NASA monthly-change disagreements any month since 1999:',dis[:6],'; sd all',round(st.stdev([ (mon[ks[i]]-mon[ks[i-1]])-(vg[ks[i]]-vg[ks[i-1]]) for i in range(1,len(ks))]),3))
# worst drops all months since 1999 NASA
dr=sorted((vg[ks[i]]-vg[ks[i-1]],ks[i]) for i in range(1,len(ks)))
P('worst single-month NASA drops since 1999',[(round(v,2),k) for v,k in dr[:6]])
# Nov->Dec since 1980 (gh)
nd80=[(gh[f'{y}-12']-gh[f'{y}-11'],y) for y in range(1980,2026)]
P('\nNov->Dec NASA (datahub copy) 1980-2025 n=%d mean %.3f sd %.3f min %s max %s'%(len(nd80),st.mean(v for v,_ in nd80),st.stdev(v for v,_ in nd80),min(nd80),max(nd80)))
P('sorted lowest 6',[(round(v,2),y) for v,y in sorted(nd80)[:6]])
d80=[v for v,_ in nd80]
# ---- Task 5
YTD=12.68; NEED=2.62; REC=1.28
def rank_for(sumNovDec,ytd=YTD):
    ann=round((ytd+sumNovDec)/12+1e-12,2)
    return ann
# (a) forecast own
random.seed(11)
cnt=0;N=200000
sdm=0.10554687373709078
fails=0;mn=9
for _ in range(N):
    nv=a+b*m+random.gauss(0,s)
    # dec: ERA5 dec ~ N(m, sdm); NASA dec = a+b*ERA5dec + N(0,s)
    dv=a+b*(m+random.gauss(0,sdm))+random.gauss(0,s)
    t=nv+dv; mn=min(mn,t)
    if t<NEED-1e-9: fails+=1
P('\n(a) own replication: fails',fails,'of',N,'min Nov+Dec',round(mn,3),'central Nov',round(a+b*m,4),'central Dec (=Nov est)',round(a+b*m,4),'central sum',round(2*(a+b*m),3))
# analytic z of (a)
sd_tot=math.sqrt(2*s*s + (b*sdm)**2 + (b*sdm*0)**2)
# sum variance: Nov resid s, Dec resid s, Dec era5 step sdm*b  (Nov resid also shifts? Dec independent of Nov resid)
sd_sum=math.sqrt(s**2+s**2+(b*sdm)**2)
P('   analytic: sum mean %.3f sd %.3f z to 2.62 = %.1f'%(2*(a+b*m),sd_sum,(2*(a+b*m)-NEED)/sd_sum))
# (a2) a rougher variant: add Nov partial-month sd 0.0094, offset drift: use residual sd of last 12 months incl mean residual, fat tails
# (b)
novb=a+b*m-3*s
P('\n(b) Nov NASA =',round(novb,4),'(= %.4f - 3*%.4f)'%(a+b*m,s))
for thr,lab in ((2.62,'threshold 2.62 (copy YTD 12.68)'),(2.64,'threshold 2.64 (YTD 12.66: Mar and Aug each 0.01 lower)'),(2.57,'threshold 2.57 (YTD 12.73)'),(2.97,'threshold 2.97 (YTD 12.33, lowest bucket-consistent)')):
    # Dec = Nov + delta
    ok=[1 if novb+(novb+d)>=thr-1e-9 else 0 for d in d80]
    ok_all=sum(ok)
    need=thr-2*novb
    P(f'   {lab}: need delta >= {need:+.3f}; {ok_all}/{len(d80)} of the 1980-2025 Nov->Dec changes pass => P={ok_all/len(d80):.3f}')
# also with Dec expressed relative: with also Nov residual uncertainty full: Nov ~ N(central, s) and Dec = Nov + delta (empirical)
random.seed(5)
for thr in (2.62,2.64):
    f=0;N=200000
    for _ in range(N):
        nv=a+b*m+random.gauss(0,s); d=random.choice(d80)
        if nv+nv+d<thr-1e-9: f+=1
    P(f'   Nov~N(central,s) & Dec=Nov+empirical delta, thr {thr}: P(fail)={f/N:.4f}')
# (c)
lo3=min(vg['2026-08'],vg['2026-09'],vg['2026-10'])
nc=lo3-0.2; dc=nc-0.3
tot=YTD+nc+dc; ann=tot/12
P('\n(c) Nov =',round(nc,2),'Dec =',round(dc,2),'sum',round(nc+dc,2),'annual mean',round(ann,4),'published ~',round(ann,2),'vs 2024 1.28 -> rank',1 if round(ann,2)>=1.28 else 2 if round(ann,2)>1.19 else 3,'; P(rank1)=0 under this scenario (needs 2.62)')
ann_tab={y:round(sum(vg[f'{y}-{i:02d}'] for i in range(1,13))/12,2) for y in range(1999,2026)}
P('   annual copy table top:',sorted(ann_tab.items(),key=lambda kv:-kv[1])[:5])
# (d)
P('\n(d) fail condition: Nov+Dec < 2.62 (avg < 1.31) [published annual <=1.27]; sensitivity thr 2.57..2.97')
p3=st.mean([vg['2026-08'],vg['2026-09'],vg['2026-10']])
P('   mean Aug-Oct 2026 =',round(p3,4),'; two-month average needed 1.31 is',round(p3-1.31,3),'below it; Nov at 1.71: Dec<0.91 (',round(1.71-0.91,2),'below Nov)')
# historical: two-month window average vs mean of the preceding 3 months, shortfall>=0.1433
sh=p3-1.31
hist=[]
for src,name,start in ((vg,'copy 1999+',1999),(gh,'datahub 1950+',1950)):
    ks=sorted(src)
    ev=[]
    for i in range(3,len(ks)-1):
        base=st.mean(src[ks[j]] for j in range(i-3,i)); two=(src[ks[i]]+src[ks[i+1]])/2
        if base-two>=sh-1e-9: ev.append((ks[i],ks[i+1],round(base,3),round(two,3)))
    n=len(ks)-4
    novdec=[e for e in ev if e[0].endswith('-11')]
    P(f'   {name}: windows with 2-month avg >= {sh:.3f} below preceding 3-month mean: {len(ev)} of {n} windows; Nov-Dec windows: {len(novdec)}; last 5:',ev[-5:])
    # Nov-only drop >= sh vs preceding 3 months mean
    ev1=[(ks[i],round(base,3),src[ks[i]]) for i in range(3,len(ks)) for base in [st.mean(src[ks[j]] for j in range(i-3,i))] if base-src[ks[i]]>=sh-1e-9]
    P(f'   {name}: single months >= {sh:.3f} below preceding-3-month mean: {len(ev1)}; last 5:',ev1[-5:])
# at Nov central 1.7115: required Dec 0.9085; vs mean of Sep,Oct,Nov
nc_=a+b*m; pr=st.mean([vg['2026-09'],vg['2026-10'],nc_])
P('   at central Nov %.3f: Dec needed <%.3f = %.3f below mean(Sep,Oct,Nov)=%.3f'%(nc_,2.62-nc_,pr-(2.62-nc_),pr))
# historical drops of that magnitude: single-month drop vs mean of preceding 3 months, any month
ks=sorted(gh); big=[]
need=pr-(2.62-nc_)
for i in range(3,len(ks)):
    base=st.mean(gh[ks[j]] for j in range(i-3,i)); 
    if base-gh[ks[i]]>=need-1e-9: big.append((ks[i],round(base-gh[ks[i]],2)))
P('   months since 1880 (datahub) with drop >= %.2f below previous-3-month mean: %d; last:'%(need,len(big)),big[-5:])
big2=[(ks[i],round(gh[ks[i]]-gh[ks[i-1]],2)) for i in range(1,len(ks)) if gh[ks[i]]-gh[ks[i-1]]<=-0.80]
P('   month-to-month NASA drops <= -0.80 since 1880:',big2, '; worst:',min((gh[ks[i]]-gh[ks[i-1]],ks[i]) for i in range(1,len(ks))))
open('an3_out.txt','w').write('\n'.join(out))
