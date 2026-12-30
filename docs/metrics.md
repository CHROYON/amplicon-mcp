# 数值口径

某位点碱基频率 = `count / depth × 100%`。

- `count` 是覆盖该参考坐标的 read 中、在该对齐点测得该碱基的条数。
- `depth = A+C+G+T+N`；`del` / `ins` 单独统计，不进碱基分母。
- 图中 `0.1%` 背景线是 `depth≈1000` 时 1 read 的量级提示，**不是统计判定线**。

该口径同时写进 tool description，因此不桥接 Prompts 的客户端（如 DSH）也能看到。
