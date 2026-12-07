import datetime as dt,hashlib,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import iteration05 as it

class Bars:
 def __init__(self):
  self.c=[105.]*66+[102.,100.]+[101.5]*10+[102.,99.8,101.,105.,104.8,102.]+[102.]*20
  self.bars=[dict(high=c+.2,date=(dt.date(2020,1,1)+dt.timedelta(days=i)).isoformat()) for i,c in enumerate(self.c)]
 def ma(self,w,i):
  return 94.+.01*i if w==60 else 100.
 def atr(self,i):return 2.
 def hi(self,w,i):return max(self.c[i-w+1:i+1])

class Tests(unittest.TestCase):
 def test_freeze_hash(self):
  doc=json.loads((it.HERE/'ITERATION05_FREEZE.json').read_text())
  self.assertEqual(doc['sha256'],hashlib.sha256((it.HERE/'ITERATION05_PROTOCOL.md').read_bytes()).hexdigest())
 def test_causal_start_then_low(self):
  q=it.features(Bars())
  self.assertEqual(q[66]['event'],'started');self.assertEqual(q[66]['trough'],66)
  self.assertEqual(q[67]['event'],'deepened');self.assertEqual(q[67]['trough'],67)
 def test_later_shallower_low_does_not_replace(self):
  q=it.features(Bars());self.assertEqual(q[78]['trough'],67)
  self.assertIn('anchor_age',q[78]['flags'])
  self.assertFalse(q[78]['eligible'])
 def test_same_low_does_not_refresh_age(self):
  x=Bars();x.c[74]=100.;q=it.features(x)
  self.assertEqual(q[74]['trough'],67)
 def test_new_strict_low_refreshes_age_of_same_episode(self):
  q=it.features(Bars())
  self.assertEqual(q[79]['start'],66);self.assertEqual(q[79]['trough'],79)
  self.assertEqual(q[79]['event'],'deepened')
 def test_same_day_recovery_does_not_create_new_episode(self):
  q=it.features(Bars())
  self.assertEqual(q[81]['event'],'peak_recovered_after_evaluation');self.assertEqual(q[81]['start'],66)
  self.assertEqual(q[82]['event'],'rearmed_after_peak_recovered');self.assertIsNone(q[82]['start'])
  self.assertEqual(q[83]['event'],'started');self.assertEqual(q[83]['start'],83)
 def test_same_day_trend_invalidation_precedes_entry(self):
  x=Bars();x.c[75]=90.;q=it.features(x)
  self.assertFalse(q[75]['eligible']);self.assertEqual(q[75]['flags'],['trend_invalidated'])
  self.assertEqual(q[75]['state'],'wait')
 def test_future_bar_perturbation_cannot_change_current_state(self):
  x=Bars();at=81;pre=it.features(x)[:at+1]
  x.c[at+1:]=[188.]*(len(x.c)-at-1);x.bars[at+1:]=[dict(high=188.4,date=d['date']) for d in x.bars[at+1:]]
  self.assertEqual(it.features(x)[:at+1],pre)
 def test_candidate_gate_uses_preceding_high_strictly(self):
  x=Bars();x.bars[80]['high']=x.c[81];q=it.features(x)
  self.assertIn('prior_high',q[81]['flags']);self.assertFalse(q[81]['eligible'])
if __name__=='__main__':unittest.main()
