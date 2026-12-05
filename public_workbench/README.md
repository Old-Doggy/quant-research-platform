# 量化研究工作台 · 公开演示

- 提供个股 K 线、日/周/月切换、技术指标、三个公开模板回测与基础因子诊断。
- 默认数据为固定随机种子生成的 6 个虚拟标的，不含真实证券行情、私有策略或历史绩效。
- 复用本地研究版已验收的图表与计算模块，公共包只包含明确列出的依赖文件。

## 本地运行

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade "pip>=26.2"
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

- 浏览器打开终端显示的本地地址，默认端口为 8501。
- 可上传 CSV、Excel 或 Parquet，最多 10 MiB、20,000 行、100 个标的。
- 必填字段：`trade_date`、`symbol`、`open`、`high`、`low`、`close`。
- 可选字段：`vol`、`amount`、`roe`、`pb`。标的代码仅允许字母、数字、下划线、点和连字符。
- 未识别字段与元信息会在计算前剔除；不接受本地路径或网络地址。
- 上传数据由当前进程处理，不自动保存归档；自行确认上传数据的使用权利。

## 公开产物、数据权利与授权边界

- [PUBLIC_ARTIFACTS.md](PUBLIC_ARTIFACTS.md) 逐项说明本包文件的来源、用途、授权状态和第三方资源。
- 本包不附带真实行情、公司基本面、账户数据、历史私有回测结果或本地数据目录；默认行情在运行时生成。
- 上传文件的使用权、再分发权和合规责任由上传者确认；本程序不会替上传者判断数据是否可公开。
- 项目自身许可证尚未由所有者选择，因此本包的项目代码没有通过 README 自动授予开源许可。
- Lightweight Charts 4.2.0 的 Apache-2.0 文本、NOTICE 和来源元数据随包保留；它们只适用于对应第三方资源。

## 研究口径与限制

- 回测提供次日开盘/收盘离线假设，显示成本、滑点、基准、回撤和买卖原因；不代表真实成交。
- 质量动量需要 ROE、PB。合成演示的基本面也是虚构值；上传缺失时不补造。
- 因子以每个交易日的横截面 Rank IC 为诊断，至少需要 3 个有效标的；预热与不完整尾部保留缺失。
- 多日未来收益存在重叠；分组未来收益均值不等于可交易净值，也不提供显著性结论。
- 这是安全演示范围。完整本地研究版的作品档案、私有研究与数据目录不包含在内。

## 校验与许可证

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade "pip>=26.2"
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
```

- `PUBLIC_MANIFEST.json` 记录导出文件的 SHA-256 和静态扫描结果。
- 图表依赖为 Lightweight Charts 4.2.0，保留其许可证、NOTICE、来源元信息和页面署名。
- 项目自身许可证由所有者另行决定；本文件不授予新的开源许可。
- 独立环境安装、完整桌面/移动验收与最终发布仍按后续计划执行。

---

# Public Research Workbench

- Explore candlesticks, daily/weekly/monthly bars, technical indicators, three public strategy templates and basic factor diagnostics.
- Default prices, volumes and fundamentals are synthetic, generated for six fictional symbols. They do not demonstrate investment performance.
- The package reuses the verified local calculation and chart modules through an explicit file allowlist.

## Run locally

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade "pip>=26.2"
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

- Open the local URL printed by Streamlit (port 8501 by default).
- Upload CSV, Excel or Parquet content, up to 10 MiB, 20,000 rows and 100 symbols. Paths and URLs are rejected.
- Required columns: `trade_date`, `symbol`, `open`, `high`, `low`, `close`.
- Optional columns: `vol`, `amount`, `roe`, `pb`. Unknown columns and metadata are discarded.
- Uploaded data is processed by the current application process without automatic archival. Verify your rights to use it.

## Public artifacts, data rights and licensing boundary

- [PUBLIC_ARTIFACTS.md](PUBLIC_ARTIFACTS.md) lists every exported path, its source category, purpose, license status and third-party attribution.
- The package contains no real market data, company fundamentals, account data, historical private backtest results or local data catalog. Default prices are generated at runtime.
- The uploader is responsible for the right to use and redistribute uploaded files. The application does not decide whether a dataset is publishable.
- The owner has not selected a license for the project code, so this README does not grant an open-source license to that code.
- The Apache-2.0 license text, NOTICE and source metadata for Lightweight Charts 4.2.0 are included and apply only to that third-party asset.

## Research limits

- Backtests use next-session open/close assumptions with explicit costs and slippage; simulated events are not actual fills.
- Quality momentum requires ROE and PB. Missing uploaded fundamentals are never invented.
- Rank IC is computed across symbols on each date, requiring at least three valid symbols. Warm-up and incomplete tails remain missing.
- Forward returns may overlap. Group averages are descriptive and are not tradable portfolio NAV or significance claims.
- Private strategies, historical results, local data catalogs and the full research archive are excluded.

## Verification and licensing

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
```

- `PUBLIC_MANIFEST.json` records file checksums and static preflight results.
- Lightweight Charts 4.2.0 retains its license, notices, source metadata and visible attribution.
- The owner has not yet selected a license for the project itself. This document grants no additional license.
- Clean installation, full browser acceptance and any publication remain separate later milestones.
