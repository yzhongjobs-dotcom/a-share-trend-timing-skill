# 第 6 轮独立机制检验
[结论](ITERATION06_REPORT.md)｜[共用验收协议](ITERATION06_SHARED_GATE.md)｜[聚合结果](results/iteration06_summary.csv)。深回踩与无回踩加速都是研究档案，不进入现行 V4，不下单。

从包含既有初版及实验 04、05 的公开仓库根目录执行（Python 3.10+、标准库）：

```sh
python fetch_data.py
python experiments/iteration-04/fetch_transfer04.py --out private-data/iteration-04
python experiments/iteration-06/fetch_fresh.py --out private-data/iteration-06
PYTHONPATH=experiments/iteration-06 python -m unittest discover -s experiments/iteration-06/tests -v
python experiments/iteration-06/iteration06.py --data private-data --transfer private-data/iteration-04 --fresh private-data/iteration-06 --out private-data/iteration-06/reproduced
```

其他目录位置可分别设置 ASTAR_V4、ASTAR_ITER04、ASTAR_ITER05。脚本核验冻结协议和两套前序代码的哈希；原始行情应自行申请/下载并留在 private-data，不随公开诊断发布。公共仓库精确逐日净值、实盘订单和任何登录信息均不应发布。
