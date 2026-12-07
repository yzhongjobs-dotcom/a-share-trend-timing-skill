"""Deterministic historical ETF quote download, for private local use."""
import argparse,csv,concurrent.futures,datetime as dt,hashlib,json,pathlib,urllib.request
PAGES=[('2020-01-01','2021-12-31'),('2022-01-01','2023-12-31'),('2024-01-01','2025-12-31'),('2026-01-01','2026-12-04')]
SYMBOLS={'510500':('sh',1),'512100':('sh',1)}
PRICE='https://web.ifzq.gtimg.cn/appstock/app/fqkline/get'
AMOUNT='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get'
EM='https://push2his.eastmoney.com/api/qt/stock/kline/get'

def get(url,referer):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':referer})
 with urllib.request.urlopen(req,timeout=15) as r:b=r.read()
 return b,dict(url=url,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())

def piece(spec):
 s,sect,lo,hi=spec;sid=SYMBOLS[s][0]+s
 if sect=='amount':
  url=f'{AMOUNT}?_var=kline_dayqfq&param={sid},day,{lo},{hi},640,qfq'
 else:url=f'{PRICE}?param={sid},day,{lo},{hi},640,'+('qfq' if sect=='qfq_diagnostic' else '')
 for attempt in range(2):
  try:
   b,m=get(url,'https://gu.qq.com/')
   if sect=='amount':b=b[b.index(b'{'):]
   j=json.loads(b)['data'][sid];key='qfqday' if sect in ('amount','qfq_diagnostic') and 'qfqday' in j else 'day'
   return spec,j[key],m|{'key':key}
  except Exception as e:
   error=e
 raise RuntimeError(spec) from error

def eastmoney(s):
 params=f'?secid={SYMBOLS[s][1]}.{s}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=0&beg=20200101&end=20261204&lmt=2000'
 for base in (EM,EM.replace('push2his','7.push2his')):
  try:
   b,m=get(base+params,'https://quote.eastmoney.com/')
   return {r[0]:r for r in (s.split(',') for s in json.loads(b)['data']['klines'])},m
  except Exception:pass
 return {},None

def roll(parts,sect):
 out={}
 for part in parts:
  for a in part:
   date,o,c,h,l,v,*extra=a
   if '2020-01-01'<=date<='2026-12-04':
    val=[float(o),float(h),float(l),float(c),float(v), float(extra[2])*10000. if sect=='amount' else None]
    if date in out and out[date]!=val:raise ValueError('provider reports different values for '+date)
    out[date]=val
 return out

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=pathlib.Path,default=pathlib.Path('private-data'));a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 todo=[(s,t,l,h) for s in SYMBOLS for t in ('raw','amount','qfq_diagnostic') for l,h in PAGES]
 with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
  k={s:pool.submit(eastmoney,s) for s in SYMBOLS}
  pieces=list(pool.map(piece,todo))
  other={s:f.result() for s,f in k.items()}
 manifest={'fetched_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'symbols':{}}
 for symbol in SYMBOLS:
  raw,am,qf=(roll([p for (s,k,_,_),p,m in pieces if s==symbol and k==t],t) for t in ('raw','amount','qfq_diagnostic'))
  dates=sorted(raw)
  if set(dates)!=set(am) or set(dates)!=set(qf) or len(dates)<1500 or dates[-1]!='2026-12-04':raise ValueError(f'missing coverage {symbol}: {len(raw)},{len(am)},{len(qf)}, {dates[-1]}')
  if any(am[d][-1]<=0 for d in dates):raise ValueError(f'nonpositive amounts {symbol}')
  raw_csv=a.out/f'{symbol}-raw.csv'
  with raw_csv.open('w',newline='') as f:
   w=csv.writer(f);w.writerow(('date','open','high','low','close','volume','amount','qfq_close_diagnostic'))
   for d in dates:w.writerow([d,*raw[d][:5],am[d][-1],qf[d][3]])
  check,meta=other[symbol]
  overlap=set(dates)&check.keys()
  ohlc=lambda d:max(abs(raw[d][i]-float(check[d][j])) for i,j in ((0,1),(1,3),(2,4),(3,2)))
  ca=[abs(am[d][-1]-float(check[d][6]))/am[d][-1] for d in overlap]
  diagnostics={'crosscheck_request':meta,'overlap':len(overlap),'ohlc_absolute_delta_max':max(map(ohlc,overlap),default=None),'amount_relative_delta_max':max(ca,default=None),'different_dates':len(set(dates)^check.keys()) if check else None}
  manifest['symbols'][symbol]={'first':dates[0],'last':dates[-1],'sessions':len(dates),'sha256':hashlib.sha256(raw_csv.read_bytes()).hexdigest(),'crosscheck':diagnostics,'requests':[m for (s,*_),_,m in pieces if s==symbol]}
  print(symbol,len(dates),dates[0],dates[-1],diagnostics,flush=True)
 (a.out/'provenance04.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
