#!/usr/bin/env python3
"""Fetch source series privately; vendor bars not bundled or redistributed."""
import datetime as dt, json, hashlib, csv, pathlib, argparse, urllib.request
import concurrent.futures

END='2026-12-04'
START='2019-12-31'
TE='https://web.ifzq.gtimg.cn/appstock/app/fqkline/get'
TE_AMOUNT='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get'
EM='https://push2his.eastmoney.com/api/qt/stock/kline/get'
PAGES=[('2020-01-01','2021-12-31'),('2022-01-01','2023-12-31'),('2024-01-01','2025-12-31'),('2026-01-01',None)]
HEAD=['date','open','high','low','close','volume','amount']
def fetch(url, referer='https://gu.qq.com/'):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':referer})
 with urllib.request.urlopen(req, timeout=20) as r:b=r.read()
 return b,{'url':url,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
def tencent(spec):
 sym,mode,lo,hi,amount=spec
 url=(f'{TE_AMOUNT}?_var=kline_dayqfq&param=sh{sym},day,{lo},{hi},640,qfq' if amount else f'{TE}?param=sh{sym},day,{lo},{hi},640,{mode}')
 last=None
 for attempt in range(2):
  try:
   b,meta=fetch(url)
   if amount:b=b[b.index(b'{'):]
   z=json.loads(b);k=z['data']['sh'+sym]
   key=('qfqday' if mode=='qfq' and 'qfqday' in k else 'day')
   rows=k.get(key,[])
   if not rows:raise ValueError(f'empty quotation series {spec}')
   return spec,rows,{**meta,'key':key}
  except Exception as e:last=e
 raise RuntimeError(spec) from last
def parse(rows,start,end,amount=False):
 out={}
 for date,o,c,h,l,v,*extra in rows:
  if start<=date<=end:
   vals=[date,*map(float,(o,h,l,c,v)),float(extra[2])*10000. if amount else None]
   if date in out and out[date]!=vals:raise ValueError('provider overlap disagreement '+date)
   out[date]=vals
 return [out[x] for x in sorted(out)],out
def save(p,rows):
 with p.open('w',newline='') as f:
  w=csv.writer(f);w.writerow(HEAD);w.writerows(rows)
 return hashlib.sha256(p.read_bytes()).hexdigest()
def eastmoney(sym,end):
 lo='20200101' if sym=='000688' else '20201116'
 params=f'?secid=1.{sym}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=0&beg={lo}&end={end.replace("-","")}&lmt=2000'
 for base in [EM,EM.replace('push2his','7.push2his')]:
  try:
   b,m=fetch(base+params,'https://quote.eastmoney.com/')
   lines=json.loads(b)['data']['klines']
   return {a[0]:a for a in (q.split(',') for q in lines)},m
  except Exception: pass
 return {},{}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--end',default=END)
 p.add_argument('--out',type=pathlib.Path,default=pathlib.Path('private-data'))
 p.add_argument('--no-crosscheck',action='store_true')
 a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 todo=[(sym,mode,lo,min(hi or a.end,a.end),amount) for sym,mode,amount in [('000688','qfq',False),('000688','qfq',True),('588000','',False),('588000','qfq',False),('588000','qfq',True)] for lo,hi in PAGES if lo<=a.end and (sym!='588000' or (hi or a.end)>='2020-11-16')]
 with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool:
  fetched=list(pool.map(tencent,todo))
 logs={'requested_asof':a.end,'fetched_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'series':{},'eastmoney_crosscheck':{}}
 for sym,mode,name in [('000688','qfq','index.csv'),('588000','','etf-raw.csv'),('588000','qfq','etf-adjusted.csv')]:
  pieces=[(rows,meta) for (y,m,lo,hi,amt),rows,meta in fetched if y==sym and m==mode and not amt]
  t_amt=[(rows,meta) for (y,m,lo,hi,amt),rows,meta in fetched if y==sym and amt]
  rows,_=parse([r for part,_ in pieces for r in part],START,a.end)
  _,amap=parse([r for part,_ in t_amt for r in part],START,a.end,True)
  if len(rows)<900 or rows[-1][0]!=a.end or set(amap)!=set(r[0] for r in rows):raise ValueError(f'coverage mismatch {sym}: price {len(rows)}, amount {len(amap)}')
  for r in rows:
   r[-1]=amap[r[0]][-1]
   if r[-1]<=0:raise ValueError('missing monetary amount on '+r[0])
  logs['series'][name]={'rows':len(rows),'first':rows[0][0],'last':rows[-1][0],'canonical_sha256':save(a.out/name,rows),'quote_requests':[m for _,m in pieces],'amount_requests':[m for _,m in t_amt]}
  if not a.no_crosscheck and name!='etf-adjusted.csv':
   em,meta=eastmoney(sym,a.end);overlap=[r for r in rows if r[0] in em]
   q=lambda r:max(abs(r[i]-float(em[r[0]][j])) for i,j in [(1,1),(2,3),(3,4),(4,2)])
   pct=[abs(r[-1]-float(em[r[0]][6]))/r[-1] for r in overlap]
   logs['eastmoney_crosscheck'][name]={'requests':meta,'coverage':len(em),'overlap':len(overlap),'max_ohlc_absolute_delta':max(map(q,overlap),default=None),'amount_relative_delta_over_1pc_sessions':sum(i>.01 for i in pct),'amount_max_relative_delta':max(pct,default=None)}
  print(name,len(rows),rows[0],rows[-1],flush=True)
 (a.out/'provenance.json').write_text(json.dumps(logs,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
