"""Historical falsification of a causal anchor for prior pullback P. No brokerage integration."""
import argparse, csv, hashlib, json, math, os, sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
R04=Path(os.getenv('ASTAR_ITER04',str(Path.cwd()/'experiments'/'iteration-04' if (Path.cwd()/'experiments'/'iteration-04'/'iteration04.py').exists() else HERE.parent/'astar-iteration04'))).resolve()
FILES={'iteration04.py':'235173a6d39df215f2482a7745c2e5b31117de5ab01bb7db92fdf75d8c56f94e','transfer_actions.json':'7358d1f9b9fb15e1a82327aac64df4c94f28cc613aa883b7eff8ff17e2e3493b'}
for filename,digest in FILES.items():
 if hashlib.sha256((R04/filename).read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=digest:raise ValueError(f'iteration 04 reference mismatch: {filename}')
sys.path.insert(0,str(R04))
import iteration04 as e4
bt=e4.bt
ARMS=('V4','P','A')

def rising(x,i):return x.ma(60,i-1)>x.ma(60,i-6)
def depth_today(x,i):
 atr=x.atr(i)
 return (x.hi(20,i-1)-x.c[i])/atr if atr>0 else -math.inf
def detail(x,i,j,c):
 if j is None:return {'trough':None,'flags':['no_episode'],'support_atr':None}
 atr=x.atr(j)
 flags=[]
 if not 2<=i-j<=c.window:flags.append('anchor_age')
 if not rising(x,i):flags.append('decision_trend_slope')
 if not x.c[j]>x.ma(60,j):flags.append('trough_below_MA60')
 if not atr>0:flags.append('trough_atr_undefined')
 if atr>0 and abs(x.c[j]-x.ma(20,j))>c.proximity*atr:flags.append('support_band')
 if not (atr>0 and (x.hi(20,j-1)-x.c[j])>=c.min_drop*atr):flags.append('dip_depth')
 if not x.c[i-1]>x.ma(20,i-1):flags.append('prior_reclaim')
 if not x.c[i]>x.bars[i-1]['high']:flags.append('prior_high')
 if not x.c[i]>x.ma(20,i):flags.append('today_support')
 return {'trough':j,'flags':flags,'support_atr':(x.c[j]-x.ma(20,j))/atr if atr>0 else None}

def features(x,c=e4.CFG):
 """Emit once per dated close, independent of account state or pending orders."""
 out=[None]*65
 state='idle';pending_reset_reason=None
 minidx=start=None;peak=None
 for i in range(65,len(x.bars)):
  px=x.c[i];dp=depth_today(x,i);broad=px>x.ma(60,i) and rising(x,i);msg=None
  if state=='wait':
   if broad and px>x.ma(20,i) and dp<c.min_drop:
    state='idle';msg='rearmed_after_'+pending_reset_reason
  elif state=='idle':
   if broad and depth_today(x,i-1)<c.min_drop and dp>=c.min_drop:
    state='active';start=minidx=i;peak=x.hi(20,i-1);msg='started'
  if state=='active' and px<=x.ma(60,i):
   state='wait';pending_reset_reason='invalidated';msg='invalidated'
  if state=='active' and px<x.c[minidx]:minidx=i;msg='deepened'
  if state=='active':
   z=detail(x,i,minidx,c)|{'eligible':False,'start':start,'peak':peak,'state':state,'event':msg}
   z['eligible']=not z['flags']
   if px>=peak:
    state='wait';pending_reset_reason='peak_recovered';z['event']='peak_recovered_after_evaluation'
   out.append(z)
  else:
   tag='unarmed_recovering' if state=='wait' else 'no_fresh_crossing'
   if msg=='invalidated':tag='trend_invalidated'
   out.append({'eligible':False,'trough':None,'peak':None,'start':None,'state':state,'event':msg,'flags':[tag],'support_atr':None})
 return out

def arm_run(x,arm,period,cfg=e4.CFG,fee=.001,delay=1,fx=None):
 if arm in ('V4','P'):return e4.trial(x,arm,period,cfg,fee,delay)
 if arm!='A':raise ValueError(arm)
 z=features(x,cfg) if fx is None else fx
 events=[]
 def callback(a,i,r,mode,holding,*extra):
  basic=e4.SO(a,i,r,mode,holding,*extra)
  d=z[i]
  if d is None or not d['eligible']:return basic
  kind='occupied' if holding else ('V4_priority' if basic else 'added')
  atr=a.atr(d['trough'])
  events.append({'date':a.bars[i]['date'],'type':kind,'trough':d['trough'],'episode_start':d['start'],'atr_support_gap':d['support_atr'],'atr_drop':(a.hi(20,d['trough']-1)-a.c[d['trough']])/atr})
  return (1.,'trend','pullback_reclaim',0.) if kind=='added' else basic
 with patch.object(bt,'signal',new=callback):
  ans=bt.run(x,e4.V4,*period,fee=fee,delay=delay)
 return ans|{'events':events}

def causes(x,i,q):
 d=x.bars[i]['date']
 a=q[i];r=e4.pullback(x,i)
 dz=lambda n:x.bars[n]['date'] if n is not None else None
 return {'signal':d,'rolling_P_shape':bool(r),'rolling_trough':dz(r['trough']) if r else None,
          'anchored_shape':a['eligible'],'episode_start':dz(a['start']),
          'anchored_trough':dz(a['trough']),'true_trough_age':i-a['trough'] if a['trough'] is not None else None,
          'anchor_support_gap_atr':round(a['support_atr'],4) if a['support_atr'] is not None else None,
          'anchor_rejection_reasons':a['flags'],'state':a['state'],'lifecycle_event':a['event']}

def missed_mechanics(x,missed,feature_rows):
 dates={b['date']:i for i,b in enumerate(x.bars)}
 ans=[]
 for leg in missed['missed_baseline_legs']:
  a=dates[leg['start']];z=dates[leg['end']];d=z-a
  left=a+math.floor(.2*d);right=a+math.ceil(.8*d)
  part=feature_rows[left:right+1]
  ans.append({'up_leg_start':leg['start'],'up_leg_end':leg['end'],'middle_start':x.bars[left]['date'],'middle_end':x.bars[right]['date'],'middle_sessions':len(part),'active_sessions':sum(k['state']=='active' for k in part),'eligible_sessions':sum(k['eligible'] for k in part),'reasons_with_optional_overlap':dict(Counter(r for k in part for r in k['flags']))})
 return ans

def compare_events(x,r,q,f):
 dates={a['date']:i for i,a in enumerate(x.bars)}
 e={a['date']:a['type'] for a in q['events']}
 out=[]
 for d in [z['date'] for z in r['events'] if z['type']=='added']:
  c=causes(x,dates[d],f)
  c['anchored_account_transition']=e.get(d,'no_trigger_or_prior_order_pending')
  out.append(c)
 new=[]
 for d in [z['date'] for z in q['events'] if z['type']=='added']:
  c=causes(x,dates[d],f)
  c['rolling_account_transition']=next((v['type'] for v in r['events'] if v['date']==d),'no_trigger_or_prior_order_pending')
  new.append(c)
 return {'from_rolling':out,'from_anchored':new}

def baseline_metrics(x,r,p,arm):
 up=bt.legs([a for a in x.bars if a['date']<=p[1]])
 m=e4.describe(x,r,up)
 if arm=='P':
  raw=sum(p[0]<=q['date']<=p[1] and e4.pullback(x,i) is not None for i,q in enumerate(x.bars) if i>=65)
  m['raw_qualified_pattern_days']=raw
  m['priority_or_pending_skipped_before_evaluation']=raw-len(r['events'])
 return m

def study(x,reference=None):
 cf=e4.CFG;fx=features(x,cf);stats={};events={};misses={};pair={};test=bt.PERIODS['test']
 for tag,p in e4.FOLDS.items():
  z={arm:arm_run(x,arm,p,cf,fx=fx) for arm in ARMS}
  m={arm:baseline_metrics(x,r,p,arm) for arm,r in z.items()}
  misses[tag]={arm:e4.missed(m['V4'],m[arm]) for arm in ARMS}
  pair[tag]={arm:e4.relative_windows(z['V4'],z[arm]) for arm in ('P','A')}
  events[tag]=compare_events(x,z['P'],z['A'],fx)
  for a in m.values():a.pop('main_leg_details')
  if reference is not None:
   for arm in ('V4','P'):
    if m[arm]!=reference['metrics'][tag][arm]:raise ValueError(f'{arm} fails 04 exact aggregate comparison {tag}')
  stats[tag]=m
 stress={}
 for fee,d in ((.0025,1),(.005,1),(.001,2),(.005,2)):
  label=f'{round(fee*1e4)}bp_D{d}';m={}
  for arm in ARMS:
   q=e4.describe(x,arm_run(x,arm,test,cf,fee,d,fx),bt.legs(x.bars));q.pop('main_leg_details');m[arm]=q
  if reference is not None:
   for arm in ('V4','P'):
    if m[arm]!=reference['stress'][label][arm]:raise ValueError(f'{arm} fails 04 exact stress comparison {label}')
  stress[label]=m
 par=[]
 for k,v in [('window',8),('window',12),('proximity',.3),('proximity',.7),('min_drop',.8),('min_drop',1.2)]:
  c=replace(cf,**{k:v}); ans=e4.describe(x,arm_run(x,'A',test,c),bt.legs(x.bars));ans.pop('main_leg_details')
  par.append({'parameter':k,'value':v,'result':ans})
 dev={arm:bt.score(stats['development'][arm]) for arm in ARMS}
 return {'development_score':dev,'metrics':stats,'events_and_attribution':events,'missed':misses,'event_pairs':pair,'stress':stress,'neighbors':par}

def gate(res,transfer):
 m=res['metrics'];z=m['test'];a=z['A'];v=z['V4'];f=m['full']['A']
 ret=lambda y:y['A']['return']-y['V4']['return']
 risk=lambda y:y['A']['mdd']-y['V4']['mdd']
 cap=lambda y:(y['A']['mid_leg_exposure'] or 0)-(y['V4']['mid_leg_exposure'] or 0)
 tx={sym:t['experiment']['metrics']['test'] for sym,t in transfer.items()}
 winners=lambda p:sum(t['net']>0 for t in p['P_trade_summary'])
 return {
  'development_noninferior':res['development_score']['A']>=res['development_score']['V4'],
  'validation_noninferior':ret(m['validation'])>=-.02 and risk(m['validation'])>=-.015,
  'late_economic_and_coverage_improvement':ret(z)>=.02 and risk(z)>=-.015 and cap(z)>=.05,
  'both_annual_checks':all(ret(m[k])>=-.03 for k in ('2025','2026')) and any(ret(m[k])>0 for k in ('2025','2026')),
  'fee_and_delay_noninferiority':all(ret(res['stress'][k])>=-.02 for k in ('25bp_D1','10bp_D2')),
  'enough_incremental_trades_and_wins':a['new_closed_trades']>=2 and f['new_closed_trades']>=4 and winners(a)>=1 and winners(f)>=2 and a['completed_trades']>=5 and f['completed_trades']>=10,
  'two_positive_separate_windows':sum(res['event_pairs'][k]['A']['positive'] for k in ('validation','test'))>=2,
  'profit_not_concentrated':a['largest_incremental_P_profit_share'] is not None and a['largest_incremental_P_profit_share']<=.8 and a['top_two_profit_share'] is not None and a['top_two_profit_share']<=.8,
  'at_least_four_neighbors_safe':sum(q['result']['return']>=v['return']-.05 and q['result']['mdd']>=v['mdd']-.03 for q in res['neighbors'])>=4,
  'old_transfer_noninferiority_and_counts':len(tx)==2 and all(ret(t)>=-.05 and risk(t)>=-.02 and t['A']['completed_trades']>=5 for t in tx.values()) and all(t['data_grade']=='PASS' and t['experiment']['metrics']['full']['A']['P_events'].get('added',0)>=2 for t in transfer.values()),
  'one_old_transfer_economic_improvement':any(ret(t)>=.02 and risk(t)>=-.01 for t in tx.values())
 }

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--data',type=Path,default=e4.BASE/'private-data')
 p.add_argument('--transfer',type=Path,default=R04/'private-data')
 p.add_argument('--reference',type=Path,default=R04/'results'/'iteration04_summary.json')
 p.add_argument('--out',type=Path,default=HERE/'results')
 o=p.parse_args()
 freeze=json.loads((HERE/'ITERATION05_FREEZE.json').read_text())
 if hashlib.sha256((HERE/'ITERATION05_PROTOCOL.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=freeze['sha256']:raise ValueError('preregistration changed')
 ref=json.loads(o.reference.read_text())
 bt.verify_data(o.data);raw=bt.load(o.data/'etf-raw.csv');adj=bt.load(o.data/'etf-adjusted.csv');bars=bt.load(o.data/'index.csv')
 x=bt.Indicators(bars,bt.align(bars,adj,raw)[0]);primary=study(x,ref['primary'])
 target={'from':'2026-06-08','through':'2026-07-02'}
 z=features(x);target['dates']=[causes(x,i,z) for i,b in enumerate(bars) if target['from']<=b['date']<=target['through']]
 assets={};fp=o.transfer/'provenance04.json'
 if fp.exists():
  acts=e4.load_edits();m=json.loads(fp.read_text())
  for sym,i in m['symbols'].items():
   f=o.transfer/(sym+'-raw.csv')
   if hashlib.sha256(f.read_bytes()).hexdigest()!=i['sha256']:raise ValueError(f'{sym} quote hash mismatch')
   q=bt.load(f);a=acts[sym];res,e,flags=e4.normalized(q,a['actions'],a['cap'],a.get('uncertain_execution_dates',[]));index=bt.Indicators(res,e)
   base=ref['transfer'][sym];results=study(index,base['experiment'])
   assets[sym]={'data_grade':base['data_grade'] if not flags else 'INCONCLUSIVE','experiment':results}
 checks=gate(primary,assets)
 o.out.mkdir(exist_ok=True,parents=True)
 mechanics=missed_mechanics(x,primary['missed']['full']['A'],z)
 full={'primary_missed_leg_mechanics':mechanics,'freeze':freeze,'prior_reference_sha256':hashlib.sha256(o.reference.read_bytes()).hexdigest(),'exact_04_controls_reproduced':True,'primary':primary,'known_June_mechanism':target,'viewed_transfer':assets,'historical_gates':checks,'passes_all_historical_gates':all(checks.values()),'future_promotion_claimed':False}
 (o.out/'iteration05_summary.json').write_text(json.dumps(full,indent=2,ensure_ascii=False)+'\n')
 fields=('market','period','arm','sessions','return','mdd','cagr','completed_trades','new_closed_trades','new_closed_losses','mid_leg_exposure','turnover_annual')
 with (o.out/'iteration05_summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader()
  for sym,v in {'000688_to_588000':primary,**{s:t['experiment'] for s,t in assets.items()}}.items():
   for period,ms in v['metrics'].items():
    for arm,m in ms.items():w.writerow({'market':sym,'period':period,'arm':arm,**m})
 print(json.dumps({'matches_04':True,'viewed_transfer':list(assets),'gates':checks,'history_pass':all(checks.values())},ensure_ascii=False))
if __name__=='__main__':main()
