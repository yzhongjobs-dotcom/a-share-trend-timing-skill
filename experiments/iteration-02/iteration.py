#!/usr/bin/env python3
"""Fixed iteration 02 research, no brokerage or live signals."""
import argparse, csv, hashlib, json, math, os, statistics as st, sys
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parent
FROZEN=Path(os.environ.get('ASTAR_V4',Path.cwd() if (Path.cwd()/'backtest.py').exists() else HERE.parent/'astar-strategy')).resolve()
DIGEST='41f67d3086d1cf8277c38577b87089c00c96b0e4ecbb6d9eb874c83b5fad8f76'
if hashlib.sha256((FROZEN/'backtest.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=DIGEST:
 raise ValueError('Expected the frozen v0.1 backtest implementation')
sys.path.insert(0,str(FROZEN))
from backtest import Indicators, Order, RULES, START, PERIODS, CUTOFF, load, align, metrics, run as frozen, score, legs, signal, verify_data
V4=next(r for r in RULES if r.name=='v4')
ARMS=('V4','R_resume','E_check','S_soft')

def broad_up(x,i):
 return x.c[i]>x.ma(30,i)>x.ma(30,i-5)
def resume_eligible(x,i,anchor):
 return anchor is not None and 3<=i-anchor<=20 and broad_up(x,i) and x.c[i]>x.ma(15,i) and x.c[i]>max(x.c[anchor:i])
def breakout_confirmed(x,i,pending):
 return pending is not None and i==pending[0]+1 and x.c[i]>pending[1] and x.c[i]>x.ma(30,i)
def can_defer_exit(x,i,trend_since):
 return trend_since is not None and i-trend_since+1>=10 and x.c[i]>=x.ma(15,i)-x.atr(i) and broad_up(x,i)

def replay(x,arm,start,end,fee=.001,delay=1):
 if arm not in ARMS:raise ValueError(arm)
 h=0.;cash=1.;mode='flat';work=None;rows=[];orders=[];cycles=[];blocked=Counter()
 cycle_i=0;cycle_base=0.;cycle_kind='';revlow=0.;trend_since=None;anchor=None;base_pending=None;soft_pending=False
 interventions=[];opportunities=Counter()
 for i,b in enumerate(x.bars):
  d=b['date'];q=x.execution[i]
  if d<start or d>end:continue
  if i<55 or q is None:raise ValueError(f'not enough history or ETF execution quote at {d}')
  px=q['open'];nav=cash+h*px
  if work and work.due<=i:
   oldw=h*px/nav;buy=oldw<work.target-1e-12;sell=oldw>work.target+1e-12
   transition=work.why.startswith('convert')
   nofill=not q.get('can_fill',True) or (buy and q.get('up_block',False)) or (sell and q.get('down_block',False))
   if not transition and nofill:
    blocked['unavailable' if not q.get('can_fill',True) else ('limit_up' if buy else 'limit_down')]+=1
   else:
    prior=h;delta=0. if transition else (work.target*nav-h*px)/(1+work.target*fee*(1 if buy else -1))
    h=0. if work.target==0 and not transition else max(0.,h+delta/px)
    cash=cash-delta-fee*abs(delta)
    if abs(cash)<1e-12:cash=0.
    if h and not prior:
     cycle_i=i;cycle_base=nav;cycle_kind=work.why;anchor=None
    if not h and prior:
     net=cash/cycle_base-1
     if mode=='trend':
      opportunities['trend_exits']+=1
      if trend_since is not None and i-trend_since>=10 and net>0:
       anchor=i;opportunities['profitable_mature_trend_exits']+=1
      else:anchor=None
     else:anchor=None
     cycles.append({'entry':x.bars[cycle_i]['date'],'exit':d,'entry_kind':cycle_kind,'exit_kind':work.why,'net':net,'sessions':i-cycle_i})
    if work.mode=='trend' and mode!='trend':trend_since=i
    elif work.mode!='trend':trend_since=None
    orders.append({'signal':x.bars[work.sig]['date'],'fill':d,'why':work.why,'target':work.target,'turn':abs(delta)/nav,'fee':fee*abs(delta),'lag_sessions':i-work.sig})
    mode=work.mode;revlow=work.revlow;work=None;soft_pending=False
  nav=cash+h*q['close']
  rows.append({'date':d,'nav':nav,'exposure':h*q['close']/nav,'mode':mode})
  if work:continue
  today=signal(x,i,V4,mode,h>0,cycle_i,cycle_i,revlow)
  why=today[2] if today else None
  if not h and why=='base_breakout':opportunities['base_entries']+=1
  if h and mode=='trend' and why=='trend_failed':
   opportunities['trend_exit_signals']+=1
   if x.c[i]>=x.ma(15,i)-x.atr(i):opportunities['soft_signals']+=1
  if arm=='R_resume' and not h and not today and resume_eligible(x,i,anchor):
   today=(1.,'trend','resume_confirmed',0.)
   interventions.append({'date':d,'event':'resume_signal'})
  if arm=='E_check' and not h:
   if base_pending:
    ok=breakout_confirmed(x,i,base_pending)
    evt=('base_superseded_by_fast' if why=='fast_reversal' else 'base_confirmed') if ok else 'base_rejected'
    interventions.append({'date':d,'event':evt})
    base_pending=None
    if evt=='base_confirmed':today=(1.,'trend','base_after_confirmation',0.)
   if today and today[2]=='base_breakout':
    base_pending=(i,max(x.ma(30,i),x.hi(20,i-1)))
    interventions.append({'date':d,'event':'base_delay'})
    today=None
  if arm=='S_soft' and h and mode=='trend':
   if soft_pending:
    soft_pending=False
    if today is None and x.c[i]<x.ma(15,i):
     today=(0.,'flat','trend_failed',0.)
    interventions.append({'date':d,'event':'soft_exit' if today else 'soft_resolved'})
   elif why=='trend_failed' and can_defer_exit(x,i,trend_since):
    today=None;soft_pending=True
    interventions.append({'date':d,'event':'soft_delay'})
  if today:
   target,mode_new,why,floor=today;work=Order(i+delay,target,mode_new,why,i,floor)
 if not rows:raise ValueError('empty evaluation')
 base={'rows':rows,'orders':orders,'cycles':cycles,'blocked':dict(blocked),'pending_at_end':work.why if work else None}
 return base|{'events':interventions,'opportunities':dict(opportunities)}

def event_stats(base,res,code):
 rows=res['rows'];which={q['date']:i for i,q in enumerate(rows)}
 left=base['rows']; selected={'R_resume':'resume_signal','E_check':'base_delay','S_soft':'soft_delay'}.get(code)
 results=[];previous=-1
 for e in res['events']:
  if e['event']!=selected:continue
  i=which[e['date']];j=i+10
  if j>=len(rows) or i<=previous:continue
  old=math.log(left[j]['nav']/left[i]['nav']);new=math.log(rows[j]['nav']/rows[i]['nav'])
  results.append({'date':e['date'],'delta_log_ret':new-old});previous=j
 return {'counts':dict(Counter(n['event'] for n in res['events'])),
         'opportunities':res['opportunities'],
         'n_nonoverlap_10d':len(results),'positive_10d':sum(o['delta_log_ret']>1e-10 for o in results),
         'negative_10d':sum(o['delta_log_ret']<-1e-10 for o in results),
         'sum_delta_log_ret':sum(o['delta_log_ret'] for o in results),'event_returns_private':results}

def short_metrics(res,ups=()):
 m=metrics(res,ups)
 completed=res['cycles']
 bad=[o for o in completed if ('base' in o['entry_kind'] or 'resume' in o['entry_kind']) and o['sessions']<=10 and o['net']<0]
 m['failed_base_or_resume_10d']=len(bad)
 m['median_completed_days']=st.median(o['sessions'] for o in completed) if completed else None
 m['losses']=sum(o['net']<0 for o in completed);m['wins']=sum(o['net']>0 for o in completed)
 return m

def experiment(x,fixups=True):
 ups=legs(x.bars)
 ps=PERIODS|{str(y):(max(START,f'{y}-01-01'),min(f'{y}-12-31',CUTOFF)) for y in range(2021,2027)}
 rr={};ss={}
 for period,(a,b) in ps.items():
  rr[period]={k:replay(x,k,a,b) for k in ARMS}
  if fixups:
   exact=frozen(x,V4,a,b)
   assert {k:rr[period]['V4'][k] for k in exact}==exact, f'Baseline drift {period}'
  ss[period]={k:short_metrics(v,ups) for k,v in rr[period].items()}
 stress={}
 for fee,delay in [(.0025,1),(.005,1),(.001,2),(.005,2)]:
  key=f'{round(fee*10000)}bps_D{delay}'
  stress[key]={arm:short_metrics(replay(x,arm,*PERIODS['test'],fee=fee,delay=delay),ups) for arm in ARMS}
 dev_choice=max(ARMS,key=lambda a:(score(ss['development'][a]),a=='V4'))
 wf=[]
 for y in range(2023,2027):
  use=max(ARMS,key=lambda a:(score(short_metrics(replay(x,a,START,f'{y-1}-12-31'))),a=='V4'))
  wf.append({'year':y,'chosen':use,'return':ss[str(y)][use]['return'],'v4_return':ss[str(y)]['V4']['return']})
 events={p:{k:event_stats(r['V4'],v,k) for k,v in r.items()} for p,r in rr.items() if p in PERIODS}
 # Historical missed cohort is deliberately defined using incumbent V4, and is not a signal for any method.
 base_legs={(q['start'],q['end']):q for q in ss['full']['V4']['main_leg_details']}
 last_missed={}
 for k in ARMS:
  qmap={(m['start'],m['end']):m for m in ss['full'][k]['main_leg_details']}
  all_=[{'start':d[0],'end':d[1],'up':v['strength'],'v4_exposure':v['exposure'],'arm_exposure':qmap[d]['exposure']} for d,v in base_legs.items() if v['exposure']<.20]
  # This is exposure-weighted foregone INDEX movement, not dollars or a counterfactual ETF P&L.
  missed=sum(v['up']*(1-v['arm_exposure']) for v in all_)/len(all_) if all_ else None
  last_missed[k]={'count':len(all_),'average_index_movement_unexposed':missed,'leg_details':all_}
  for s in ss.values():s[k].pop('main_leg_details',None)
  for s in stress.values():s[k].pop('main_leg_details',None)
 decision={}
 for k in ARMS[1:]:
  checks={
   'validation_gain_2pp':ss['validation'][k]['return']-ss['validation']['V4']['return']>=.02,
   'test_gain_2pp':ss['test'][k]['return']-ss['test']['V4']['return']>=.02,
   'test_mdd_within_1pp':ss['test'][k]['mdd']>=ss['test']['V4']['mdd']-.01,
   'later_years_no_loss_over_2pp_and_one_improves':min(ss[y][k]['return']-ss[y]['V4']['return'] for y in ('2025','2026'))>=-.02 and max(ss[y][k]['return']-ss[y]['V4']['return'] for y in ('2025','2026'))>0,
   '25bps_and_extra_delay_improvement':all(stress[t][k]['return']>stress[t]['V4']['return'] for t in ('25bps_D1','10bps_D2')),
   'positive_in_two_validation_or_test_event_cohorts':sum(events[p][k]['positive_10d'] for p in ('validation','test'))>=2,
  }
  decision[k]={'passes_historical_gate':all(checks.values()),'checks':checks}
 return {'score_development':{k:score(ss['development'][k]) for k in ARMS},'dev_choice':dev_choice,'periods':ss,'stress':stress,'year_walk_forward':wf,'events':events,'v4_missed_legs':last_missed,'gate':decision}

def split_day_limits(execution,raw):
 # Issuer announcement: 588200 1:3 units split on 2026-07-21.
 # Compare raw open against 20% around pre-split close divided by 3.
 from decimal import Decimal, ROUND_HALF_UP
 ids=[i for i,r in enumerate(raw) if r['date']=='2026-07-21']
 if len(ids)!=1 or ids[0]==0 or raw[ids[0]-1]['date']!='2026-07-20':
  raise ValueError('588200: missing official split date/predecessor')
 i=ids[0];quant=Decimal('.001');pc=Decimal(str(raw[i-1]['close']))/3
 ref=pc.quantize(quant,rounding=ROUND_HALF_UP)
 price=Decimal(str(raw[i]['open']))
 execution[i]['up_block']=price>=(ref*Decimal('1.2')).quantize(quant,rounding=ROUND_HALF_UP)
 execution[i]['down_block']=price<=(ref*Decimal('.8')).quantize(quant,rounding=ROUND_HALF_UP)
 return i

def extra(compdir):
 prov=json.loads((compdir/'588200-provenance.json').read_text())
 for n,d in prov['series'].items():
  if hashlib.sha256((compdir/n).read_bytes()).hexdigest()!=d['sha256']:
   raise ValueError('companion provenance mismatch')
 raw=load(compdir/'588200-raw.csv');adj=load(compdir/'588200-adjusted.csv')
 execution,_=align(adj,adj,raw);split_idx=split_day_limits(execution,raw);x=Indicators(adj,execution)
 ans={};split_actions={}
 for label,beg,end in [('full','2023-02-01',CUTOFF),('test','2025-01-01',CUTOFF)]:
  rs={arm:replay(x,arm,beg,end) for arm in ARMS}
  split_actions[label]={arm:sum(o['fill']==raw[split_idx]['date'] and o['turn']>0 for o in r['orders']) for arm,r in rs.items()}
  ans[label]={arm:short_metrics(res,legs(adj)) for arm,res in rs.items()}
  for v in ans[label].values():v.pop('main_leg_details',None)
 return {'result':ans,'provenance':prov,'symbol':'588200, signals and simulated fills in same ETF, no index splice','is_unrelated_market':False,'split_date':'2026-07-21','split_date_fills':split_actions,'raw_vs_adjusted_ohlc_difference_sessions':sum(any(a[k]!=b[k] for k in ('open','high','low','close')) for a,b in zip(raw,adj))}

def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('--data',type=Path,default=FROZEN/'private-data')
 parser.add_argument('--companion',type=Path,default=HERE/'private-data')
 parser.add_argument('--out',type=Path,default=HERE/'results')
 opt=parser.parse_args();verify_data(opt.data)
 bars=load(opt.data/'index.csv');adj=load(opt.data/'etf-adjusted.csv');raw=load(opt.data/'etf-raw.csv')
 exe,missing=align(bars,adj,raw);x=Indicators(bars,exe)
 total=experiment(x)
 if (opt.companion/'588200-provenance.json').exists():total['588200']=extra(opt.companion)
 else:total['588200']='not available: companion files missing'
 opt.out.mkdir(parents=True,exist_ok=True)
 # Round historical event/ex-post leg outputs; never publish date-level NAVs, fills or underlying price bars.
 for period in total['events'].values():
  for a in period.values():
   a.pop('event_returns_private')
 for item in total['v4_missed_legs'].values():
  for b in item['leg_details']:
   for k in ('up','v4_exposure','arm_exposure'):b[k]=round(b[k],4)
 (opt.out/'iteration02_summary.json').write_text(json.dumps(total,ensure_ascii=False,indent=2)+'\n')
 fields=['period','arm','sessions','return','cagr','mdd','turnover_annual','fills','wins','losses','completed_trades','mid_leg_exposure','failed_base_or_resume_10d','median_completed_days']
 with (opt.out/'iteration02_summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
  for p,per in total['periods'].items():
   for arm,row in per.items():w.writerow({'period':p,'arm':arm,**row})
 print(json.dumps({'choice':total['dev_choice'],'gate':total['gate'],'companion':isinstance(total['588200'],dict)},ensure_ascii=False))
if __name__=='__main__':main()
