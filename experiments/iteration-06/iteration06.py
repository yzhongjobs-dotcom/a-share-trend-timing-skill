"""Research report with isolated deep and acceleration arms, no trading interface."""
import argparse,csv,hashlib,json,math,os,statistics as st,sys
from pathlib import Path
from dataclasses import dataclass,replace
from collections import Counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
R05=Path(os.getenv('ASTAR_ITER05',str(Path.cwd()/'experiments'/'iteration-05' if (Path.cwd()/'experiments'/'iteration-05'/'iteration05.py').exists() else HERE.parent/'astar-iteration05')))
ACC_CODE_SHA='423a57494779bfe297164b8f4aee09cf4e5732be2401e4fdba3354829db23d2f'
R05_SHA='1991f468c5525d038fb9e368860816256322409f5bcdb92fbba1083d397b63d0'
def hash_bytes(p):return hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
if hash_bytes(R05/'iteration05.py')!=R05_SHA:raise ValueError('prior causal engine mismatch')
ACC_HOME=HERE if (HERE/'acceleration06.py').exists() else HERE.parent/'astar-iteration06-acceleration'
if hash_bytes(ACC_HOME/'acceleration06.py')!=ACC_CODE_SHA:raise ValueError('independent acceleration evaluator mismatch')
sys.path.insert(0,str(R05.resolve()))
sys.path.insert(0,str(ACC_HOME.resolve()))
import iteration05 as i5
from acceleration06 import acceleration
e4=i5.e4;bt=e4.bt;ARMS=('V4','D','N')
D_NORM='D_recovery';N_NORM='N_acceleration'
FRESH_PERIOD={'full':('2024-01-01',bt.CUTOFF),'test':bt.PERIODS['test'],'2025':('2025-01-01','2025-12-31'),'2026':('2026-01-01',bt.CUTOFF)}
KNOWN=('2026-06-08','2026-07-16')

@dataclass(frozen=True)
class Config:
 min_deep:float=2.
 max_deep:float=4.
 distance:float=1.
 impulse:float=1.

DEFAULT=Config()
def deep_feature(x,i,f,c=DEFAULT):
 if f is None or f['trough'] is None:
  return {'eligible':False,'flags':f['flags'] if f else ['warmup']}
 j=f['trough'];a=x.atr(j)
 if not a>0:
  return {'eligible':False,'flags':['trough_atr_undefined']}
 local=x.hi(20,j-1); drop=(local-x.c[j])/a
 flags=[k for k in f['flags'] if k not in ('support_band','dip_depth')]
 if f['support_atr']>-c.distance:flags.append('not_deep_below_MA20')
 if drop<c.min_deep:flags.append('below_depth_floor')
 if drop>c.max_deep:flags.append('above_depth_cap')
 return {'eligible':not flags,'flags':flags,'j':j,'episode_start':f['start'],'recover_event':f['event'],
         'support_atr':f['support_atr'],'local_peak_depth_atr':drop,'episode_start_peak_depth_atr':(f['peak']-x.c[j])/a}

def variants(x,arm,cfg,feat=None):
 if arm=='D':
  fx=feat if feat is not None else i5.features(x)
  return [deep_feature(x,i,f,cfg) for i,f in enumerate(fx)]
 if arm=='N':
  out=[]
  for i in range(len(x.c)):
   a=acceleration(x,i,cfg.impulse)
   if a is None:out.append({'eligible':False,'flags':['warmup']})
   else:
    q=a._asdict()
    q['flags']=[key for key,ok in [('prior_trend_stack',a.prior_trend),('ordered_drawdown',a.prior_drawdown_atr<=1.5),('impulse_first_crossing',a.prior_impulse<cfg.impulse<=a.impulse),('positive_close',a.positive_decision_close)] if not ok]
    out.append(q)
  return out
 return None

def evaluate(x,arm,p,cfg=DEFAULT,fee=.001,delay=1,candidates=None):
 if arm=='V4':return e4.trial(x,'V4',p,fee=fee,delay=delay)
 q=variants(x,arm,cfg) if candidates is None else candidates;events=[];reason=D_NORM if arm=='D' else N_NORM
 def signal(a,i,b,mode,holding,*rest):
  old=e4.SO(a,i,b,mode,holding,*rest)
  f=q[i]
  if not f['eligible']:return old
  kind='occupied' if holding else ('V4_priority' if old else 'added')
  events.append(dict(date=a.bars[i]['date'],type=kind)|{k:v for k,v in f.items() if k not in ('eligible','flags')})
  return (1.,'trend',reason,0.) if kind=='added' else old
 with patch.object(bt,'signal',new=signal):
  a=bt.run(x,e4.V4,*p,fee=fee,delay=delay)
 return a|{'events':events}

def leg_phase(x,up,date):
 days={a['date']:i for i,a in enumerate(x.bars)}
 d=days[date]
 for t in up:
  lo,hi=days[t['start']],days[t['end']]
  if lo<=d<=hi:
   f=(d-lo)/max(1,hi-lo)
   return ('early' if f<=.2 else ('tail' if f>=.8 else 'middle'),round(f,4),(t['start'],t['end']))
 return 'outside_completed_up_leg',None,None

def execution_atr_map(bars):
 y=bt.Indicators(bars)
 return {r['date']:y.atr(i-1) for i,r in enumerate(bars) if i>=15 and y.atr(i-1)>0}

def augmented(x,res,up,arm,execution_atr=None):
 execution_atr=execution_atr or {}
 xnorm=dict(res)
 r={D_NORM,N_NORM}
 xnorm['orders']=[dict(t,why='pullback_reclaim') if t['why'] in r else t for t in res['orders']]
 xnorm['cycles']=[dict(t,entry_kind='pullback_reclaim') if t['entry_kind'] in r else t for t in res['cycles']]
 m=e4.describe(x,xnorm,up)
 dates={a['date']:i for i,a in enumerate(x.bars)}
 es={a['date']:a for a in res.get('events',[]) if a['type']=='added'}
 legs={b['entry']:b for b in res['cycles'] if b['entry_kind'] in r}
 fills=[a for a in res['orders'] if a['why'] in r]
 proof=[];gaplist=[]
 for a in fills:
  i=dates[a['signal']];j=dates[a['fill']];p=x.execution[i]['close'];o=x.execution[j]['open'];pc=x.execution[j-1]['close']
  signal_to_open=o/p-1;overnight=o/pc-1
  asig=execution_atr.get(a['signal']);afill=execution_atr.get(a['fill'])
  cycle=legs.get(a['fill']);phase,f,leg=leg_phase(x,up,a['fill']);gaplist.append(overnight)
  check=es.get(a['signal'],{})
  if arm=='D':
   diag={k:(x.bars[v]['date'] if k in ('j','episode_start') else round(v,4) if isinstance(v,float) else v) for k,v in check.items() if k not in ('date','type')}
  else:diag={k:round(v,4) if isinstance(v,float) else v for k,v in check.items() if k not in ('date','type')}
  proof.append({'signal':a['signal'],'entry':a['fill'],'phase':phase,'phase_fraction':f,'leg':leg,'net_if_closed':round(cycle['net'],6) if cycle else None,'exit':cycle['exit'] if cycle else None,'time_sessions':cycle['sessions'] if cycle else None,'in_known_June':KNOWN[0]<=a['signal']<=KNOWN[1],'signal_close_to_fill_open':round(signal_to_open,5),'prior_close_to_fill_open':round(overnight,5),'signal_gap_over_execution_Tminus1_ATR':round((o-p)/asig,4) if asig else None,'overnight_gap_over_prior_execution_ATR':round((o-pc)/afill,4) if afill else None,'signal_diagnostics':diag})
 m['new_trade_details']=proof
 m['entry_phases']=dict(Counter(t['phase'] for t in proof));m['outside_known_June_closed_winners']=sum(legs[t['entry']]['net']>0 for t in proof if t['entry'] in legs and not t['in_known_June'])
 m['upward_overnight_gap_ge_1p5pc']=sum(x>=.015 for x in gaplist)
 m['median_entry_overnight_gap']=st.median(gaplist) if gaplist else None
 m['upward_overnight_gap_ge_1p5pc_fraction']=m['upward_overnight_gap_ge_1p5pc']/len(gaplist) if gaplist else None
 gatr=[q['overnight_gap_over_prior_execution_ATR'] for q in proof if q['overnight_gap_over_prior_execution_ATR'] is not None]
 m['median_entry_overnight_gap_execution_ATR']=st.median(gatr) if gatr else None
 return m

def neighbors(arm):
 if arm=='D':
  return [replace(DEFAULT,**{k:v}) for k,v in [('min_deep',1.75),('min_deep',2.25),('max_deep',3.5),('max_deep',4.5),('distance',.75),('distance',1.25)]]
 return [replace(DEFAULT,impulse=v) for v in (.75,1.25)]

def experiment(x,periods,expected=None,do_sens=True,execution_atr=None):
 q={k:variants(x,k,DEFAULT) for k in ('D','N')}
 match=0;stats={};pairs={};missed={}
 for label,p in periods.items():
  up=bt.legs([a for a in x.bars if a['date']<=p[1]])
  a={k:evaluate(x,k,p,candidates=q.get(k)) for k in ARMS}
  m={k:augmented(x,v,up,k,execution_atr) for k,v in a.items()}
  if expected is not None and label in expected['metrics']:
   z=e4.describe(x,a['V4'],up);z.pop('main_leg_details')
   if z!=expected['metrics'][label]['V4']:raise ValueError('baseline 05 mismatch '+label)
   match+=1
  pairs[label]={k:e4.relative_windows(a['V4'],a[k]) for k in ('D','N')}
  missed[label]={k:e4.missed(m['V4'],m[k]) for k in ('D','N')}
  for k in ARMS:m[k].pop('main_leg_details')
  stats[label]=m
 stress={};sens={}
 late=periods['test'];up=bt.legs([a for a in x.bars if a['date']<=late[1]])
 for fee,delay in ((.0025,1),(.005,1),(.001,2),(.005,2)):
  tag=f'{round(fee*10000)}bp_D{delay}'
  r={k:evaluate(x,k,late,fee=fee,delay=delay,candidates=q.get(k)) for k in ARMS}
  m={k:augmented(x,v,up,k,execution_atr) for k,v in r.items()}
  if expected is not None:
   z=e4.describe(x,r['V4'],up);z.pop('main_leg_details')
   if z!=expected['stress'][tag]['V4']:raise ValueError('baseline 05 stress mismatch '+tag)
   match+=1
  for k in ARMS:m[k].pop('main_leg_details')
  stress[tag]=m
 if do_sens:
  for k in ('D','N'):
   pairsens=[]
   for v in neighbors(k):
    qv=augmented(x,evaluate(x,k,late,v),up,k,execution_atr);qv.pop('main_leg_details');pairsens.append({'config':v.__dict__,'metrics':qv})
   sens[k]=pairsens
 seen={b['date'] for b in x.bars if periods['full'][0]<=b['date']<=periods['full'][1]}
 co={k:{'eligible_shape_days_in_full':sum(v['eligible'] for i,v in enumerate(r) if x.bars[i]['date'] in seen),
        'flags_overlap_counts_full':dict(Counter(s for i,v in enumerate(r) if x.bars[i]['date'] in seen for s in v['flags']))} for k,r in q.items()}
 return dict(metrics=stats,stress=stress,nearby=sens,event_pairs=pairs,missed=missed,features=co,baseline_05_exact_checks=match,raw_simultaneous_shape_days_full=sum(q['D'][i]['eligible'] and q['N'][i]['eligible'] for i,b in enumerate(x.bars) if b['date'] in seen))

def gate(pr,old,new,arm):
 m=pr['metrics'];t=m['test'][arm];f=m['full'][arm];w=m['test']['V4']
 ret=lambda k:k[arm]['return']-k['V4']['return']
 risk=lambda k:k[arm]['mdd']-k['V4']['mdd']
 delta_exposure=(t['mid_leg_exposure'] or 0)-(w['mid_leg_exposure'] or 0)
 guards={}
 guards['development_or_validation_gain']=bt.score(m['development'][arm])>=bt.score(m['development']['V4']) or (ret(m['validation'])>=.02 and risk(m['validation'])>=-.01)
 guards['late_economic_improvement']=ret(m['test'])>=.02 and risk(m['test'])>=-.015 and delta_exposure>=.05
 guards['individual_years_not_harmed']=all(ret(m[y])>=-.03 for y in ('2025','2026')) and any(ret(m[y])>0 for y in ('2025','2026'))
 guards['fee_delay_safe']=all(ret(pr['stress'][k])>=-.02 for k in ('25bp_D1','10bp_D2'))
 p=pr['nearby'][arm];guards['nearby']=sum(z['metrics']['return']>=w['return']-.05 and z['metrics']['mdd']>=w['mdd']-.03 for z in p)*3>=len(p)*2
 guards['required_trade_counts_and_wins_excluding_known']=f['new_closed_trades']>=4 and f['outside_known_June_closed_winners']>=2 and t['new_closed_trades']>=2 and t['outside_known_June_closed_winners']>=1 and f['completed_trades']>=10 and t['completed_trades']>=5
 r=pr['event_pairs'];positive=set()
 for label in ('development','validation','test'):
  for d in r[label][arm]['nonoverlap_10_session']:
   if d['log_delta']>1e-7 and not KNOWN[0]<=d['signal']<=KNOWN[1]:positive.add(d['signal'])
 guards['two_positive_nonoverlap_windows_outside_June']=len(positive)>=2
 guards['incremental_profit_not_concentrated']=f['largest_incremental_P_profit_share'] is not None and f['largest_incremental_P_profit_share']<=.8
 top=pr['missed']['full'][arm]['missed_baseline_legs']
 guards['a_rescued_missed_leg_other_than_known_June']=any(not (x['start']=='2026-06-08' and x['end']=='2026-06-30') and x['P_exposure']-x['V4_exposure']>=.2 for x in top)
 guards['both_viewed_transfer_not_harmed']=len(old)==2 and all(ret(v['metrics']['test'])>=-.05 and risk(v['metrics']['test'])>=-.02 for v in old.values())
 ff=new.get('experiment',{}).get('metrics',{}).get('test',{})
 guards['fresh_data_grade_and_minimum']=new.get('data_grade')=='PASS' and bool(ff) and ret(ff)>=-.05 and risk(ff)>=-.02 and ff[arm]['completed_trades']>=5 and new['experiment']['metrics']['full'][arm]['completed_trades']>=5 and ff[arm]['new_closed_trades']>=2 and ff[arm]['new_closed_losses']<ff[arm]['new_closed_trades']
 return guards

def seal(prefix):
 path=HERE/(prefix+'_PROTOCOL.md') if prefix!='ITERATION06_SHARED' else HERE/'ITERATION06_SHARED_GATE.md'
 m=json.loads((HERE/(prefix+'_FREEZE.json')).read_text())
 if hash_bytes(path)!=m['sha256']:raise ValueError(str(path))
 return m

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--data',type=Path,default=e4.BASE/'private-data')
 p.add_argument('--transfer',type=Path,default=i5.R04/'private-data')
 p.add_argument('--reference',type=Path,default=R05/'results'/'iteration05_summary.json')
 p.add_argument('--fresh',type=Path,default=HERE/'private-data')
 p.add_argument('--out',type=Path,default=HERE/'results')
 a=p.parse_args()
 stamps={k:seal('ITERATION06_'+k) for k in ('DEEP','SHARED')}
 # The independently authored arc is immutable by SHA; it must also have a dated protocol before results.
 ap=HERE/'ITERATION06_ACCELERATION_PROTOCOL.md'
 if not ap.is_file():raise ValueError('copy independently authored preregistration first')
 acc_seal=json.loads((HERE/'ITERATION06_ACCELERATION_FREEZE.json').read_text())
 if hash_bytes(ap)!=acc_seal['frozen_hashes']['protocol'] or ACC_CODE_SHA!=acc_seal['frozen_hashes']['code']:raise ValueError('acceleration protocol changed')
 stamps['ACCELERATION']=acc_seal
 reference=json.loads(a.reference.read_text())
 bt.verify_data(a.data);c=bt.load(a.data/'index.csv');raw=bt.load(a.data/'etf-raw.csv');adj=bt.load(a.data/'etf-adjusted.csv');exe=bt.align(c,adj,raw)[0]
 primary=experiment(bt.Indicators(c,exe),e4.FOLDS,reference['primary'],execution_atr=execution_atr_map(adj))
 old={}
 mf=a.transfer/'provenance04.json'
 if mf.exists():
  acts=e4.load_edits()
  for k,z in json.loads(mf.read_text())['symbols'].items():
   f=a.transfer/(k+'-raw.csv')
   if hashlib.sha256(f.read_bytes()).hexdigest()!=z['sha256']:raise ValueError('viewed transfer corrupted')
   r=bt.load(f);u,e,flags=e4.normalized(r,acts[k]['actions'],acts[k]['cap'])
   if flags:raise ValueError('viewed cohort unexpectedly has unknown adjusted events')
   old[k]=experiment(bt.Indicators(u,e),e4.FOLDS,reference['viewed_transfer'][k]['experiment'],False,execution_atr_map(u))
 fresh={}
 mf=a.fresh/'fresh_provenance.json'
 if mf.exists():
  v=json.loads(mf.read_text());f=a.fresh/'588120-raw.csv'
  if hashlib.sha256(f.read_bytes()).hexdigest()!=v['sha256']:raise ValueError('fresh quote hash mismatch')
  r=bt.load(f);ed={'2026-06-24':{'ratio':2.}}
  u,e,flags=e4.normalized(r,ed,'.20')
  if len(u)<700 or u[0]['date']!='2023-09-15' or u[-1]['date']!=bt.CUTOFF:raise ValueError('fresh transfer coverage')
  hold=[q|{'can_fill':False} if q['date']=='2026-06-24' else q for q in e]
  x=bt.Indicators(u,e);safe=bt.Indicators(u,hold);bad=[];split_pairs=0
  for period in FRESH_PERIOD.values():
   for arm in ARMS:
    for fee,d in ((.001,1),(.0025,1),(.005,1),(.001,2),(.005,2)):
     split_pairs+=1
     if evaluate(x,arm,period,fee=fee,delay=d)!=evaluate(safe,arm,period,fee=fee,delay=d):bad.append({'period':period,'arm':arm,'fee':fee,'delay':d})
  ident=not bad
  fresh={'data_grade':'PASS' if not flags and ident else 'INCONCLUSIVE','quote_manifest':v,'action':ed,'never_trade_split_sensitivity_equal':ident,'split_pairs':split_pairs,'split_changed_pairs':bad,'unexpected_no_fill':flags,'historical_transfer_not_independent_future':True,'experiment':experiment(x,FRESH_PERIOD,do_sens=False,execution_atr=execution_atr_map(u))}
 records={k:gate(primary,old,fresh,k) for k in ('D','N')}
 o=a.out;o.mkdir(exist_ok=True,parents=True)
 r=dict(stamps=stamps,primary=primary,viewed_transfer=old,fresh_588120=fresh,gates=records,passed={k:all(v.values()) for k,v in records.items()},live_change=False)
 (o/'iteration06_summary.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
 cols=['market','period','arm','sessions','return','mdd','cagr','completed_trades','new_closed_trades','new_closed_losses','outside_known_June_closed_winners','mid_leg_exposure','turnover_annual']
 with (o/'iteration06_summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,cols,extrasaction='ignore');w.writeheader()
  for k,z in {'000688_to_588000':primary,**old,**({'588120':fresh['experiment']} if fresh else {})}.items():
   for label,g in z['metrics'].items():
    for arm,h in g.items():w.writerow({'market':k,'period':label,'arm':arm,**h})
 print(json.dumps({'passed_historical_gate':r['passed'],'gates':records,'fresh':fresh.get('data_grade'),'exact_v4_primary_checks':primary['baseline_05_exact_checks']},ensure_ascii=False))
if __name__=='__main__':main()
