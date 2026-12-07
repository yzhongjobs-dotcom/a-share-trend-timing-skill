# 第 3 轮研究档案（V4 未升版）

[研究报告](ITERATION03_REPORT.md)｜[事前协议](ITERATION03_PROTOCOL.md)｜[聚合结果](results/iteration03_summary.csv)。新增 510300 与 159915 两只不同指数 ETF 的历史迁移检验；切勿当成实盘或择行业工具。

从冻结 v0.1.0 仓库的根目录复现（Python 3.10+，标准库）：

```sh
python fetch_data.py
python experiments/iteration-03/fetch_transfer.py --out private-data/iteration-03
python -m unittest discover -s experiments/iteration-03/tests -v
python experiments/iteration-03/iteration03.py --data private-data --transfer private-data/iteration-03 --out private-data/iteration-03/reproduced
```

独立下载档案时，用 `ASTAR_V4` 环境变量指定冻结的初版目录。程序逐项校验协议、冻结引擎和行情哈希。两只历史 ETF 的数据须自行从供应商获取，数据及精确逐日持仓、成交不可公开。若某源或接口改变，先核实差异和数据覆盖，再分析，不覆盖或将新结果冒充为这次固定回放。
