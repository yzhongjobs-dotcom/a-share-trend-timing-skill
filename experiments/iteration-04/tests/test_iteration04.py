import datetime as dt,hashlib,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import iteration04 as it

def bars(cs):
 return [{'date':(dt.date(2020,1,1)+dt.timedelta(days=i)).isoformat(),'open':c,'high':c+.24,'low':c-.24,'close':c,'volume':100.,'amount':10000.} for i,c in enumerate(cs)]

class Shape:
 def __init__(self):
  self.c=[105.]*100; self.c[82]=110.;self.c[94]=100.;self.c[99]=106.
  self.bars=[{'high':c+.5} for c in self.c]
 def ma(self,k,i):return 90.+.01*i if k==60 else 100.
 def atr(self,i):return 2.
 def hi(self,n,i):return max(self.c[i-n+1:i+1])

class Tests(unittest.TestCase):
 def test_protocol_hash_frozen(self):
  d=json.loads((it.HERE/'ITERATION04_FREEZE.json').read_text())
  self.assertEqual(hashlib.sha256((it.HERE/'ITERATION04_PROTOCOL.md').read_bytes()).hexdigest(),d['sha256'])
 def test_minimum_dip_is_prior_and_uses_support_at_dip(self):
  a=Shape();z=it.pullback(a,99)
  self.assertEqual(z['trough'],94)
  self.assertEqual(z['atr_drop'],5.)
  self.assertEqual(z['atr_support_gap'],0.)
  a.c[94]=98.9
  self.assertIsNone(it.pullback(a,99))
 def test_yesterday_intraday_high_exclusive(self):
  a=Shape();a.bars[98]['high']=106.
  self.assertIsNone(it.pullback(a,99))
 def test_yesterday_reclaim_cannot_use_today(self):
  a=Shape();a.c[98]=99.5
  self.assertIsNone(it.pullback(a,99))
 def test_V4_priority_only_one_entry_order(self):
  b=bars([10.]*90);idx=it.bt.Indicators(b)
  old=lambda x,i,r,m,h,*rest:(1.,'trend','base_breakout',0.) if i==70 else None
  fake=lambda x,i,*args:dict(trough=68,atr_drop=2.,atr_support_gap=.1) if i in (70,71) else None
  with patch.object(it,'SO',old),patch.object(it,'pullback',fake):
   q=it.trial(idx,'P',(b[65]['date'],b[75]['date']))
  self.assertEqual([o['why'] for o in q['orders']],['base_breakout'])
  self.assertEqual([o['type'] for o in q['events']],['V4_priority','occupied'])
 def test_P_fills_next_open_and_uses_same_exit_rule(self):
  b=bars([10.]*90);idx=it.bt.Indicators(b)
  old=lambda x,i,r,m,h,*rest:(0.,'flat','trend_failed',0.) if i==75 and h else None
  fake=lambda x,i,*args:dict(trough=68,atr_drop=2.,atr_support_gap=.1) if i==70 else None
  with patch.object(it,'SO',old),patch.object(it,'pullback',fake):
   q=it.trial(idx,'P',(b[65]['date'],b[80]['date']))
  self.assertEqual([o['why'] for o in q['orders']],['pullback_reclaim','trend_failed'])
  self.assertEqual([o['fill'] for o in q['orders']],[b[71]['date'],b[76]['date']])
  self.assertEqual(len(q['cycles']),1)
 def test_causal_split_merge_cash_and_prefix_invariance(self):
  raw=bars([3.,3.,1.5,1.5,2.9])
  acts={raw[2]['date']:{'ratio':2.},raw[4]['date']:{'ratio':.5,'cash':.05}}
  a,e,f=it.normalized(raw,acts)
  prefix,px,_=it.normalized(raw[:4],{raw[2]['date']:{'ratio':2.}})
  self.assertEqual(a[:4],prefix);self.assertEqual(e[:4],px)
  self.assertFalse(f)
  self.assertAlmostEqual(a[2]['close'],3.);self.assertAlmostEqual(a[4]['close'],3.)
 def test_failure_to_confirm_better_than_tolerance(self):
  a=Shape();a.c[94]=99.;a.c[93]=105.;a.c[95]=106.
  a.c[82]=100.;a.c[81]=100.
  for i in range(74,94):a.c[i]=100.
  self.assertIsNone(it.pullback(a,99))
 def test_relative_windows_exclude_overlap_and_right_edge(self):
  b=bars([10.]*30)
  nav=[{'date':x['date'],'nav':1.} for x in b]
  p={'rows':nav,'events':[{'date':b[i]['date'],'type':'added'} for i in (3,6,20,27)]}
  q=it.relative_windows({'rows':nav},p)
  self.assertEqual(len(q['nonoverlap_10_session']),1)
  self.assertEqual(q['overlap_excluded'],1);self.assertEqual(q['end_truncated'],2)
if __name__=='__main__':unittest.main()
