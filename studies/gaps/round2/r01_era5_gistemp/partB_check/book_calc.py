import json,datetime
fee=0.01
end=datetime.datetime(2027,3,2,4,59,tzinfo=datetime.timezone.utc)
for rk in (1,2):
    b=json.load(open(f'book_rank{rk}.json'))
    ts=int(b['timestamp'])/1000
    t=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc)
    print('rank',rk,'book timestamp',t.isoformat(),'tick',b.get('tick_size'),'min',b.get('min_order_size'))
    asks=sorted((float(x['price']),float(x['size'])) for x in b['asks'])
    bids=sorted(((float(x['price']),float(x['size'])) for x in b['bids']),reverse=True)
    print(' asks up to 0.97:')
    cum=0;cumc=0
    for p,s in asks:
        if p<=0.97:
            cum+=s;cumc+=s*p
            print(f'   {p:.3f} size {s:g} cum_shares {cum:g} cum_cost_usd {cumc:.2f}')
    print(' asks above 0.97 count',sum(1 for p,s in asks if p>0.97),'; first:',[a for a in asks if a[0]>0.97][:3])
    print(' bids top 10:',bids[:10]); print(' n bids',len(bids),'n asks',len(asks))
    print(' bid depth >=0.90:',sum(s for p,s in bids if p>=0.90),' ask depth<=0.97',sum(s for p,s in asks if p<=0.97))
    if rk==1:
        days=(end-datetime.datetime.now(datetime.timezone.utc)).total_seconds()/86400
        print(' days to end',round(days,3))
        for p,s in asks[:4]:
            f=fee*p*(1-p)  # USDC per share, taker
            cost=p+f
            net=(1-cost)/cost
            print(f'  buy at {p}: fee/share {f:.6f} cost/share {cost:.6f} net return per USD if wins {net:.5f}  per day {net/days:.6f}  annualised simple {net/days*365:.3f}')
        # all-in for sizing: walk book for 1000 and 5000 USD
        for usd in (100,1000,5000):
            rem=usd;sh=0;fees=0
            for p,s in asks:
                take=min(s*p,rem); n=take/p; sh+=n; fees+=n*fee*p*(1-p); rem-=take
                if rem<=1e-9: break
            spent=usd-rem; 
            print(f'  walk {usd} USD: spent {spent:.2f} shares {sh:.2f} avg px {spent/sh:.4f} fees {fees:.3f} payoff {sh:.2f} net per USD {(sh-spent-fees)/(spent+fees):.5f}')
