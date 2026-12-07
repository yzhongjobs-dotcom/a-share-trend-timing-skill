"""Fetch the single preregistered fresh-to-design cohort, 588120; raw output private."""
import argparse,concurrent.futures,hashlib,importlib.util,json,pathlib,csv,os
HERE=pathlib.Path(__file__).resolve().parent
R04=pathlib.Path(os.getenv('ASTAR_ITER04',str(pathlib.Path('experiments/iteration-04') if pathlib.Path('experiments/iteration-04').exists() else HERE.parent/'astar-iteration04')))
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=pathlib.Path,default=HERE/'private-data');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 spec=importlib.util.spec_from_file_location('old_fetch',R04/'fetch_transfer04.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.SYMBOLS={'588120':('sh',1)}
 periods=[('2023-09-15','2023-12-31'),('2024-01-01','2025-12-31'),('2026-01-01','2026-12-04')]
 todo=[('588120',t,l,h) for t in ('raw','amount','qfq_diagnostic') for l,h in periods]
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
  cross=pool.submit(mod.eastmoney,'588120');parts=list(pool.map(mod.piece,todo));other,meta=cross.result()
 raw,am,qq=(mod.roll([p for (_,k,_,_),p,z in parts if k==t],t) for t in ('raw','amount','qfq_diagnostic'))
 dates=sorted(raw)
 assert len(dates)>=700 and dates[0]=='2023-09-15' and dates[-1]=='2026-12-04' and set(dates)==set(am)==set(qq)
 assert all(am[d][-1]>0 for d in dates)
 f=a.out/'588120-raw.csv'
 with f.open('w',newline='') as w:
  c=csv.writer(w);c.writerow(['date','open','high','low','close','volume','amount','qfq_close_diagnostic'])
  for d in dates:c.writerow([d,*raw[d][:5],am[d][-1],qq[d][3]])
 overlap=set(dates)&other.keys()
 ma=lambda d:max(abs(raw[d][i]-float(other[d][j])) for i,j in ((0,1),(1,3),(2,4),(3,2)))
 (a.out/'fresh_provenance.json').write_text(json.dumps(dict(symbol='588120',sha256=hashlib.sha256(f.read_bytes()).hexdigest(),rows=len(dates),first=dates[0],last=dates[-1],cross_overlap=len(overlap),cross_max_abs=max(map(ma,overlap),default=None),requests=[m for _,_,m in parts],other_request=meta),indent=2)+'\n')
 print('verified',len(dates),len(overlap), dates[0],dates[-1])
if __name__=='__main__':main()
