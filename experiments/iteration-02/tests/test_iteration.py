"""Mechanical invariants using synthetic prices only."""
import datetime as dt, unittest
from unittest.mock import patch
import iteration as it

def bars(prices):
 return [dict(date=(dt.date(2021,1,1)+dt.timedelta(days=i)).isoformat(),open=p,high=p,low=p,close=p,volume=100.,amount=1e4) for i,p in enumerate(prices)]

class Rules(unittest.TestCase):
 def test_resumption_requires_anchor_age_and_a_rising_broad_trend(self):
  x=it.Indicators(bars([float(n) for n in range(1,110)]))
  self.assertFalse(it.resume_eligible(x,92,None))
  self.assertFalse(it.resume_eligible(x,92,90))
  self.assertTrue(it.resume_eligible(x,93,90))
  self.assertTrue(it.resume_eligible(x,110-1-1,90))
  self.assertFalse(it.resume_eligible(x,92,71))
  y=it.Indicators(bars([100.]*93+[99.]))
  self.assertFalse(it.resume_eligible(y,93,90))
 def test_breakout_requires_next_close_above_original_and_current_ma(self):
  b=bars([100.]*61+[104.,101.,97.])
  x=it.Indicators(b)
  self.assertFalse(it.breakout_confirmed(x,61,(61,100.5)))
  self.assertTrue(it.breakout_confirmed(x,62,(61,100.5)))
  self.assertFalse(it.breakout_confirmed(x,62,(61,101.0)))
  self.assertFalse(it.breakout_confirmed(x,63,(61,100.5)))
 def test_entry_confirmation_does_not_fill_at_confirmation_open(self):
  b=bars([100.]*61+[104.,103.,103.,103.])
  orig=it.signal
  def fake(x,i,*rest):
   return (1.,'trend','base_breakout',0.) if i==61 else orig(x,i,*rest)
  with patch('iteration.signal',side_effect=fake):
   r=it.replay(it.Indicators(b),'E_check',b[60]['date'],b[-1]['date'])
  self.assertEqual([u['fill'] for u in r['orders']],[b[63]['date']])
  self.assertEqual([e['event'] for e in r['events']],['base_delay','base_confirmed'])
 def test_pending_confirmation_does_not_override_fast_reversal(self):
  a=bars([100.]*61+[104.,103.,103.,103.])
  def fake(x,i,*rest):
   return {61:(1.,'trend','base_breakout',0.),62:(1.,'reversal','fast_reversal',98.)}.get(i)
  with patch('iteration.signal',side_effect=fake):
   r=it.replay(it.Indicators(a),'E_check',a[60]['date'],a[-1]['date'])
  self.assertEqual([o['why'] for o in r['orders']],['fast_reversal'])
  self.assertIn('base_superseded_by_fast',[o['event'] for o in r['events']])
 def test_soft_exit_deferral_does_not_modify_hard_stop(self):
  b=bars([60.+i*.5 for i in range(100)])
  x=it.Indicators(b)
  self.assertFalse(it.can_defer_exit(x,88,None))
  self.assertFalse(it.can_defer_exit(x,88,80))
  self.assertTrue(it.can_defer_exit(x,89,80))
  b[89].update(close=85.,high=85.,low=85.,open=85.)
  self.assertFalse(it.can_defer_exit(it.Indicators(b),89,80))
 def test_no_lookahead_future_perturbation(self):
  seq=[110.]*57+list(range(110,86,-1))+[89.,91.,95.,99.,104.,97.,94.,97.,103.,108.,109.,113.,116.,113.,109.,107.,102.]+[101.] *10
  all_=bars(seq);end=all_[93]['date'];be=all_[60]['date']
  for arm in it.ARMS:
   self.assertEqual(it.replay(it.Indicators(all_),arm,be,end),it.replay(it.Indicators(all_[:94]),arm,be,end))
 def test_split_is_not_a_down_limit_at_normal_open(self):
  raw=[{'date':'2026-07-20','close':3.0},{'date':'2026-07-21','open':1.01}]
  ex=[{}, {'down_block':True}]
  i=it.split_day_limits(ex,raw)
  self.assertEqual(i,1)
  self.assertEqual(ex[1],{'up_block':False,'down_block':False})
 def test_half_up_adjustment_limit_applies(self):
  raw=[{'date':'2026-07-20','close':3.0},{'date':'2026-07-21','open':.80}]
  ex=[{}, {'down_block':True}]
  it.split_day_limits(ex,raw)
  self.assertTrue(ex[1]['down_block'])
if __name__=='__main__':unittest.main()
