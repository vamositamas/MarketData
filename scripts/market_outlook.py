#!/usr/bin/env python3
"""Daily market outlook: fixed core (BTC, ETH, SOL, XRP, ZEC, gold, S&P 500, Nasdaq 100) plus up to 4 coins in the news,
chosen per run in drivers.json "extras". Context only: never creates trade ideas."""
import json, math, os, sys, time, argparse, datetime as dt, statistics as stt, urllib.request
from zoneinfo import ZoneInfo
UA={'User-Agent':'Mozilla/5.0 market-outlook'}
def get(url,tries=3):
    err=None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=30) as r: return json.loads(r.read())
        except Exception as e: err=e; time.sleep(2)
    raise err
def bn_klines(sym,interval,start_ms,limit=1000):
    d=get(f'https://data-api.binance.vision/api/v3/klines?symbol={sym}USDT&interval={interval}&startTime={start_ms}&limit={limit}')
    out=[]
    for k in d:
        o,h,l,c=map(float,k[1:5]); out.append([k[0],o,max(h,o,c),min(l,o,c),c,k[6]])
    return out
ap=argparse.ArgumentParser(description="Daily market outlook: BTC, ETH, SOL, XRP, ZEC, gold, S&P 500, Nasdaq 100 plus up to 4 coins in the news.")
ap.add_argument('--drivers',required=True,help='JSON file: {"assets": {"BTC": "news drivers..."}, "extras": [{"asset": "SUI", "name": "Sui", "why": "why it is in focus today"}], "event": "biggest event line", "context": "one or two sentences of liquidity/news context for the summary"}')
ap.add_argument('--previous',default='analysis.json',help='previous analysis.json (for scoring past forecasts); optional')
ap.add_argument('--out',default='out',help='output folder')
A=ap.parse_args()
DRIVERS=json.load(open(A.drivers))
os.makedirs(A.out,exist_ok=True)
now=dt.datetime.now(dt.timezone.utc)
today0=dt.datetime(now.year,now.month,now.day,tzinfo=dt.timezone.utc); T0=int(today0.timestamp()*1000)
CORE_CRYPTO=['BTC','ETH','SOL','XRP','ZEC']
MAX_EXTRAS=4; MIN_DAYS=420  # an extra coin needs ~14 months of Binance daily history
NAMES={'BTC':'Bitcoin','ETH':'Ethereum','SOL':'Solana','XRP':'XRP','ZEC':'Zcash','GOLD':'Gold (PAXG)','SPX':'S&P 500','NDX':'Nasdaq 100'}
WHY={}; SKIPPED=[]
def dstr(ms): return dt.datetime.fromtimestamp(ms/1000,dt.timezone.utc).strftime('%Y-%m-%d')
S={}  # asset -> list of (date, o,h,l,c)
def binance(sym):
    out={}; st=T0-1100*86400000
    while st<T0:
        k=bn_klines(sym,'1d',st,1000)
        if not k: break
        for r in k:
            if r[0]<T0: out[r[0]]=r
        st=k[-1][0]+86400000
        if len(k)<1000: break
    return [(dstr(t),r[1],r[2],r[3],r[4]) for t,r in sorted(out.items())]
def yahoo(t,rng='5y'):
    d=get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?range={rng}&interval=1d')['chart']['result'][0]
    q=d['indicators']['quote'][0]; out={}
    nowts=time.time()
    for i,ts in enumerate(d['timestamp']):
        c=q['close'][i]
        if c is None: continue
        if ts+23400>nowts: continue  # session still open: use completed closes only
        o,h,l=q['open'][i] or c,q['high'][i] or c,q['low'][i] or c
        out[dt.datetime.fromtimestamp(ts,dt.timezone.utc).strftime('%Y-%m-%d')]=(o,max(h,o,c),min(l,o,c),c)
    return [(k,)+v for k,v in sorted(out.items())]
for s in CORE_CRYPTO: S[s]=binance(s)
EXTRAS=[]
for x in (DRIVERS.get('extras') or []):
    sym=str(x.get('asset','')).upper().strip()
    if not sym or sym in CORE_CRYPTO or sym in ('GOLD','SPX','NDX','PAXG') or sym in EXTRAS: continue
    if len(EXTRAS)>=MAX_EXTRAS: SKIPPED.append((sym,'more than %d extras'%MAX_EXTRAS)); continue
    try: rows_=binance(sym)
    except Exception as e: SKIPPED.append((sym,'no Binance USDT data')); continue
    if len(rows_)<MIN_DAYS: SKIPPED.append((sym,'only %d days of history'%len(rows_))); continue
    S[sym]=rows_; EXTRAS.append(sym); NAMES[sym]=x.get('name') or sym; WHY[sym]=(x.get('why') or '').strip()
for sym,why in SKIPPED: print('extra skipped:',sym,'-',why)
CRYPTO=CORE_CRYPTO+EXTRAS
ORDER=CORE_CRYPTO+['GOLD','SPX','NDX']+EXTRAS
S['GOLD']=binance('PAXG')
S['SPX']=yahoo('%5EGSPC'); S['NDX']=yahoo('%5ENDX')
MAC={'US10Y':yahoo('%5ETNX','1y'),'DXY':yahoo('DX-Y.NYB','1y'),'VIX':yahoo('%5EVIX','1y'),'WTI':yahoo('CL=F','1y'),'GOLDF':yahoo('GC=F','1y')}
def ema(xs,n):
    k=2/(n+1); e=xs[0]; out=[e]
    for x in xs[1:]: e=x*k+e*(1-k); out.append(e)
    return out
def rsi(cl,n=14):
    g=[max(cl[i]-cl[i-1],0) for i in range(1,len(cl))]; l=[max(cl[i-1]-cl[i],0) for i in range(1,len(cl))]
    ag=sum(g[:n])/n; al=sum(l[:n])/n
    for i in range(n,len(g)): ag=(ag*(n-1)+g[i])/n; al=(al*(n-1)+l[i])/n
    return 100 if al==0 else 100-100/(1+ag/al)
def atr(rows,n=14):
    tr=[rows[i][2]-rows[i][3] if i==0 else max(rows[i][2]-rows[i][3],abs(rows[i][2]-rows[i-1][4]),abs(rows[i][3]-rows[i-1][4])) for i in range(len(rows))]
    a=sum(tr[1:n+1])/n
    for t in tr[n+1:]: a=(a*(n-1)+t)/n
    return a
def q(xs,p):
    xs=sorted(xs); i=(len(xs)-1)*p; lo=int(math.floor(i)); hi=min(lo+1,len(xs)-1); return xs[lo]+(xs[hi]-xs[lo])*(i-lo)
def rets(series):  # dict date->close
    ks=sorted(series); return {ks[i]:math.log(series[ks[i]]/series[ks[i-1]]) for i in range(1,len(ks))}
def pair_corr(a,b,n=30,beta=False):
    ca={r[0]:r[4] for r in S[a]} if isinstance(a,str) else a
    cb={r[0]:r[4] for r in S[b]} if isinstance(b,str) else b
    common=sorted(set(ca)&set(cb))[-(n+1):]
    ra=[math.log(ca[common[i]]/ca[common[i-1]]) for i in range(1,len(common))]
    rb=[math.log(cb[common[i]]/cb[common[i-1]]) for i in range(1,len(common))]
    c=stt.correlation(ra,rb)
    if beta: return c, stt.covariance(ra,rb)/stt.variance(rb)
    return c
# funding + OI
FUND={};OI={}
for s in CRYPTO:
    try: FUND[s]=float(get(f'https://www.okx.com/api/v5/public/funding-rate?instId={s}-USDT-SWAP')['data'][0]['fundingRate'])*100
    except Exception as e: FUND[s]=None
    try:
        d=get(f'https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume?ccy={s}&period=1D')['data']
        d=sorted(d,key=lambda r:int(r[0])); OI[s]=(float(d[-1][1]),(float(d[-1][1])/float(d[-8][1])-1)*100)
    except Exception as e: OI[s]=(None,None)
btc_ret7=S['BTC'][-1][4]/S['BTC'][-8][4]-1
rows=[];prices=[];fc=[]
asof={a:S[a][-1][0] for a in ORDER}
for a in ORDER:
    r=S[a]; cl=[x[4] for x in r]; e20=ema(cl,20); e50=ema(cl,50)
    h=5 if a in('SPX','NDX') else 7
    last=cl[-1]; c=lambda k: (cl[-1]/cl[-1-k]-1)*100
    ch1=c(1); ch7=c(h); ch30=c(21 if a in('SPX','NDX') else 30)
    above=last>e50[-1]; up20=e20[-1]>e50[-1]
    trend='Uptrend' if above and up20 else ('Downtrend' if (not above and not up20) else 'Mixed')
    # empirical conditional frequencies
    N=1250 if a in('SPX','NDX') else 1000
    st=max(60,len(cl)-N)
    def state(i): return (cl[i]>e50[i], cl[i]>cl[i-h])
    cur=state(len(cl)-1)
    n1=u1=n7=u7=0; b1=b7=0;nb1=nb7=0
    for i in range(st,len(cl)-1):
        nb1+=1;b1+=cl[i+1]>cl[i]
        if i+h<len(cl): nb7+=1;b7+=cl[i+h]>cl[i]
        if state(i)==cur:
            n1+=1;u1+=cl[i+1]>cl[i]
            if i+h<len(cl): n7+=1;u7+=cl[i+h]>cl[i]
    k=20
    p1=(u1+0.5*k)/(n1+k); p7=(u7+0.5*k)/(n7+k)
    L=252 if a in('SPX','NDX') else 365
    lr1=[math.log(cl[i]/cl[i-1]) for i in range(len(cl)-L,len(cl))]
    lrh=[math.log(cl[i]/cl[i-h]) for i in range(len(cl)-L,len(cl))]
    lo1,hi1=last*math.exp(q(lr1,.16)),last*math.exp(q(lr1,.84))
    lo7,hi7=last*math.exp(q(lrh,.16)),last*math.exp(q(lrh,.84))
    cbtc,beta=(1.0,1.0) if a=='BTC' else pair_corr(a,'BTC',30,True)
    cndx=pair_corr(a,'NDX',30) if a!='NDX' else 1.0
    lean='Leans up' if p7>=0.55 else ('Leans down' if p7<=0.45 else 'No clear edge')
    rv=rsi(cl); ap=atr(r)/last*100
    rows.append({'asset':a,'name':NAMES[a],'group':'Crypto' if a in CRYPTO else ('Gold' if a=='GOLD' else 'Stock index'),
      'as_of':asof[a],'price':last,'chg_1d_pct':round(ch1,2),'chg_7d_pct':round(ch7,2),'chg_30d_pct':round(ch30,2),
      'trend':trend,'ema20':e20[-1],'ema50':e50[-1],'dist_ema50_pct':round((last/e50[-1]-1)*100,2),'rsi14':round(rv,1),'atr_pct':round(ap,2),
      'p_up_1d':round(p1*100),'range_1d_low':lo1,'range_1d_high':hi1,'p_up_7d':round(p7*100),'range_7d_low':lo7,'range_7d_high':hi7,
      'horizon_days':h,'similar_days':n7,'base_up_7d':round(b7/nb7*100),'lean_7d':lean,
      'corr_btc_30d':round(cbtc,2),'beta_btc_30d':round(beta,2),'corr_ndx_30d':round(cndx,2),
      'rel_vs_btc_7d_pct':None if a=='BTC' or a not in CRYPTO else round((ch7/100-btc_ret7)*100,2),
      'funding_8h_pct':None if a not in CRYPTO or FUND.get(a) is None else round(FUND[a],4),
      'dynamic':a in EXTRAS,'why':WHY.get(a),
      'oi_usd':OI.get(a,(None,None))[0],'oi_chg_7d_pct':None if OI.get(a,(None,None))[1] is None else round(OI[a][1],1)})
    for i in range(len(cl)-120,len(cl)):
        prices.append({'asset':a,'date':r[i][0],'close':cl[i],'ema20':round(e20[i],6),'ema50':round(e50[i],6)})
# rounding of prices
def rp(a,x):
    if x is None: return None
    if x>=1000: return round(x,0) if a not in('SPX','NDX','GOLD') else round(x,1)
    if x>=10: return round(x,2)
    if x>=1: return round(x,4)
    return float(f'{x:.4g}')
for r in rows:
    for k in ['price','ema20','ema50','range_1d_low','range_1d_high','range_7d_low','range_7d_high']: r[k]=rp(r['asset'],r[k])
for p in prices:
    for k in ['close','ema20','ema50']: p[k]=rp(p['asset'],p[k])
# correlation matrix
corr=[]
for a in ORDER:
    for b in ORDER:
        corr.append({'a':a,'b':b,'corr':1.0 if a==b else round(pair_corr(a,b,30),2)})
# macro
btcc={r[0]:r[4] for r in S['BTC']}
def mrow(key,label,ser,unit,effect_up,effect_down,inverse_good):
    ks=[x[0] for x in ser]; cl=[x[4] for x in ser]
    lvl=cl[-1]; d1=cl[-1]-cl[-2]; d5=cl[-1]-cl[-6]
    if unit=='%': c1,c5=round(d1*100),round(d5*100)  # yield bp
    else: c1,c5=round((cl[-1]/cl[-2]-1)*100,2),round((cl[-1]/cl[-6]-1)*100,2)
    cc=round(pair_corr(btcc,dict(zip(ks,cl)),30),2)
    return {'factor':key,'label':label,'as_of':ks[-1],'level':round(lvl,3 if unit=='%' else 2),'unit':unit,'chg_1d':c1,'chg_5d':c5,
            'chg_unit':'bp' if unit=='%' else '%','corr_btc_30d':cc,'effect':(effect_up if d5>0 else effect_down)}
macro=[
 mrow('US10Y','US 10-year Treasury yield',MAC['US10Y'],'%','Yields rose over 5 sessions: tighter money is usually a headwind for crypto, gold and growth stocks.','Yields fell over 5 sessions: easier financial conditions usually help crypto and growth stocks.',True),
 mrow('DXY','US dollar index',MAC['DXY'],'idx','The dollar firmed over 5 sessions: a stronger dollar usually weighs on crypto and gold.','The dollar weakened over 5 sessions: a softer dollar usually supports crypto and gold.',True),
 mrow('VIX','VIX (stock volatility)',MAC['VIX'],'idx','Fear rose over 5 sessions: risk-off moves tend to hit crypto together with stocks.','Fear eased over 5 sessions: calmer stocks usually let crypto breathe.',True),
 mrow('NDX','Nasdaq 100',[ (x[0],)+x[1:] for x in S['NDX'][-260:]],'idx','Tech stocks rose over 5 sessions: crypto has traded with tech recently (see its correlation).','Tech stocks fell over 5 sessions: a tech sell-off tends to drag crypto.',False),
 mrow('WTI','WTI crude oil',MAC['WTI'],'idx','Oil rose over 5 sessions: higher energy prices feed inflation worries and yields.','Oil fell over 5 sessions: easing energy prices cool inflation worries.',True),
 mrow('GOLDF','Gold futures',MAC['GOLDF'],'idx','Gold rose over 5 sessions: haven demand or a weaker dollar.','Gold fell over 5 sessions: less haven demand or a firmer dollar.',False),
]
# stablecoin liquidity
def capser(cid):
    d=get(f'https://api.coingecko.com/api/v3/coins/{cid}/market_chart?vs_currency=usd&days=35&interval=daily')['market_caps']
    return {dstr(t):v for t,v in d}
try:
    t_,u_=capser('tether'),capser('usd-coin'); ks=sorted(set(t_)&set(u_)); tot=[t_[k]+u_[k] for k in ks]
    macro.append({'factor':'STABLE','label':'Stablecoin supply (USDT + USDC)','as_of':ks[-1],'level':round(tot[-1]/1e9,1),'unit':'$bn',
      'chg_1d':round((tot[-1]/tot[-2]-1)*100,2),'chg_5d':round((tot[-1]/tot[-8]-1)*100,2),'chg_unit':'% (1d / 7d)','corr_btc_30d':None,
      'effect':'Stablecoin supply grew over 7 days: new dollars entering crypto, a liquidity tailwind.' if tot[-1]>tot[-8] else 'Stablecoin supply shrank over 7 days: dollars leaving crypto, a liquidity headwind.'})
except Exception as e: print('stable fail',e)
oiv=OI['BTC']
if oiv[0]: macro.append({'factor':'BTC_OI','label':'BTC futures open interest','as_of':now.strftime('%Y-%m-%d'),'level':round(oiv[0]/1e9,2),'unit':'$bn','chg_1d':None,'chg_5d':round(oiv[1],1),'chg_unit':'% (7d)','corr_btc_30d':None,
  'effect':'Leverage is building (open interest up over 7 days): moves can be sharper, both ways.' if oiv[1]>0 else 'Leverage is being cut (open interest down over 7 days): less fuel for squeezes.'})
R={'rows':rows,'prices':prices,'corr':corr,'macro':macro}

# ---------- analysis text, forecasts, files
now=dt.datetime.now(ZoneInfo('Europe/Budapest')).replace(microsecond=0)
GEN=now.isoformat(); RD=now.strftime('%Y-%m-%d')
DRV={a:DRIVERS.get('assets',{}).get(a) or 'No clear catalyst.' for a in ORDER}
EVENT=DRIVERS.get("event","").strip()
def f(a,x):
    if x is None: return 'n/a'
    if a in('SPX','NDX'): return f"{x:,.1f}"
    if x>=1000: return f"${x:,.0f}" if a!='GOLD' else f"${x:,.1f}"
    if x>=1: return f"${x:,.2f}"
    return f"${x:.4f}"
assets=[]
for r in R['rows']:
    a=r['asset']; h=r['horizon_days']; hl='5 trading days' if h==5 else '7 days'; hl2="5-session" if h==5 else "7-day"
    t=r['trend'].lower()
    trend_s={'downtrend':f"is in a downtrend: price is {abs(r['dist_ema50_pct']):.1f}% below its 50-day average and the 20-day average is below the 50-day",
             'uptrend':f"is in an uptrend: price is {r['dist_ema50_pct']:.1f}% above its 50-day average and the 20-day average is above the 50-day",
             'mixed':f"is mixed: price is {r['dist_ema50_pct']:+.1f}% from its 50-day average, with the 20-day and 50-day averages disagreeing"}[t]
    mom=f"It moved {r['chg_7d_pct']:+.1f}% over {hl} and {r['chg_30d_pct']:+.1f}% over 30 days (RSI {r['rsi14']:.0f})."
    if a=='BTC': link=f"Its 30-day correlation with the Nasdaq 100 is {r['corr_ndx_30d']:.2f}, so tech stocks still matter."
    elif a in('SPX','NDX'): link=f"Its 30-day correlation with BTC is {r['corr_btc_30d']:.2f}."
    elif a=='GOLD': link=f"It barely moves with BTC (30-day correlation {r['corr_btc_30d']:.2f}), so it diversifies a crypto book."
    else:
        rel=r['rel_vs_btc_7d_pct']
        link=(f"It follows BTC closely (30-day correlation {r['corr_btc_30d']:.2f}, beta {r['beta_btc_30d']:.2f}: about {r['beta_btc_30d']*1:.1f}% per 1% BTC move) "
              f"and {'beat' if rel>0 else 'lagged'} BTC by {abs(rel):.1f} points over 7 days.")
    lev=''
    if r['funding_8h_pct'] is not None:
        fr=r['funding_8h_pct']
        lev=(f" Funding is {'slightly negative (shorts pay)' if fr<0 else ('elevated (longs crowded)' if fr>=0.02 else 'neutral')} at {fr:.4f}% per 8h; "
             f"open interest {r['oi_chg_7d_pct']:+.1f}% in 7 days.")
    odds=(f"In similar past conditions ({r['similar_days']} days), it closed higher {hl} later {r['p_up_7d']}% of the time (all days: {r['base_up_7d']}%); "
          f"typical {hl2} range {f(a,r['range_7d_low'])}–{f(a,r['range_7d_high'])}.")
    r['drivers']=DRV[a]
    r['analysis']=(f"{r['name']} {trend_s}. {mom} {link}{lev} {odds} {EVENT}").strip()
    assets.append(r)
# forecasts log
def due(a,h,asof):
    d=dt.date.fromisoformat(asof)
    if a not in('SPX','NDX'): return (d+dt.timedelta(days=1)).isoformat(),(d+dt.timedelta(days=h)).isoformat()
    hol={dt.date(2026,12,25),dt.date(2027,1,1)}; out=[]; x=d
    while len(out)<h:
        x+=dt.timedelta(days=1)
        if x.weekday()<5 and x not in hol: out.append(x)
    return out[0].isoformat(),out[-1].isoformat()
fc=[]
for r in assets:
    d1,dh=due(r['asset'],r['horizon_days'],r['as_of'])
    fc.append({'id':f"{RD}-{r['asset']}",'made_on':RD,'asset':r['asset'],'base_date':r['as_of'],'base_price':r['price'],
      'p_up_1d':r['p_up_1d'],'range_1d_low':r['range_1d_low'],'range_1d_high':r['range_1d_high'],'due_1d':d1,
      'p_up_7d':r['p_up_7d'],'range_7d_low':r['range_7d_low'],'range_7d_high':r['range_7d_high'],'due_7d':dh,
      'close_1d':None,'up_1d':None,'in_range_1d':None,'brier_1d':None,'close_7d':None,'up_7d':None,'in_range_7d':None,'brier_7d':None,'status':'Pending'})
meta={'report_date':RD,'generated_at':GEN,
 'summary':None,
 'method':"Trend: price vs its 20- and 50-day averages. Chance up: how often the market closed higher 1 day and 7 days (5 trading days for indices) later in past days with the same trend and 7-day direction, over the last ~1,000 days (crypto, gold) or ~1,250 sessions (indices), shrunk toward 50% for small samples. Ranges: the middle 68% of 1-day and 7-day moves over the past year. Correlations and beta: 30 daily returns. Funding and open interest: OKX USDT perpetuals. Macro: Yahoo Finance; stablecoins: CoinGecko. Context only, not trade signals; every forecast is scored when its date passes."}
cr=[r for r in assets if r['group']=='Crypto']
alts=[r for r in cr if r['asset']!='BTC']
cnt={k:sum(1 for r in assets if r['trend']==k) for k in ('Uptrend','Downtrend','Mixed')}
parts=[]
for k,lbl in (('Downtrend','in a downtrend'),('Uptrend','in an uptrend'),('Mixed','mixed')):
    if cnt[k]: parts.append(f"{cnt[k]} {lbl}")
g=[r for r in assets if r['asset']=='GOLD'][0]
meta['core']=CORE_CRYPTO+['GOLD','SPX','NDX']; meta['extras']=[{'asset':a,'name':NAMES[a],'why':WHY.get(a)} for a in EXTRAS]
meta['summary']=(f"Of the {len(assets)} markets, {', '.join(parts)}. Altcoins move with BTC (30-day correlations {min(r['corr_btc_30d'] for r in alts):.2f}–{max(r['corr_btc_30d'] for r in alts):.2f}) "
 f"and with the Nasdaq 100 ({min(r['corr_ndx_30d'] for r in cr):.2f}–{max(r['corr_ndx_30d'] for r in cr):.2f}); gold's correlation with BTC is {g['corr_btc_30d']:.2f}. "
 + (DRIVERS.get('context','').strip()+' ' if DRIVERS.get('context') else '') + EVENT).strip()
# ---- score previous forecasts
prev=[]
if A.previous and os.path.exists(A.previous):
    try: prev=json.load(open(A.previous)).get('forecasts',[])
    except Exception as ex: print('previous analysis unreadable:',ex)
closes={a:{r[0]:r[4] for r in S[a]} for a in ORDER}
# coins no longer on the list still get their open forecasts scored
for a in sorted({p['asset'] for p in prev if p.get('up_7d') is None and p['asset'] not in closes}):
    try: closes[a]={r[0]:r[4] for r in binance(a)}
    except Exception as e: print('could not fetch closes to score',a,e)
for p in prev:
    a=p['asset']; cmap=closes.get(a,{})
    for hz in ('1d','7d'):
        if p.get('up_'+hz) is not None: continue
        c=cmap.get(p['due_'+hz])
        if c is None: continue
        up=c>p['base_price']; pr=p['p_up_'+hz]/100
        p['close_'+hz]=c; p['up_'+hz]=up; p['in_range_'+hz]=p['range_'+hz+'_low']<=c<=p['range_'+hz+'_high']; p['brier_'+hz]=round((pr-(1 if up else 0))**2,4)
    p['status']='Scored' if p.get('up_7d') is not None else ('1-day scored' if p.get('up_1d') is not None else 'Pending')
prev=[p for p in prev if p['made_on']!=RD]
fc=prev+fc
json.dump({'meta':meta,'assets':assets,'prices':R['prices'],'correlations':R['corr'],'macro':R['macro'],'forecasts':fc},open(os.path.join(A.out,'analysis.json'),'w'),ensure_ascii=False,indent=1)
D=os.path.join(A.out,'ds')+'/'; os.makedirs(D,exist_ok=True)
json.dump([meta],open(D+'ana_meta.json','w'),ensure_ascii=False)
json.dump(assets,open(D+'ana_assets.json','w'),ensure_ascii=False)
json.dump(R['prices'],open(D+'ana_prices.json','w'))
json.dump(R['corr'],open(D+'ana_corr.json','w'))
json.dump(R['macro'],open(D+'ana_macro.json','w'),ensure_ascii=False)
json.dump(fc,open(D+'ana_forecasts.json','w'))
print(meta['summary'])
print('forecasts:',len(fc),'scored 1d:',sum(1 for x in fc if x.get('up_1d') is not None),'scored 7d:',sum(1 for x in fc if x.get('up_7d') is not None))
