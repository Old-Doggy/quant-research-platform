# 前后端数据链复核

只读复核确认了三种可复现的差异。显式演示请求可落到本地行情，成交叠加可跨数据集或价格口径，已登记的归档 JSON 字节发生变化后仍可被接口读取。看盘页面还会给自动识别的本地标的默认附带演示日期，并把查询截至日期当作数据更新日期显示。

| 步骤 | 目标及文件 | 验收 | 回滚 |
| --- | --- | --- | --- |
| 1 | 记录问题和验证顺序，本文 | `git diff --cached --check` | 回退本文提交 |
| 2 | 约束行情来源与成交口径，`api/routers/watch.py` | `pytest tests/test_watch_api.py -q` 和隔离来源探针 | 回退接口提交 |
| 3 | 统一页面和壳层的看盘参数，分开实际交易日与查询截至，`Watch.tsx`、`market.ts`、`router.tsx` | `npm run lint -- --deny-warnings`、`npm run build` 和浏览器探针 | 回退看盘页面提交 |
| 4 | 读取结果前核对归档 JSON 登记值，`api/services/run_store.py` | `pytest tests/test_run_store.py tests/test_api_runs.py -q` 和隔离损坏文件探针 | 回退归档读取提交 |
| 5 | 核对源日线、日周月聚合和成交截止 | 临时探针比较原始 parquet 与 `/api/watch` | 无仓库改动 |
| 6 | 核对导入预览、登记、激活和历史版本 | `pytest tests/test_data_import_api.py tests/test_data_api.py -q` 及浏览器导入用例 | 无仓库改动 |
| 7 | 核对归档清单、运行详情、序列及报告图 | 只读探针对账及 `pytest tests/test_report_html.py -q` | 无仓库改动 |
| 8 | 验收合成样本、真实归档和可用 Python 套件 | `run_checks.ps1 -Fixture`、`run_checks.ps1`、`pytest tests -q` | 测试数据在系统临时目录 |
| 9 | 记录结果与旧前复权快照的重算边界 | 对照门禁日志、归档哈希和工作区状态 | 回退验收文档提交 |
