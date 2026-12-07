#!/usr/bin/env python3
"""Single-branch pullback test for research, not order placement."""
import argparse,csv,hashlib,json,math,os,sys
from collections import Counter,defaultdict
from dataclasses import dataclass,replace
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
BASE=Path(os.getenv('ASTAR_V4',str(Path.cwd() if (Path.cwd()/'backtest.py').exists() else HERE.parent/'astar-strategy'))).resolve()
BASE_HASH='41f67d3086d1cf8277c38577b87089c00c96b0e4ecbb6d9eb874c83b5fad8f76'
if hashlib.sha256((BASE/'backtest.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=BASE_HASH:raise ValueError('frozen V4 differs')
sys.path.insert(0,str(BASE))
import backtest as bt
V4=next(x for x in bt.RULES if x.name=='v4')
HOLD=next(x for x in bt.RULES if x.name=='buy_hold')
MA=next(x for x in bt.RULES if x.name=='ma30')
SO=bt.signal

@dataclass(frozen=True)
class Config:
 window:int=10
 proximity:float=.5
 min_drop:float=1.

CFG=Config()
FOLDS=bt.PERIODS|{str(y):(max(bt.START,f'{y}-01-01'),min(bt.CUTOFF,f'{y}-12-31')) for y in (2023,2024,2025,2026)}
EVENT_DATE='date'

def pullback(x,i,c=CFG):
 if i<65 or not x.ma(60,i-1)>x.ma(60,i-6):return None
 j=min(range(i-c.window,i-1),key=lambda k:(x.c[k],-k))
 atr=x.atr(j)
 if atr<=0 or not x.c[j]>x.ma(60,j) or abs(x.c[j]-x.ma(20,j))>c.proximity*atr:return None
 previous_peak=x.hi(20,j-1)
 if previous_peak-x.c[j]<c.min_drop*atr:return None
 if not (x.c[i-1]>x.ma(20,i-1) and x.c[i]>x.bars[i-1]['high'] and x.c[i]>x.ma(20,i)):return None
 return dict(trough=j,atr_drop=(previous_peak-x.c[j])/atr,atr_support_gap=(x.c[j]-x.ma(20,j))/atr)

def trial(x,arm,period,cfg=CFG,fee=.001,delay=1):
 if arm!='P':
  y={'V4':V4,'MA30':MA,'buy_hold':HOLD}[arm]
  return bt.run(x,y,*period,fee=fee,delay=delay)|{'events':[]}
 events=[]
 def rule(a,i,b,mode,held,*rest):
  with_v4=SO(a,i,b,mode,held,*rest)
  p=pullback(a,i,cfg)
  if p is None:return with_v4
  tag='occupied' if held else ('V4_priority' if with_v4 is not None else 'added')
  events.append(dict(date=a.bars[i]['date'],type=tag,**p))
  if tag=='added':return (1.,'trend','pullback_reclaim',0.)
  return with_v4
 # The baseline loop continues to own all fills, fees, pending orders, state, stops and marking.
 # Scoped patch is released before any other arm. Experiments are run synchronously only.
 with patch.object(bt,'signal',new=rule):
  out=bt.run(x,V4,*period,fee=fee,delay=delay)
 return out|{'events':events}

def relative_windows(base,p):
 days={r['date']:i for i,r in enumerate(base['rows'])};assert list(days)==[r['date'] for r in p['rows']]
 last=-1;relative=[];excluded_overlap=0;truncated=0
 for e in p['events']:
  if e['type']!='added':continue
  i=days[e['date']];j=i+10
  if j>=len(days):truncated+=1;continue
  if i<=last:excluded_overlap+=1;continue
  a=math.log(p['rows'][j]['nav']/p['rows'][i]['nav']);b=math.log(base['rows'][j]['nav']/base['rows'][i]['nav'])
  relative.append({'signal':e['date'],'log_delta':round(a-b,8)});last=j
 return dict(nonoverlap_10_session=relative,positive=sum(r['log_delta']>1e-7 for r in relative),negative=sum(r['log_delta']<-1e-7 for r in relative),overlap_excluded=excluded_overlap,end_truncated=truncated)

def describe(x,res,up):
 m=bt.metrics(res,up)
 w=sorted((math.log1p(h['net']) for h in res['cycles'] if h['net']>0),reverse=True)
 new=[h for h in res['cycles'] if h['entry_kind']=='pullback_reclaim']
 gain=sorted((math.log1p(h['net']) for h in new if h['net']>0),reverse=True)
 stream=res['rows'];d={r['date']:i for i,r in enumerate(x.bars)}
 lg=defaultdict(lambda:{'sessions':0,'log_return':0.,'sum_exposure':0.});prev=1.
 for a in stream:
  i=d[a['date']];pre=x.c[i-1]/x.c[i-61]-1 if i>=61 else 0.
  state='up' if pre>.10 else 'down' if pre<-.10 else 'flat';z=lg[state]
  z['sessions']+=1;z['log_return']+=math.log(a['nav']/prev);z['sum_exposure']+=a['exposure'];prev=a['nav']
 m.update({'P_events':dict(Counter(q['type'] for q in res['events'])),
           'new_fills':sum(r['why']=='pullback_reclaim' for r in res['orders']),
           'new_closed_trades':len(new),'new_closed_losses':sum(r['net']<=0 for r in new),
           'P_trade_summary':[{'entry':r['entry'],'exit':r['exit'],'net':round(r['net'],5),'sessions':r['sessions']} for r in new],
           'top_two_profit_share':sum(w[:2])/sum(w) if w else None,
           'largest_incremental_P_profit_share':gain[0]/sum(gain) if gain else None,
           'states':{s:{'sessions':p['sessions'],'log_return':p['log_return'],'mean_exposure':p['sum_exposure']/p['sessions']} for s,p in lg.items()}})
 return m

def missed(m0,m1):
 x={(q['start'],q['end']):q for q in m1['main_leg_details']}
 z=[{'start':p['start'],'end':p['end'],'move':round(p['strength'],4),'V4_exposure':round(p['exposure'],4),'P_exposure':round(x[(p['start'],p['end'])]['exposure'],4)} for p in m0['main_leg_details'] if p['exposure']<.2]
 return dict(completed_legs=m0['completed_up_legs'],missed=len(z),captured_20pp_more=sum(p['P_exposure']-p['V4_exposure']>=.2 for p in z),missed_baseline_legs=z)

def experiment(x, transfer=False):
 arms=('V4','P','buy_hold','MA30') if transfer else ('V4','P')
 qualified=bt.PERIODS['development'];det=x.bars
 development={q:bt.score(describe(x,trial(x,q,qualified),[])) for q in ('V4','P')}
 fold={};pairs={};rescue={}
 for tag,period in FOLDS.items():
  z={q:trial(x,q,period) for q in arms}
  up=bt.legs([r for r in det if r['date']<=period[1]])
  m={q:describe(x,r,up) for q,r in z.items()}
  expected=sum(r['date']>=period[0] and r['date']<=period[1] and pullback(x,i) is not None for i,r in enumerate(det) if i>=65)
  m['P']['raw_qualified_pattern_days']=expected
  m['P']['priority_or_pending_skipped_before_evaluation']=expected-len(z['P']['events'])
  pairs[tag]=relative_windows(z['V4'],z['P'])
  rescue[tag]=missed(m['V4'],m['P'])
  for a in m.values():a.pop('main_leg_details')
  fold[tag]=m
 test=bt.PERIODS['test'];up=bt.legs(det)
 stress={}
 for fee,d in ((.0025,1),(.005,1),(.001,2),(.005,2)):
  m={q:describe(x,trial(x,q,test,fee=fee,delay=d),up) for q in arms}
  for v in m.values():v.pop('main_leg_details')
  stress[f'{round(fee*10000)}bp_D{d}']=m
 perturb=[]
 for k,v in [('window',8),('window',12),('proximity',.3),('proximity',.7),('min_drop',.8),('min_drop',1.2)]:
  q=replace(CFG,**{k:v});a=describe(x,trial(x,'P',test,q),up);a.pop('main_leg_details');perturb.append({'parameter':k,'value':v,'result':a})
 return dict(development_score=development,metrics=fold,pairs=pairs,missed_baseline=rescue,stress=stress,perturb=perturb)

def gate(p,market):
 m=p['metrics'];full=m['full']['P'];test=m['test']['P'];base=m['test']['V4'];trans={k:s['experiment']['metrics']['test'] for k,s in market.items()}
 ret=lambda r:r['P']['return']-r['V4']['return']
 risk=lambda r:r['P']['mdd']-r['V4']['mdd']
 up=lambda r:(r['P']['mid_leg_exposure'] or 0)-(r['V4']['mid_leg_exposure'] or 0)
 checks={}
 checks['development_not_worse']=p['development_score']['P']>=p['development_score']['V4']
 checks['validation_safe']=ret(m['validation'])>=-.02 and risk(m['validation'])>=-.015
 checks['late_economic_improvement']=ret(m['test'])>=.02 and risk(m['test'])>=-.015 and up(m['test'])>=.05
 checks['neither_recent_year_material_loss']=all(ret(m[q])>=-.03 for q in ('2025','2026')) and any(ret(m[q])>0 for q in ('2025','2026'))
 checks['stress_survival']=all(ret(p['stress'][k])>=-.02 for k in ('25bp_D1','10bp_D2'))
 checks['enough_trades_total_and_incremental']=full['completed_trades']>=10 and test['completed_trades']>=5 and full['new_closed_trades']>=4 and test['new_closed_trades']>=2
 checks['two_positive_relative_event_windows']=sum(p['pairs'][z]['positive'] for z in ('validation','test'))>=2
 checks['not_profit_concentrated']=test['top_two_profit_share'] is not None and test['top_two_profit_share']<=.8 and test['largest_incremental_P_profit_share'] is not None and test['largest_incremental_P_profit_share']<=.8
 checks['neighbors_robust']=sum(r['result']['return']>=base['return']-.05 and r['result']['mdd']>=base['mdd']-.03 for r in p['perturb'])>=4
 regimes=[test]+[m_['P'] for m_ in trans.values()]
 checks['observed_regimes_not_sparse']=len(regimes)==3 and all(all(k['states'].get(s,{}).get('sessions',0)>=30 for s in ('up','flat','down')) for k in regimes)
 checks['transfers_noninferior']=len(trans)==2 and all(ret(t)>=-.05 and risk(t)>=-.02 and t['P']['completed_trades']>=5 for t in trans.values()) and all(s['experiment']['metrics']['full']['P']['P_events'].get('added',0)>=2 for s in market.values())
 checks['transfer_actual_improvement']=any(ret(t)>=.02 and risk(t)>=-.01 for t in trans.values())
 checks['both_transfer_data_grade_pass']=len(market)==2 and all(s['data_grade']=='PASS' for s in market.values())
 return checks

def split_fill_sensitivity(adjusted,execution,actions):
 splits={date for date,x in actions.items() if 'ratio' in x}
 if not splits:return dict(eligible_split_dates=[],same_with_conservative_no_fill=True,filled_on_split_dates=0)
 alternate=[dict(q,can_fill=False) if q['date'] in splits else q for q in execution]
 base=bt.Indicators(adjusted,execution);hold=bt.Indicators(adjusted,alternate)
 checked=0;fills=0;same=True
 for period in (bt.PERIODS['full'],bt.PERIODS['test']):
  for arm in ('V4','P','buy_hold','MA30'):
   for fee,delay in ((.001,1),(.0025,1),(.005,1),(.001,2),(.005,2)):
    v=trial(base,arm,period,fee=fee,delay=delay);r=trial(hold,arm,period,fee=fee,delay=delay)
    fills+=sum(o['fill'] in splits and o['turn']>0 for o in v['orders'])
    same=same and v==r;checked+=1
 return dict(eligible_split_dates=sorted(splits),same_with_conservative_no_fill=same,filled_on_split_dates=fills,paired_runs=checked)

def load_edits():
 return json.loads((HERE/'transfer_actions.json').read_text())
def normalized(raw, actions, cap='.1', uncert=()):
 # Cash ex-right reference is previous raw close minus cash; for a validated
 # split ratio r new shares per old share, the equivalent new unit is /r.
 factor=1.;aa=[];ex=[];uncertain=[];seen=[]
 quantum=Decimal('.001');cap=Decimal(cap)
 for i,q in enumerate(raw):
  date=q['date'];pc=Decimal(str(raw[i-1]['close'])) if i else None
  x=actions.get(date);ref=None
  if i:
   cash=Decimal(str(x.get('cash',0.))) if x else Decimal(0)
   units=Decimal(str(x.get('ratio',1.))) if x else Decimal(1)
   assert units>0 and pc-cash>0
   ref=((pc-cash)/units).quantize(quantum,rounding=ROUND_HALF_UP)
   if x:factor*=float(pc*units/(pc-cash));seen.append(date)
  elif x:raise ValueError('unadjustable action at first row')
  p=Decimal(str(q['open']));lo=(ref*(1-cap)).quantize(quantum,rounding=ROUND_HALF_UP) if ref else None
  hi=(ref*(1+cap)).quantize(quantum,rounding=ROUND_HALF_UP) if ref else None
  suppress=date in uncert or bool(ref and (p<lo-2*quantum or p>hi+2*quantum))
  if suppress:uncertain.append(date)
  a=q|{c:q[c]*factor for c in ('open','high','low','close')};aa.append(a)
  ex.append({'date':date,'open':a['open'],'close':a['close'],'can_fill':q['volume']>0 and not suppress,'up_block':bool(ref and p>=hi),'down_block':bool(ref and p<=lo)})
 if set(seen)!=actions.keys():raise ValueError('action date not covered by data')
 return aa,ex,uncertain

def main():
 pa=argparse.ArgumentParser()
 pa.add_argument('--data',type=Path,default=BASE/'private-data')
 pa.add_argument('--transfer',type=Path,default=HERE/'private-data')
 pa.add_argument('--out',type=Path,default=HERE/'results')
 po=pa.parse_args()
 decl=json.loads((HERE/'ITERATION04_FREEZE.json').read_text())
 if hashlib.sha256((HERE/'ITERATION04_PROTOCOL.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=decl['sha256']:raise ValueError('protocol mismatch')
 bt.verify_data(po.data);raw=bt.load(po.data/'etf-raw.csv');adj=bt.load(po.data/'etf-adjusted.csv');bars=bt.load(po.data/'index.csv')
 x=bt.Indicators(bars,bt.align(bars,adj,raw)[0]);p=experiment(x)
 allx={};manifest=(po.transfer/'provenance04.json')
 if manifest.exists():
  acts=load_edits()
  for sym,z in json.loads(manifest.read_text())['symbols'].items():
   f=po.transfer/f'{sym}-raw.csv'
   if hashlib.sha256(f.read_bytes()).hexdigest()!=z['sha256']:raise ValueError('transfer hash mismatch')
   raw=bt.load(f);a=acts[sym];n,e,flags=normalized(raw,a['actions'],a['cap'],a.get('uncertain_execution_dates',[]))
   ind=bt.Indicators(n,e);example=experiment(ind,True)
   # Unknown transitions require explaining; no guarantee of complete postlisting action data.
   sensitivity=split_fill_sensitivity(n,e,a['actions'])
   grade=a['data_grade'] if not flags and sensitivity['same_with_conservative_no_fill'] else 'INCONCLUSIVE'
   allx[sym]=dict(data_grade=grade,data_manifest=z,actions=a,unresolved_no_fill_dates=flags,split_reference_sensitivity=sensitivity,missing_vs_STAR50_date_count=len({v['date'] for v in bars}-{v['date'] for v in raw}),experiment=example)
 checks=gate(p,allx)
 po.out.mkdir(exist_ok=True,parents=True)
 j=dict(protocol=decl,primary=p,transfer=allx,gates=checks,advance_to_prospective_paper=all(checks.values()))
 (po.out/'iteration04_summary.json').write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n')
 fields=['market','period','arm','sessions','return','mdd','cagr','completed_trades','new_closed_trades','new_closed_losses','new_fills','mid_leg_exposure','turnover_annual']
 with (po.out/'iteration04_summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader()
  for market,res in {'000688_to_588000':p,**{s:v['experiment'] for s,v in allx.items()}}.items():
   for p_,m in res['metrics'].items():
    for arm,o in m.items():w.writerow({'market':market,'period':p_,'arm':arm,**o})
 print(json.dumps({'checks':checks,'advances':all(checks.values()),'transfer':list(allx)},ensure_ascii=False))
if __name__=='__main__':main()
