#!/usr/bin/env python3
"""Independent multi-market robustness research. No trades are placed."""
import argparse, csv, hashlib, json, math, os, statistics as st, sys
from collections import Counter,defaultdict
from dataclasses import dataclass,replace
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path
HERE=Path(__file__).resolve().parent
FROZEN=Path(os.getenv('ASTAR_V4', str(Path.cwd() if (Path.cwd()/'backtest.py').exists() else HERE.parent/'astar-strategy'))).resolve()
HASH='41f67d3086d1cf8277c38577b87089c00c96b0e4ecbb6d9eb874c83b5fad8f76'
assert hashlib.sha256((FROZEN/'backtest.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest()==HASH,'Frozen v0.1 file changed'
sys.path.insert(0,str(FROZEN))
from backtest import Indicators, Order, RULES, START, PERIODS, CUTOFF, load, align, metrics, run, score, legs, signal, verify_data
V4=next(r for r in RULES if r.name=='v4')
NOFAST=next(r for r in RULES if r.name=='v4_no_fast')
BH=next(r for r in RULES if r.name=='buy_hold')
MA=next(r for r in RULES if r.name=='ma30')
DIV={'510300':{'2021-01-18':.072,'2022-01-19':.075,'2023-01-16':.064,'2024-01-18':.069,'2025-06-18':.088,'2026-01-19':.123}, '159915':{}}
CAP={'510300':'.1','159915':'.2'}
PARAMS=('V4','N_no_fast','L_reenter','C_long')

@dataclass(frozen=True)
class Change:
 arm:str
 lookback:int=30
 window:int=30
 buffer:float=.25
 atr_exit:float=1.

SETS={k:Change(k) for k in PARAMS}
def trend_clear(x,i,v):
 p=x.c[i]; prev=x.hi(v.lookback,i-1);atr=x.atr(i)
 return p>prev and p-prev>=v.buffer*atr and p>x.ma(60,i)>x.ma(60,i-5)
def L_gate(x,i,anchor,v):
 return anchor is not None and 3<=i-anchor<=v.window and trend_clear(x,i,v)

def replay(x,v,start,end,fee=.001,delay=1):
 if v.arm in ('V4','N_no_fast','BH','MA30'):
  rule={'V4':V4,'N_no_fast':NOFAST,'BH':BH,'MA30':MA}[v.arm]
  return run(x,replace(rule,atr_mult=v.atr_exit),start,end,fee=fee,delay=delay)
 if v.arm not in ('L_reenter','C_long'):raise ValueError(v.arm)
 eq_h=0.;cash=1.;mode='flat';work=None;rows=[];orders=[];cycles=[];blocked=Counter()
 cycle_i=0;cycle_nav=0.;cycle_kind='';revlow=0.;trend_since=None;anchor=None;events=[]
 cfg=replace(V4,atr_mult=v.atr_exit)
 for i,b in enumerate(x.bars):
  d=b['date'];e=x.execution[i]
  if d<start or d>end:continue
  if i<65 or e is None:raise ValueError('warm-up or execution rows missing '+d)
  px=e['open'];pre=cash+eq_h*px
  if work and work.due<=i:
   w=eq_h*px/pre;buy=w<work.target-1e-12;sell=w>work.target+1e-12
   transition=work.why.startswith('convert')
   block=not e.get('can_fill',True) or (buy and e.get('up_block',False)) or (sell and e.get('down_block',False))
   if not transition and block:
    blocked['unavailable' if not e.get('can_fill',True) else ('limit_up' if buy else 'limit_down')]+=1
   else:
    prior=eq_h;notional=0. if transition else (work.target*pre-eq_h*px)/(1+work.target*fee*(1 if buy else -1))
    eq_h=0. if work.target==0 and not transition else max(0.,eq_h+notional/px)
    cash-=notional+fee*abs(notional)
    if abs(cash)<1e-12:cash=0.
    if eq_h and not prior:
     cycle_i=i;cycle_nav=pre;cycle_kind=work.why;anchor=None
    if not eq_h and prior:
     net=cash/cycle_nav-1
     anchor=(i if mode=='trend' and trend_since is not None and i-trend_since>=10 and net>0 else None)
     cycles.append(dict(entry=x.bars[cycle_i]['date'],exit=d,entry_kind=cycle_kind,exit_kind=work.why,net=net,sessions=i-cycle_i))
    if work.mode=='trend' and mode!='trend':trend_since=i
    elif work.mode!='trend':trend_since=None
    orders.append(dict(signal=x.bars[work.sig]['date'],fill=d,why=work.why,target=work.target,turn=abs(notional)/pre,fee=fee*abs(notional),lag_sessions=i-work.sig))
    mode=work.mode;revlow=work.revlow;work=None
  nav=cash+eq_h*e['close'];rows.append(dict(date=d,nav=nav,exposure=eq_h*e['close']/nav,mode=mode))
  if work:continue
  order=None
  if v.arm=='L_reenter':
   order=signal(x,i,cfg,mode,eq_h>0,cycle_i,cycle_i,revlow)
   if not eq_h and order is None and L_gate(x,i,anchor,v):
    order=(1.,'trend','long_anchor_reentry',0.)
    events.append({'signal':d,'anchor':x.bars[anchor]['date']})
  else:
   if eq_h and x.trend_exit(i,cfg):order=(0.,'flat','trend_failed',0.)
   elif not eq_h and trend_clear(x,i,v):order=(1.,'trend','long_anchor_entry',0.)
  if order:
   t,m,w,l=order;work=Order(i+delay,t,m,w,i,l)
 return dict(rows=rows,orders=orders,cycles=cycles,blocked=dict(blocked),pending_at_end=work.why if work else None,events=events)

def cause_adjust(raw,divs,cap):
 # Forward-only economically adjusted prices: no future dividend scales any earlier bar.
 s=1.;a=[];e=[];flags=[]
 tick=Decimal('.001');cap=Decimal(cap)
 for i,r in enumerate(raw):
  d=r['date'];z=Decimal(str(divs.get(d,0.)));ref=None
  if i:
   pc=Decimal(str(raw[i-1]['close']));ref=(pc-z).quantize(tick,rounding=ROUND_HALF_UP)
   if ref<=0:raise ValueError(f'invalid cash distribution reference {d}')
   if z:s*=float(pc/(pc-z))
  elif z:raise ValueError('cash distribution on first row without prev close')
  adj=r|{k:r[k]*s for k in ('open','high','low','close')}
  o=Decimal(str(r['open']))
  # A quote more than two ticks outside the nominal band is an unresolved
  # reference/action irregularity. Delay both sides; vendor qfq never enters fills.
  unknown=bool(ref and (o>(ref*(1+cap)).quantize(tick,rounding=ROUND_HALF_UP)+2*tick or o<(ref*(1-cap)).quantize(tick,rounding=ROUND_HALF_UP)-2*tick))
  if unknown:flags.append(d)
  up=o>=(ref*(1+cap)).quantize(tick,rounding=ROUND_HALF_UP) if ref else False
  down=o<=(ref*(1-cap)).quantize(tick,rounding=ROUND_HALF_UP) if ref else False
  a.append(adj)
  e.append(dict(date=d,open=adj['open'],close=adj['close'],can_fill=r['volume']>0 and not unknown,up_block=up,down_block=down))
 return a,e,flags

def describe(x,res,up):
 m=metrics(res,up);m.pop('main_leg_details',None)
 wins=sorted((math.log1p(q['net']) for q in res['cycles'] if q['net']>0),reverse=True)
 m['top_two_profitable_trades_share']=sum(wins[:2])/sum(wins) if wins else None
 m['losing_closed_trades']=sum(q['net']<0 for q in res['cycles'])
 m['new_L_signals']=len(res.get('events',[]))
 idx={b['date']:i for i,b in enumerate(x.bars)}
 reg=defaultdict(lambda:dict(sessions=0,log_return=0.,sum_exposure=0.))
 prev=1.
 for b in res['rows']:
  i=idx[b['date']]
  if i<61:raise ValueError('not enough prior sessions for regime diagnostic')
  p=x.c[i-1]/x.c[i-61]-1
  k='up' if p>.10 else 'down' if p<-.10 else 'flat'
  r=reg[k];r['sessions']+=1;r['log_return']+=math.log(b['nav']/prev);r['sum_exposure']+=b['exposure'];prev=b['nav']
 m['regime']={k:dict(sessions=v['sessions'],log_return=v['log_return'],average_exposure=v['sum_exposure']/v['sessions']) for k,v in reg.items()}
 return m

def vary(v):
 if v.arm in ('N_no_fast','V4'):
  return [replace(v,atr_exit=x) for x in (.75,1.25)]
 out=[replace(v,lookback=n) for n in (25,35)]+[replace(v,buffer=z) for z in (0.,.5)]
 if v.arm=='L_reenter':out += [replace(v,window=n) for n in (25,35)]
 return out

def trial(x, transfers=False):
 up=legs(x.bars)
 periods=PERIODS|{str(y):(max(START,f'{y}-01-01'),min(CUTOFF,f'{y}-12-31')) for y in (2023,2024,2025,2026)}
 sets=list(SETS.values())+([Change('BH'),Change('MA30')] if transfers else [])
 summary={p:{q.arm:describe(x,replay(x,q,*period),up) for q in sets} for p,period in periods.items()}
 stress={f'{round(c*1e4)}bp_D{d}':{q.arm:describe(x,replay(x,q,*PERIODS['test'],fee=c,delay=d),up) for q in sets} for c,d in ((.0025,1),(.005,1),(.001,2),(.005,2))}
 perturb={q.arm:[{'config':v.__dict__,'metrics':describe(x,replay(x,v,*PERIODS['test']),up)} for v in vary(q)] for q in SETS.values()}
 summary['walk']=[]
 for y in (() if transfers else (2023,2024,2025,2026)):
  a=max(PARAMS,key=lambda k:(score(describe(x,replay(x,SETS[k],START,f'{y-1}-12-31'),up)),k=='V4'))
  summary['walk'].append({'year':y,'arm':a,'net':summary[str(y)][a]['return']})
 return {'metrics':summary,'stress':stress,'perturbations':perturb}

def pass_conditions(primary,transfers,choice,selected):
 m=primary['metrics'];choice_metrics=m['test'][choice];base=m['test']['V4'];full=m['full'][choice]
 diff=lambda p:p[choice]['return']-p['V4']['return']
 rdiff=diff(m['test']);mdd=choice_metrics['mdd']-base['mdd']
 leg=(choice_metrics['mid_leg_exposure'] or 0.)-(base['mid_leg_exposure'] or 0.)
 tx={sym:v['metrics']['test'] for sym,v in transfers.items()}
 guard={}
 guard['development_selected_challenger']=choice!='V4' and choice==selected
 guard['primary_late_return_and_economic_improvement']=rdiff>=-.02 and (mdd>=.01 or (leg>=.05 and mdd>=-.01))
 guard['neither_later_year_lost_more_than_3pp']=all(diff(m[str(y)])>=-.03 for y in (2025,2026)) and any(diff(m[str(y)])>0 for y in (2025,2026))
 guard['primary_25bp_and_extra_open_noninferiority']=all(diff(primary['stress'][k])>=-.02 for k in ('25bp_D1','10bp_D2'))
 guard['transfer_no_material_degradation_in_either']=len(tx)==2 and all(diff(z)>=-.05 and z[choice]['mdd']>=z['V4']['mdd']-.02 for z in tx.values())
 guard['one_transfer_clear_downside_improvement']=any(diff(z)>=-.02 and z[choice]['mdd']>=z['V4']['mdd']+.01 for z in tx.values())
 guard['minimal_trade_count']=full['completed_trades']>=10 and choice_metrics['completed_trades']>=5 and len(tx)==2 and all(z[choice]['completed_trades']>=5 for z in tx.values())
 regimes=[choice_metrics]+[z[choice] for z in tx.values()]
 guard['adequate_observed_regime_cells']=len(regimes)==3 and all(all(q['regime'].get(k,{}).get('sessions',0)>=30 for k in ('up','flat','down')) for q in regimes)
 guard['not_concentrated_in_two_winners']=all((p[choice]['top_two_profitable_trades_share'] is not None and p['V4']['top_two_profitable_trades_share'] is not None and p[choice]['top_two_profitable_trades_share']<=.80 and p[choice]['top_two_profitable_trades_share']<=p['V4']['top_two_profitable_trades_share']+.10) for p in (m['full'],m['test']))
 z=primary['perturbations'][choice]
 guard['parameter_neighbors_stable']=bool(z) and sum(abs(q['metrics']['return']-base['return'])<=.05 and abs(q['metrics']['mdd']-base['mdd'])<=.03 for q in z)*3>=len(z)*2
 return guard

def old_r_diagnostic(x):
 # Ask why iteration 02 quick resumes won and lost before reading the new ETF tests.
 # Dates and outcomes are already known historical diagnostics, not optimization targets.
 matched={'2021-12-13':'short re-entry, negative relative 10-session outcome','2024-12-02':'short re-entry, negative relative 10-session outcome','2025-10-24':'short re-entry, negative relative 10-session outcome','2026-06-15':'short re-entry, positive relative 10-session outcome'}
 out=[]
 for i,b in enumerate(x.bars):
  if b['date'] not in matched:continue
  a=x.atr(i);out.append({'short_signal':b['date'],'outcome':matched[b['date']],'gap_from_prior_30_high_in_atr':round((x.c[i]-x.hi(30,i-1))/a,3),'SMA60_price_margin_atr':round((x.c[i]-x.ma(60,i))/a,3),'SMA60_slope_5':round((x.ma(60,i)/x.ma(60,i-5)-1),5),'passes_long_price_gate':trend_clear(x,i,SETS['L_reenter'])})
 return out

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--data',type=Path,default=FROZEN/'private-data')
 p.add_argument('--transfer',type=Path,default=HERE/'private-data')
 p.add_argument('--out',type=Path,default=HERE/'results')
 a=p.parse_args()
 declaration=json.loads((HERE/'ITERATION03_FREEZE.json').read_text())
 assert hashlib.sha256((HERE/'ITERATION03_PROTOCOL.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()==declaration['sha256']
 verify_data(a.data);bars=load(a.data/'index.csv');adj=load(a.data/'etf-adjusted.csv');raw=load(a.data/'etf-raw.csv')
 mainx=Indicators(bars,align(bars,adj,raw)[0]);matched=old_r_diagnostic(mainx)
 # Select once from primary development, before any new transfer prices are loaded by this script.
 up=legs(mainx.bars)
 dev={k:score(describe(mainx,replay(mainx,q,*PERIODS['development']),up)) for k,q in SETS.items()}
 choice=max(PARAMS,key=lambda k:(dev[k],k=='V4'))
 primary=trial(mainx)
 ext={};sources={}
 manifestfile=a.transfer/'provenance03.json'
 if manifestfile.exists():
  manifest=json.loads(manifestfile.read_text())
  for sym,data in manifest['symbols'].items():
   f=a.transfer/f'{sym}-raw.csv'
   if hashlib.sha256(f.read_bytes()).hexdigest()!=data['sha256']:raise ValueError(f'{sym} quote hash mismatch')
   raw=load(f);adj,exe,flags=cause_adjust(raw,DIV[sym],CAP[sym]);x=Indicators(adj,exe)
   est=trial(x,True);ext[sym]=est
   sources[sym]=dict(data,cash_actions=DIV[sym],daily_limit=CAP[sym],unknown_action_guard_dates=flags,main_sessions_missing_in_transfer=sorted({b['date'] for b in bars}-{r['date'] for r in raw}),vendor_qfq_diff_days=sum(r['close']!=r['qfq_close_diagnostic'] for r in raw))
 checks=pass_conditions(primary,ext,choice,choice)
 each_arm_gate={k:pass_conditions(primary,ext,k,choice) for k in PARAMS if k!='V4'}
 a.out.mkdir(parents=True,exist_ok=True)
 j=dict(declaration=declaration,selection=choice,development_score=dev,short_resume_matched_diagnostic=matched,primary=primary,transfer=ext,sources=sources,checks=checks,diagnostic_checks_by_challenger=each_arm_gate,pass_history_gate=all(checks.values()))
 (a.out/'iteration03_summary.json').write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n')
 keys=('asset','period','rule','sessions','return','cagr','mdd','exposure','mid_leg_exposure','completed_trades','top_two_profitable_trades_share','turnover_annual','new_L_signals')
 with (a.out/'iteration03_summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,keys,extrasaction='ignore');w.writeheader()
  for sym,s in {'000688_to_588000':primary,**ext}.items():
   for d,rs in s['metrics'].items():
    if d=='walk':continue
    for arm,r in rs.items():w.writerow({'asset':sym,'period':d,'rule':arm,**r})
 print(json.dumps({'selection':choice,'gate':all(checks.values()),'checks':checks,'transfer':list(ext)},ensure_ascii=False))
if __name__=='__main__':main()
