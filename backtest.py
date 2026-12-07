#!/usr/bin/env python3
"""Reproducible, standard-library backtest. No orders, no brokerage integration."""
import argparse, csv, datetime as dt, json, math, pathlib, statistics as st, hashlib
from collections import Counter
from dataclasses import dataclass, replace
from html import escape

START='2021-03-01'
CUTOFF='2026-12-04'
PERIODS={'development':(START,'2022-12-31'),'validation':('2023-01-01','2024-12-31'),'test':('2025-01-01',CUTOFF),'full':(START,CUTOFF)}
class Indicators:
 def __init__(self, bars, execution=None):
  self.bars=bars
  self.execution=execution or bars
  self.c=[r['close'] for r in bars]
  self.tr=[max(r['high']-r['low'],abs(r['high']-self.c[max(0,i-1)]),abs(r['low']-self.c[max(0,i-1)])) for i,r in enumerate(bars)]
  self.rolling={}
  self.vol=[r['amount'] for r in bars]
 def ref(self, field, mode, window, end):
  if end+1<window: return math.nan
  key=(field,mode,window,end)
  if key not in self.rolling:
   a=getattr(self,field)[end-window+1:end+1]
   self.rolling[key]={'avg':lambda:st.fmean(a),'max':lambda:max(a),'min':lambda:min(a)}[mode]()
  return self.rolling[key]
 def ma(self,w,i):return self.ref('c','avg',w,i)
 def atr(self,i):return self.ref('tr','avg',14,i)
 def hi(self,w,i):return self.ref('c','max',w,i)
 def low(self,w,i):return self.ref('c','min',w,i)
 def base(self,i,n=20,low=15):
  return self.c[i]>self.ma(30,i) and self.c[i]>self.hi(n,i-1) and sum(self.c[j]<=self.ma(30,j) for j in range(i-20,i))>=low
 def cont(self,i,n):
  return self.c[i]>self.hi(n,i-1) and self.c[i]>self.ma(30,i)>self.ma(30,i-5)
 def reversal(self,i):
  j=i-1; b=self.bars[j]
  rng=b['high']-b['low']
  return self.c[j-1]<=.92*self.hi(30,j-1) and self.c[j]>=1.03*self.c[j-1] and self.vol[j]>=self.ref('vol','avg',20,j-1) and rng>0 and (self.c[j]-b['low'])/rng>=.70 and self.c[i]>=self.c[j]
 def trend_exit(self,i,args):
  below=all(self.c[j]<self.ma(15,j) for j in range(i-args.confirm+1,i+1))
  return self.c[i]<self.ma(15,i)-args.atr_mult*self.atr(i) or below

@dataclass(frozen=True)
class Rule:
 name:str
 method:str='staged'
 n:int=20
 stage:float=.3
 reversal:bool=True
 atr_mult:float=1.
 confirm:int=3
 continuation:bool=True

RULES=[
Rule('buy_hold','hold'),
Rule('ma30','ma'),
Rule('donchian40_20','don'),
Rule('v4','v4',stage=1,continuation=False),
Rule('v4_no_fast','v4',stage=1,reversal=False,continuation=False),
Rule('v4_plus_cont','v4',stage=1,continuation=True),
Rule('staged20'),
Rule('staged20_no_fast',reversal=False),
Rule('staged30',n=30),
]
CAND=[x for x in RULES if x.method in ('staged','v4')]
@dataclass
class Order:
 due:int
 target:float
 mode:str
 why:str
 sig:int
 revlow:float=0.

def signal(x,i,cfg,mode,position,cycle,cycle_i,revlow):
 p=x.c[i]
 if cfg.method=='hold': return (1.,'trend','buy_hold',0.) if not position else None
 if cfg.method=='ma': 
  bull=p>x.ma(30,i)
  return (1.,'trend','ma_up',0.) if bull and not position else (0.,'flat','ma_down',0.) if position and not bull else None
 if cfg.method=='don':
  return (1.,'trend','don_up',0.) if not position and p>x.hi(40,i-1) else (0.,'flat','don_down',0.) if position and p<x.low(20,i-1) else None
 base=x.base(i,cfg.n)
 cont=cfg.continuation and x.cont(i,cfg.n)
 reverse=cfg.reversal and x.reversal(i)
 ex=x.trend_exit(i,cfg)
 if position:
  if mode=='reversal':
   rstop=p<=max(.94*x.bars[cycle_i]['open'],revlow) or all(x.c[j]<x.ma(10,j) for j in (i-1,i)) or i-cycle_i+1>=15
   if cfg.method=='v4' and rstop:return (0.,'flat','reversal_failed',0.)
   if cfg.method=='staged' and (ex or rstop):return (0.,'flat','early_reversal_failed',0.)
   if base or cont:
    if cfg.method=='v4':return (1.,'trend','convert',0.)
    if x.execution[i]['close']>x.execution[cycle_i]['open'] and p>x.hi(10,i-1):
     return (1.,'trend','add_on_confirmation',0.)
    return (cfg.stage,'starter','convert_starter',0.)
   return None
  if ex:return (0.,'flat','trend_failed',0.)
  if mode=='starter' and x.execution[i]['close']>x.execution[cycle_i]['open'] and p>x.hi(10,i-1) and p>x.ma(30,i) and i>cycle_i:
   return (1.,'trend','add_on_breakout',0.)
  return None
 if base or cont: 
  return (1. if cfg.method=='v4' else cfg.stage,'trend' if cfg.method=='v4' else 'starter','base_breakout' if base else 'trend_reentry',0.)
 if reverse: return (1. if cfg.method=='v4' else cfg.stage,'reversal','fast_reversal',x.bars[i-1]['low'])
 return None

def load(p):
 with open(p,newline='') as f:
  r=list(csv.DictReader(f))
 out=[]
 for a in r:
  row={'date':a['date'], **{k:float(v) for k,v in a.items() if k!='date'}}
  dt.date.fromisoformat(row['date'])
  if not 0<row['low']<=min(row['open'],row['close'])<=max(row['open'],row['close'])<=row['high'] or row['volume']<0:
   raise ValueError(f'invalid daily bar: {p} {row}')
  out.append(row)
 if [a['date'] for a in out]!=sorted({a['date'] for a in out}):raise ValueError('unordered or duplicate dates')
 return out

def align(index, adjusted, raw):
 adj={r['date']:r for r in adjusted};raw={r['date']:r for r in raw}
 if adj.keys()!=raw.keys():raise ValueError('ETF adjusted/raw calendars differ')
 absent=Counter(); exe=[]
 prev=None
 for s in index:
  d=s['date']
  x=adj.get(d)
  if not x:
   absent['missing_before_launch' if d<min(adj) else 'missing_session']+=1
   if prev is not None:exe.append({'date':d,'open':prev,'close':prev,'can_fill':False,'up_block':False,'down_block':False})
   else:exe.append(None)
   continue
  y=raw[d]
  old=raw.get(exe[-1]['date']) if exe and exe[-1] is not None else None
  if old is None and prev is not None:
   old=last_raw
  c=old['close'] if old else None
  tick=.001
  delta=round(1.2*c/tick)*tick if c else math.inf
  down=round(.8*c/tick)*tick if c else -math.inf
  exe.append({'date':d,'open':x['open'],'close':x['close'],'can_fill':y['volume']>0,'up_block':y['open']>=delta-tick/10,'down_block':y['open']<=down+tick/10})
  last_raw=y;prev=x['close']
 return exe,dict(absent)

def run(idx,r,start,end,fee=.001,delay=1):
 X=idx;h=0.;cash=1.;mode='flat';work=None;rows=[];orders=[];cycles=[];blocked=Counter();revlow=0.;csig=None
 cycle_i=0;cycle_base=0.;cycle_kind='';sig_mapped={}
 for i,b in enumerate(X.bars):
  d=b['date'];ex=X.execution[i]
  if d<start or d>end:continue
  if i<55 or ex is None:raise ValueError(f'needs 55 warmup sessions and ETF quotes at {d}')
  p=ex['open']; prevnav=cash+h*p
  if r.method=='hold' and not rows: work=Order(i,1.,'trend','buy_hold',i)
  if work and work.due<=i:
   oldw=h*p/prevnav
   buy=oldw<work.target-1e-12
   sell=oldw>work.target+1e-12
   state_only=work.why.startswith('convert')
   block=not ex.get('can_fill',True) or (buy and ex.get('up_block',False)) or (sell and ex.get('down_block',False))
   if not state_only and block:
    blocked['unavailable' if not ex.get('can_fill',True) else ('limit_up' if buy else 'limit_down')]+=1
   else:
    prior_h=h
    delta=0. if state_only else (work.target*prevnav-h*p)/(1+work.target*fee*(1 if buy else -1))
    h=0. if work.target==0 and not state_only else max(0.,h+delta/p)
    cash=cash-delta-fee*abs(delta)
    if abs(cash)<1e-12:cash=0.
    if h and not prior_h:
     cycle_i=i;csig=i;cycle_base=prevnav;cycle_kind=work.why
    if not h and prior_h:
     cycles.append({'entry':X.bars[cycle_i]['date'],'exit':d,'entry_kind':cycle_kind,'exit_kind':work.why,'net':cash/cycle_base-1,'sessions':i-cycle_i})
    orders.append({'signal':X.bars[work.sig]['date'],'fill':d,'why':work.why,'target':work.target,'turn':abs(delta)/prevnav,'fee':fee*abs(delta),'lag_sessions':i-work.sig})
    mode=work.mode;revlow=work.revlow;work=None
  nav=cash+h*ex['close']
  rows.append({'date':d,'nav':nav,'exposure':h*ex['close']/nav,'mode':mode})
  # Live order persists through broker-like delayed fill, no use of intraday highs/lows to backfill.
  if not work and r.method!='hold':
   decision=signal(X,i,r,mode,h>0,csig,cycle_i,revlow)
   if decision:
    target,newmode,why,floor=decision
    work=Order(i+delay,target,newmode,why,i,floor)
 if not rows:raise ValueError('empty evaluation segment')
 return {'rows':rows,'orders':orders,'cycles':cycles,'blocked':dict(blocked),'pending_at_end':work.why if work else None}

def legs(index,threshold=.12):
 # Ex-post directional changes; endpoints use observed extreme, confirmation occurs later.
 first=index[0];high=low=first;trend='unknown';result=[]
 for b in index[1:]:
  p=b['close']
  if trend=='unknown':
   if p<low['close']:low=b
   if p>high['close']:high=b
   if p>=low['close']*(1+threshold):trend='up';high=b
   elif p<=high['close']*(1-threshold):trend='down';low=b
  elif trend=='up':
   if p>high['close']:high=b
   elif p<=high['close']*(1-threshold):
    result.append({'start':low['date'],'end':high['date'],'strength':high['close']/low['close']-1})
    low=b;trend='down'
  else:
   if p<low['close']:low=b
   elif p>=low['close']*(1+threshold):high=b;trend='up'
 return result

def metrics(res,up=()):
 rows=res['rows'];n=len(rows);years=n/252
 wealth=[1.]+[r['nav'] for r in rows];dist=[b/a-1 for a,b in zip(wealth,wealth[1:])]
 peak=1.;mdd=0.
 for v in wealth:
  peak=max(peak,v);mdd=min(mdd,v/peak-1)
 cagr=wealth[-1]**(1/years)-1
 sd=st.stdev(dist) if len(dist)>1 else 0.
 cycles=res['cycles'];wins=[c['net'] for c in cycles if c['net']>0]; pg=[c['net'] for c in cycles if c['net']<=0]
 dates={x['date']:i for i,x in enumerate(rows)}; exposures=[]
 for l in up:
  if l['start'] not in dates or l['end'] not in dates:continue
  a,z=dates[l['start']],dates[l['end']]
  d=z-a;part=rows[a+math.floor(.2*d):a+math.ceil(.8*d)+1]
  exposures.append({**l,'exposure':st.fmean(p['exposure'] for p in part)})
 turn=sum(r['turn'] for r in res['orders'])
 return {'sessions':n,'return':wealth[-1]-1,'cagr':cagr,'mdd':mdd,'sharpe':(st.fmean(dist)/sd*math.sqrt(252) if sd>0 else None),'calmar':(cagr/-mdd if mdd<0 else None),'turnover_annual':turn/years,'fills':sum(o['turn']>1e-12 for o in res['orders']),'completed_trades':len(cycles),'win_rate':len(wins)/len(cycles) if cycles else None,'average_win':st.fmean(wins) if wins else None,'average_loss':st.fmean(pg) if pg else None,'exposure':st.fmean(r['exposure'] for r in rows),'completed_up_legs':len(exposures),'mid_leg_exposure':st.fmean(l['exposure'] for l in exposures) if exposures else None,'blocked':res['blocked'],'pending_at_end':res['pending_at_end'],'main_leg_details':exposures}

def score(m):return m['cagr']+m['mdd']-.1*max(0,m['turnover_annual']-5)
def choose(m):
 return max(CAND,key=lambda c:(score(m[c.name]),-int(c.method=='staged'),-int(c.reversal),-int(c.continuation)))

def write_curve(out,results):
 colors={'buy_hold':'#555d68','v4':'#4c71ad','selected':'#d24a36','ma30':'#569774','donchian40_20':'#96288e'}
 xmin,xmax=64,906;ymin,ymax=94,405
 from itertools import groupby
 monthly=lambda v:[list(group)[-1] for _,group in groupby(v['rows'],lambda p:p['date'][:7])]
 series={k:[round(r['nav'],2) for r in monthly(v)] for k,v in results.items()}
 yl=math.log(min(min(a) for a in series.values())*.9);yu=math.log(max(max(a) for a in series.values())*1.1)
 def Y(v):return ymax-(math.log(v)-yl)/(yu-yl)*(ymax-ymin)
 def X(i,n):return xmin+(xmax-xmin)*i/max(1,n-1)
 base=monthly(next(iter(results.values())));n=len(base)
 a=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 465" role="img" aria-label="STAR50 ETF timing equity curves">','<rect width="960" height="465" fill="#fff"/>','<g font-family="DejaVu Sans" fill="#192231"><text x="64" y="29" font-size="23" font-weight="700">STAR50 timing | 588000 ETF T+1 open</text>','<text x="64" y="54" font-size="14">10 bps each side; rounded monthly log NAV; hypothetical. Retrospective, not paper/live performance.</text>']
 for v in (.4,.5,.6,.8,1.,1.25,1.5,2.,2.5,3.,4.):
  if yl<math.log(v)<yu:
   y=Y(v);a +=[f'<line x1="{xmin}" y1="{y:.1f}" x2="{xmax}" y2="{y:.1f}" stroke="#e0e4ed"/>',f'<text x="25" y="{y+4:.1f}" font-size="11">{v:g}x</text>']
 for yr in range(2021,2027):
  hit=next((i for i,x in enumerate(base) if x['date']>=str(yr)+'-01-01'),None)
  if hit is not None:
   xx=X(hit,n);a +=[f'<line x1="{xx:.1f}" y1="{ymin}" x2="{xx:.1f}" y2="{ymax}" stroke="#'+('a5b3c7' if yr in (2023,2025) else 'e0e4ed')+'"/>',f'<text x="{xx:.1f}" y="433" font-size="13">{yr}</text>']
 for j,(lab,v) in enumerate(series.items()):
  color=colors.get(lab,'#333');points=' '.join(f'{X(i,len(v)):.1f},{Y(z):.1f}' for i,z in enumerate(v))
  a += [f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2"/>',f'<text x="{64+j*175}" y="77" fill="{color}" font-weight="600" font-size="13">{escape(lab)}</text>']
 a += ['</g></svg>'];out.write_text('\n'.join(a)+'\n')

def verify_data(path):
 manifest=json.loads((path/'provenance.json').read_text())
 expected={'index.csv','etf-raw.csv','etf-adjusted.csv'}
 if set(manifest['series'])!=expected:
  raise ValueError('incomplete provenance coverage')
 for name in expected:
  digest=hashlib.sha256((path/name).read_bytes()).hexdigest()
  if digest!=manifest['series'][name]['canonical_sha256']:
   raise ValueError(f'quote file differs from canonical manifest: {name}')
 return manifest

def main():
 p=argparse.ArgumentParser();p.add_argument('--data',type=pathlib.Path,default=pathlib.Path('private-data'));p.add_argument('--out',type=pathlib.Path,default=pathlib.Path('results'));a=p.parse_args()
 a.out.mkdir(parents=True,exist_ok=True)
 verify_data(a.data)
 bars=load(a.data/'index.csv'); adj=load(a.data/'etf-adjusted.csv');raw=load(a.data/'etf-raw.csv')
 if bars[-1]['date']<CUTOFF or adj[-1]['date']<CUTOFF:raise ValueError('source does not meet declared cutoff')
 ex,missing=align(bars,adj,raw);bars_by_date={b['date']:i for i,b in enumerate(bars)};idx=Indicators(bars,ex);ups=legs(bars)
 summary={};artifacts={}
 for label,(beg,end) in PERIODS.items():
  allruns={r.name:run(idx,r,beg,end) for r in RULES}
  summary[label]={k:metrics(res,ups) for k,res in allruns.items()};artifacts[label]=allruns
 chosen=choose(summary['development'])
 walk=[]
 for yr in (2023,2024,2025,2026):
  cut=f'{yr-1}-12-31';beg=f'{yr}-01-01';end=min(f'{yr}-12-31',CUTOFF)
  choice=choose({r.name:metrics(run(idx,r,START,cut)) for r in CAND})
  walk.append({'year':yr,'chosen_in_prior_years':choice.name,'result':metrics(run(idx,choice,beg,end),ups),'v4':metrics(run(idx,RULES[3],beg,end),ups)})
 stress={}
 for r in {chosen,RULES[3]}:
  stress[r.name]={f'fee_bps_{int(f*10000)}_delay_{delay}':metrics(run(idx,r,*PERIODS['test'],fee=f,delay=delay),ups) for f,delay in [(0,1),(.001,1),(.0025,1),(.005,1),(.001,2)]}
  if r.method=='staged':
   variants=[replace(r,n=n) for n in (15,20,30)]+[replace(r,stage=x) for x in (.3,.5,1.)]+[replace(r,atr_mult=x) for x in (.75,1.25)]+[replace(r,confirm=x) for x in (2,4)]
  else:
   variants=[replace(r,n=n) for n in (15,20,30)]+[replace(r,atr_mult=x) for x in (.75,1.25)]+[replace(r,confirm=x) for x in (2,4)]
  for v in variants:
   stress[r.name][f'n{v.n}_stage{v.stage}_atr{v.atr_mult}_confirm{v.confirm}']=metrics(run(idx,v,*PERIODS['test']),ups)
 etf_own=Indicators(adj,[ex[bars_by_date[r['date']]] for r in adj])
 etf_own_metrics={r.name:metrics(run(etf_own,r,*PERIODS['full'])) for r in {RULES[0],RULES[3],chosen}}
 diagnostic=Indicators(bars)
 long_start='2020-07-23'
 diagnostic_m={r.name:metrics(run(diagnostic,r,long_start,CUTOFF),ups) for r in (RULES[0],RULES[3],chosen)}
 out={'rules':[r.__dict__ for r in RULES],'start':START,'end':CUTOFF,'market':{'index_sessions':len(bars),'ETF_sessions':len(adj),'ETF_raw_adjust_diff_days':sum(abs(x['open']-y['open'])>1e-8 or abs(x['close']-y['close'])>1e-8 for x,y in zip(adj,raw)),'missing':missing}, 'selected':chosen.name,'score':{r.name:score(summary['development'][r.name]) for r in CAND},'metrics':summary,'yearly_walk_forward':walk,'stress':stress,'index_only_from_official_launch':diagnostic_m,'ETF_signal_and_fill_same_instrument_diagnostic':etf_own_metrics}
 (a.out/'metrics.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 fields=['period','rule','sessions','return','cagr','mdd','sharpe','calmar','turnover_annual','fills','completed_trades','win_rate','average_win','average_loss','exposure','completed_up_legs','mid_leg_exposure']
 with (a.out/'summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
  for k,g in summary.items():
   for m,r in g.items():w.writerow({'period':k,'rule':m,**r})
 f=artifacts['full'];data={k:f[k] for k in ('buy_hold','v4','ma30','donchian40_20')}
 if chosen.name!='v4':data['selected']=f[chosen.name]
 write_curve(a.out/'equity.svg',data)
 for name in {'v4',chosen.name}:
  f=artifacts['full'][name];test=artifacts['test'][name]
  (a.data/f'diagnostics-{name}.json').write_text(json.dumps({
   'worst_closed_full':sorted(f['cycles'],key=lambda x:x['net'])[:8],
   'best_closed_full':sorted(f['cycles'],key=lambda x:-x['net'])[:8],
   'test_orders':test['orders'],'test_cycles':test['cycles']
  },ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'selected':chosen.name,'market':out['market'],'score':out['score']},ensure_ascii=False))
if __name__=='__main__':main()
