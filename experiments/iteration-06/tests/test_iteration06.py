import datetime as dt,json,math,sys,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import iteration06 as it

def bars(cs):
 return [dict(date=(dt.date(2021,1,1)+dt.timedelta(days=i)).isoformat(),open=c,high=c+.5,low=c-.5,close=c,volume=100.,amount=10000.) for i,c in enumerate(cs)]

class Tests(unittest.TestCase):
 def test_frozen_protocols_match(self):
  for key in ('DEEP','SHARED'):
   self.assertTrue(it.seal('ITERATION06_'+key)['sha256'])
 def test_D_needs_preserved_trough_and_keeps_temporal_flags(self):
  rows=bars([103.]*71);rows[68].update(close=100.,open=100.,high=100.5,low=99.5)
  x=it.bt.Indicators(rows)
  z={'trough':68,'peak':104.,'flags':['support_band','anchor_age'],'support_atr':-1.1,'event':None,'start':67}
  y=it.deep_feature(x,70,z)
  self.assertFalse(y['eligible']);self.assertEqual(y['flags'],['anchor_age'])
  y=it.deep_feature(x,70,z|{'flags':['support_band']})
  self.assertTrue(y['eligible']);self.assertGreater(y['episode_start_peak_depth_atr'],y['local_peak_depth_atr'])
 def test_D_excessive_shock_and_non_deep_reject(self):
  b=bars([106.]*71);b[68].update(close=100.,open=100.,high=100.5,low=99.5)
  x=it.bt.Indicators(b)
  z={'trough':68,'peak':106.,'flags':[],'support_atr':-.5,'event':None,'start':67}
  y=it.deep_feature(x,70,z)
  self.assertFalse(y['eligible']);self.assertIn('above_depth_cap',y['flags']);self.assertIn('not_deep_below_MA20',y['flags'])
 def test_Baseline_priority_preserved_for_each_isolated_branch(self):
  rows=bars([100.]*90);x=it.bt.Indicators(rows);period=rows[68]['date'],rows[77]['date']
  before=lambda a,i,*z:(1.,'trend','base_breakout',0.) if i==70 else None
  q=[{'eligible':i==70,'flags':[]} for i in range(90)]
  for r in ('D','N'):
   with patch.object(it.e4,'SO',before): y=it.evaluate(x,r,period,candidates=q)
   self.assertEqual(y['events'][0]['type'],'V4_priority');self.assertEqual([a['why'] for a in y['orders']],['base_breakout'])
 def test_V4_unchanged_and_candidate_fill_date(self):
  rows=bars([101.]*90);x=it.bt.Indicators(rows);p=rows[68]['date'],rows[77]['date'];q=[{'eligible':i==70,'flags':[]} for i in range(90)]
  self.assertEqual(it.evaluate(x,'V4',p),it.e4.trial(x,'V4',p))
  for r in ('D','N'):
   v=it.evaluate(x,r,p,candidates=q)
   self.assertEqual(len(v['orders']),1)
   self.assertEqual(v['orders'][0]['fill'],rows[71]['date'])
 def test_atr_scale_uses_execution_session_prior_information(self):
  b=bars([100.]*35);d=it.execution_atr_map(b)
  b[20].update(high=150.,low=95.)
  alt=it.execution_atr_map(b)
  self.assertEqual(d[b[20]['date']],alt[b[20]['date']])
  self.assertNotEqual(d[b[21]['date']],alt[b[21]['date']])
 def test_phase_is_diagnostic_only(self):
  x=it.bt.Indicators(bars([101.]*90));d=[q['date'] for q in x.bars];p=[{'start':d[72],'end':d[82]}]
  for i,k in [(70,'outside_completed_up_leg'),(74,'early'),(77,'middle'),(80,'tail')]:
   self.assertEqual(it.leg_phase(x,p,d[i])[0],k)
if __name__=='__main__':unittest.main()
