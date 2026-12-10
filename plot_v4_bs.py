"""Reproduce the frozen V4 baseline and export its B/S chart and derived trades.
Run from repository root after fetch_data.py. Source quotes stay in private-data.
"""
from pathlib import Path
import csv, json, math
from datetime import date
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as md
from matplotlib.collections import LineCollection, PolyCollection
import backtest as bt

p=Path("private-data")
manifest=bt.verify_data(p)
bars=bt.load(p/"index.csv"); adj=bt.load(p/"etf-adjusted.csv"); raw=bt.load(p/"etf-raw.csv")
exe,missing=bt.align(bars,adj,raw)
r=bt.run(bt.Indicators(bars,exe),next(x for x in bt.RULES if x.name=="v4"),*bt.PERIODS["full"])
m=bt.metrics(r)
expected={"sessions":1400,"completed_trades":17,"fills":35,"return":2.764241399376334,"mdd":-0.19035087719298238,"sharpe":1.1879388417182724}
for k,v in expected.items():
    if not math.isclose(m[k],v,rel_tol=0,abs_tol=1e-7):
        raise RuntimeError(f"Baseline mismatch: {k}: {m[k]} != {v}. Do not publish.")
if len(bars)!=1678 or len(adj)!=1469 or len(raw)!=1469:
    raise RuntimeError("Original source coverage differs")
series=[b for b in adj if bt.START<=b["date"]<=bt.CUTOFF]
lookup={b["date"]:b for b in series}
D=lambda s:md.date2num(date.fromisoformat(s))
base=series[0]["open"]
Y=lambda x:x/base*100
out=Path("results")
fig,ax=plt.subplots(figsize=(18,7.5),layout="constrained")
for up,c in [(True,"#bc3c3c"),(False,"#25865a")]:
    a=[b for b in series if (b["close"]>=b["open"])==up]
    ax.add_collection(LineCollection([[(D(b["date"]),Y(b["low"])),(D(b["date"]),Y(b["high"]))] for b in a],colors=c,linewidths=.5,alpha=.8))
    polys=[]
    for b in a:
        x=D(b["date"]); lo=Y(min(b["open"],b["close"]));hi=max(Y(max(b["open"],b["close"])),lo+.015)
        polys.append([(x-.35,lo),(x+.35,lo),(x+.35,hi),(x-.35,hi)])
    ax.add_collection(PolyCollection(polys,facecolors=c,edgecolors=c,linewidths=.3))
orders=[o for o in r["orders"] if o["turn"]>1e-12]
for t in r["cycles"]:
    ax.axvspan(D(t["entry"]),D(t["exit"]),color="#547bb3",alpha=.10)
    x=(D(t["entry"])+D(t["exit"]))/2
    y=max(Y(b["high"]) for b in series if t["entry"]<=b["date"]<=t["exit"])
    ax.annotate(f"{t['net']:+.1%}",(x,y),xytext=(0,13),textcoords="offset points",ha="center",fontsize=8,color="#263f61")
if orders[-1]["target"]>0:
    ax.axvspan(D(orders[-1]["fill"]),D(bt.CUTOFF),color="#547bb3",alpha=.10)
for target,marker,c,label,offset in [(1,"^","#c92828","B: buy",-14),(0,"v","#167b48","S: sell",14)]:
    a=[o for o in orders if o["target"]==target]
    xs=[D(o["fill"]) for o in a];ys=[Y(lookup[o["fill"]]["open"]) for o in a]
    ax.scatter(xs,ys,marker=marker,c=c,s=55,zorder=5,label=label,edgecolor="white",linewidth=.6)
    for x,y in zip(xs,ys):
        ax.annotate(label[0],(x,y),xytext=(0,offset),textcoords="offset points",ha="center",color=c,fontsize=8,fontweight="bold")
ax.set_xlim(D(bt.START)-8,D(bt.CUTOFF)+8)
ax.set_ylim(min(Y(b["low"]) for b in series)*.90,max(Y(b["high"]) for b in series)*1.16)
ax.xaxis.set_major_locator(md.MonthLocator(interval=3));ax.xaxis.set_major_formatter(md.DateFormatter("%Y-%m"))
ax.tick_params(axis="x",rotation=45);ax.set_ylabel("588000 adjusted price (normalized to 100)")
ax.grid(alpha=.17);ax.legend(loc="upper left")
ax.set_title(f"Frozen V4 | STAR50 signal, 588000 execution | {bt.START} to {bt.CUTOFF}\nNet return {m['return']:+.2%} | Max drawdown {-m['mdd']:.2%} | Sharpe {m['sharpe']:.3f} | 17 closed trades + 1 open")
fig.savefig(out/"v4_bs.png",dpi=140)
plt.close(fig)
with (out/"v4_bs_trades.csv").open("w",newline="",encoding="utf-8") as f:
    w=csv.writer(f);w.writerow(["entry","exit","entry_kind","exit_kind","net_return_pct","sessions","status"])
    for t in r["cycles"]:
        w.writerow([t["entry"],t["exit"],t["entry_kind"],t["exit_kind"],round(100*t["net"],4),t["sessions"],"closed"])
    if orders[-1]["target"]>0:
        o=orders[-1];w.writerow([o["fill"],"",o["why"],"","","","open"])
with (out/"v4_bs_orders.csv").open("w",newline="",encoding="utf-8") as f:
    w=csv.writer(f);w.writerow(["signal_date","execution_date","side","reason","target"])
    for o in orders:
        w.writerow([o["signal"],o["fill"],"B" if o["target"] else "S",o["why"],o["target"]])
(out/"v4_bs_validation.json").write_text(json.dumps({"baseline":expected,"reproduced":{k:m[k] for k in expected},"source_sha256":{k:v["canonical_sha256"] for k,v in manifest["series"].items()},"cutoff":bt.CUTOFF},indent=2)+"\n")
print("Verified frozen baseline; exported chart, trades, orders, provenance hashes.")
