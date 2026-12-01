import csv,json,statistics as st
exec(open('an_load.py').read())
reg=json.load(open('reg.json'))
d80=[gh[f'{y}-12']-gh[f'{y}-11'] for y in range(1980,2026)]
print('Nov value -> Dec needed (YTD12.68, thr 2.62) -> delta vs Nov -> share of 46 hist Nov->Dec changes that would FAIL')
for nov in (1.71,1.60,1.55,1.50,1.45,1.39,1.31,1.19):
    dec=round(2.62-nov,2); dl=round(dec-nov,2)
    f=sum(1 for d in d80 if d<dl-1e-9)
    print(nov,dec,dl,f'{f}/46',f'{f/46:.2f}')
# Nov NASA prediction error sources: ERA5-NASA monthly offset change Oct->Nov sd 0.042; so Nov NASA = Oct NASA + dERA5 +- 0.042
print('alt Nov = Oct NASA 1.55 + (1.1504-0.9039) =',round(1.55+1.1504-0.9039,3))
