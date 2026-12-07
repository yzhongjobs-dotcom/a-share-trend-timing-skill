import datetime as dt
import unittest
from unittest.mock import patch
from backtest import Indicators, Rule, RULES, run, signal, align, legs

def sample(closes):
 return [{'date':(dt.date(2021,1,1)+dt.timedelta(days=i)).isoformat(),'open':c,'high':c*1.015,'low':c*.985,'close':c,'volume':100.,'amount':10000.} for i,c in enumerate(closes)]
def decisions(x,i,r,m,p,*rest):
 return {60:(.3,'starter','buy',0.),62:(1.,'trend','add',0.),64:(0.,'flat','sell',0.)}.get(i)
class Tests(unittest.TestCase):
 def test_withhold_last_close_trade(self):
  a=sample([10.]*75)
  with patch('backtest.signal',side_effect=decisions):
   r=run(Indicators(a),Rule('test'),a[59]['date'],a[60]['date'])
  self.assertEqual(r['orders'],[])
  self.assertEqual(r['pending_at_end'],'buy')
 def test_next_open_latency_fees(self):
  a=sample([10.]*75)
  a[61]['open']=8.;a[65]['open']=12.
  with patch('backtest.signal',side_effect=decisions):
   r=run(Indicators(a),Rule('test'),a[59]['date'],a[67]['date'],fee=.001)
  self.assertEqual([o['fill'] for o in r['orders']],[a[i]['date'] for i in [61,63,65]])
  self.assertEqual([o['lag_sessions'] for o in r['orders']],[1,1,1])
  self.assertGreater(r['rows'][-1]['nav'],1.2)
  self.assertAlmostEqual(r['cycles'][0]['net'],r['rows'][-1]['nav']-1)
  self.assertEqual(r['rows'][-1]['exposure'],0.0)
 def test_exact_flat_after_exit_allows_reentry(self):
  a=sample([10.]*75);a[61]['open']=8.;a[65]['open']=12.
  def decide(x,i,r,m,pos,*rest):
   if i==66 and not pos:return (1.,'trend','reentry',0.)
   return decisions(x,i,r,m,pos,*rest)
  with patch('backtest.signal',side_effect=decide):
   q=run(Indicators(a),Rule('test'),a[59]['date'],a[69]['date'],fee=.001)
  self.assertEqual([o['why'] for o in q['orders']],['buy','add','sell','reentry'])
  self.assertEqual(q['orders'][-1]['fill'],a[67]['date'])
 def test_fees_reduce_wealth(self):
  a=sample([10.]*75)
  with patch('backtest.signal',side_effect=decisions):
   z=run(Indicators(a),Rule('test'),a[59]['date'],a[67]['date'],fee=0.)
   fee=run(Indicators(a),Rule('test'),a[59]['date'],a[67]['date'],fee=.001)
  self.assertAlmostEqual(z['rows'][-1]['nav'],1.)
  self.assertLess(fee['rows'][-1]['nav'],1.)
  self.assertTrue(all(0<=q['exposure']<=1 for q in fee['rows']))
 def test_cap_prohibits_fill_until_next_open(self):
  a=sample([10.]*75);exe=[dict(b) for b in a];exe[61]['up_block']=True
  with patch('backtest.signal',side_effect=lambda x,i,*rest:(.3,'starter','buy',0.) if i==60 else None):
   r=run(Indicators(a,exe),Rule('test'),a[59]['date'],a[67]['date'])
  self.assertEqual(r['orders'][0]['fill'],a[62]['date'])
  self.assertEqual(r['blocked'],{'limit_up':1})
 def test_active_cannot_use_future(self):
  a=sample([10.]*59+[9.]*22+[9.4,9.8,10.2,10.5,11.,10.,9.]+[9.]*30)
  beg=a[59]['date'];end=a[86]['date']; prefix=a[:87]
  for rule in RULES:
   self.assertEqual(run(Indicators(a),rule,beg,end),run(Indicators(prefix),rule,beg,end))
 def test_v4_reversal_stop_compares_fill_open(self):
  a=sample([101.]*90);i=73;fill=70
  a[fill]['open']=120.
  r=signal(Indicators(a),i,RULES[3],'reversal',True,fill,fill,98.)
  self.assertEqual(r[2],'reversal_failed')
 def test_reversal_confirmation_rejects_falling_next_close(self):
  a=sample([100.]*65+[91.,95.,94.,98.])
  a[66].update(high=95.,low=90.,amount=11000.)
  self.assertFalse(Indicators(a).reversal(67))
  a[67]['close']=95.
  self.assertTrue(Indicators(a).reversal(67))
 def test_requires_true_monetary_turnover(self):
  a=sample([100.]*65); del a[-1]['amount']
  with self.assertRaises(KeyError):Indicators(a)
 def test_calendar_guard_and_stale_mark(self):
  a=sample([10.,10.,10.,10.]);p=[a[1],a[3]]
  e,counts=align(a,p,p)
  self.assertIsNone(e[0]);self.assertFalse(e[2]['can_fill'])
  self.assertEqual(e[2]['close'],10.)
  self.assertEqual(counts,{'missing_before_launch':1,'missing_session':1})
 def test_completed_leg_only(self):
  x=legs(sample([100.,80.,90.,100.,108.,94.,110.]))
  self.assertEqual(len(x),1);self.assertAlmostEqual(x[0]['strength'],.35)
if __name__=='__main__':unittest.main()
