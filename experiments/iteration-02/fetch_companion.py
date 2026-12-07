"""Download 588200 to a private folder; never publish quotes."""
from pathlib import Path
import argparse, concurrent.futures, importlib.util, json, subprocess
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--baseline',type=Path,default=Path('../astar-strategy'))
 p.add_argument('--out',type=Path,default=Path('private-data'))
 a=p.parse_args()
 spec=importlib.util.spec_from_file_location('vendor_fetch',a.baseline/'fetch_data.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 todo=[('588200',adj,lo,hi,amount) for adj,amount in [('',False),('qfq',False),('qfq',True)] for lo,hi in [('2022-10-26','2023-12-31'),('2024-01-01','2025-12-31'),('2026-01-01','2026-12-04')]]
 with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool: items=list(pool.map(mod.tencent,todo))
 _,amounts=mod.parse([row for tag, piece,_ in items if tag[-1] for row in piece],'2022-10-26','2026-12-04',True)
 docs={'series':{},'requests':[meta for _,_,meta in items]}
 a.out.mkdir(parents=True,exist_ok=True)
 for adj,name in [('', '588200-raw.csv'),('qfq','588200-adjusted.csv')]:
  rows,_=mod.parse([row for tag, piece,_ in items if tag[1]==adj and not tag[-1] for row in piece],'2022-10-26','2026-12-04')
  assert {r[0] for r in rows}==amounts.keys()
  assert len(rows)>950 and rows[0][0]=='2022-10-26' and rows[-1][0]=='2026-12-04'
  for r in rows:
   r[-1]=amounts[r[0]][-1]
   assert r[-1]>0
  docs['series'][name]={'first':rows[0][0],'last':rows[-1][0],'rows':len(rows),'sha256':mod.save(a.out/name,rows)}
  if not adj:
   em,meta=mod.eastmoney('588200','2026-12-04')
   cross=[r for r in rows if r[0] in em]
   maxp=max((max(abs(r[i]-float(em[r[0]][j])) for i,j in [(1,1),(2,3),(3,4),(4,2)]) for r in cross),default=None)
   maxa=max((abs(r[-1]-float(em[r[0]][6]))/r[-1] for r in cross),default=None)
   docs['independent']={'request':meta,'ohlc_max_abs_diff':maxp,'amount_max_rel_diff':maxa,'overlap':len(cross)}
 (a.out/'588200-provenance.json').write_text(json.dumps(docs,ensure_ascii=False,indent=2)+'\n')
 print({k:v['rows'] for k,v in docs['series'].items()})
if __name__=='__main__':main()
