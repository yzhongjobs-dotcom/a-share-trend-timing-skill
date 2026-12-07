"""Test causal corporate-action treatment, chronological signals, invariant scale, and fixed gates."""
import datetime as dt, hashlib, json, math, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import iteration03 as it

def bars(p):
 return [dict(date=(dt.date(2021,1,1)+dt.timedelta(days=i)).isoformat(),open=c,high=c,low=c,close=c,volume=100.,amount=10000.,qfq_close_diagnostic=c-.1) for i,c in enumerate(p)]

class TestIteration03(unittest.TestCase):
 def test_protocol_bytes_unchanged(self):
  seal=json.loads((it.HERE/'ITERATION03_FREEZE.json').read_text())
  self.assertEqual(hashlib.sha256((it.HERE/'ITERATION03_PROTOCOL.md').read_bytes()).hexdigest(),seal['sha256'])
 def test_ex_dividend_causal_invariance(self):
  r=bars([3.,3.,2.88,2.88,2.80])
  r[4]['qfq_close_diagnostic']=.10 # malicious-looking vendor perturbation irrelevant
  k={r[2]['date']:.12, r[4]['date']:.08}
  a,e,_=it.cause_adjust(r,k,'.1')
  cut,ex,_=it.cause_adjust(r[:4],k,'.1')
  self.assertEqual(a[:4],cut)
  self.assertEqual(e[:4],ex)
  self.assertAlmostEqual(a[2]['close'],3.)
  self.assertAlmostEqual(a[4]['close'],3.)
  self.assertFalse(e[4]['down_block'])
 def test_reference_uses_raw_ex_right_limit(self):
  r=bars([3.,2.7,2.43])
  a,e,_=it.cause_adjust(r, {r[1]['date']:.3},'.1')
  self.assertFalse(e[1]['down_block'])
  self.assertTrue(e[2]['down_block'])
  self.assertTrue(e[2]['can_fill']) # directional only at exact limit
  self.assertAlmostEqual(a[1]['close'],3.)
 def test_unknown_raw_extreme_can_only_delay(self):
  r=bars([3.,2.50,2.6])
  _,e,flags=it.cause_adjust(r,{},'.1')
  self.assertFalse(e[1]['can_fill'])
  self.assertEqual(flags,[r[1]['date']])
 def test_atr_gate_is_scale_invariant(self):
  b=bars(list(range(75,175)));a=it.Indicators(b);q=it.Indicators(bars([2*p['close'] for p in b]))
  for i in range(65,len(b)):self.assertEqual(it.trend_clear(a,i,it.SETS['C_long']),it.trend_clear(q,i,it.SETS['C_long']))
 def test_anchor_maturity_window(self):
  a=it.Indicators(bars(list(range(40,150))))
  self.assertFalse(it.L_gate(a,80,None,it.SETS['L_reenter']))
  self.assertFalse(it.L_gate(a,80,78,it.SETS['L_reenter']))
  self.assertTrue(it.L_gate(a,80,77,it.SETS['L_reenter']))
  self.assertTrue(it.L_gate(a,80,50,it.SETS['L_reenter']))
  self.assertFalse(it.L_gate(a,80,49,it.SETS['L_reenter']))
 def test_signal_fills_next_open_and_future_is_irrelevant(self):
  b=bars([100.]*70 + list(range(101,120)) + [113.,117.,123.,99.]+[99.]*10)
  first,last=b[68]['date'],b[92]['date']
  for arm,v in it.SETS.items():
   a=it.Indicators(b);cut=it.Indicators(b[:93])
   r=it.replay(a,v,first,last)
   self.assertEqual(r,it.replay(cut,v,first,last))
   self.assertTrue(all(q['lag_sessions']>=1 for q in r['orders']))
  self.assertTrue(it.replay(a,it.SETS['C_long'],first,last)['orders'])
 def test_regime_accounting_uses_prior_close(self):
  b=bars([100.]*80+[150.,150.,150.]+[150.]*10)
  a=it.Indicators(b)
  base=it.replay(a,it.SETS['V4'],b[80]['date'],b[82]['date'])
  m=it.describe(a,base,[])
  self.assertEqual(m['regime']['flat']['sessions'],1)
  self.assertEqual(m['regime']['up']['sessions'],2)
  self.assertEqual(sum(x['sessions'] for x in m['regime'].values()),m['sessions'])
if __name__=='__main__':unittest.main()
