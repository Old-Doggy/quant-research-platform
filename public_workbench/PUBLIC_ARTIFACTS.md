# 公开产物清单与数据权利 / Public artifact and data-rights record

版本：2026-11-02。此文件与 `PUBLIC_MANIFEST.json` 一起描述本次独立公开包。Manifest 中的 SHA-256 是导出后文件的精确校验值；本文件说明来源和授权边界，不能替代上游许可证或项目所有者的授权决定。

Version: 2026-11-02. This record is shipped with `PUBLIC_MANIFEST.json` in the standalone public package. The manifest contains exact SHA-256 checksums for the exported bytes; this document records provenance and licensing boundaries, and does not replace an upstream license or the owner's licensing decision.

## 数据权利 / Data rights

| 内容 | 中文说明 | English |
| --- | --- | --- |
| 默认行情 | 运行时由程序生成的虚拟标的、价格、成交量和演示基本面；不含真实证券行情。 | Synthetic symbols, prices, volume and demo fundamentals generated at runtime; no real securities data is bundled. |
| 上传数据 | 只读取用户主动上传的文件内容；会丢弃未知字段和元信息，不自动归档。 | Only user-uploaded file content is read; unknown fields and metadata are dropped, and files are not automatically archived. |
| 数据责任 | 上传者必须自行确认使用权、再分发权和适用的数据服务条款。 | The uploader must confirm rights to use and redistribute the data and comply with applicable data-service terms. |
| 私有材料 | 不导出本地行情目录、真实基本面、账户、资金、凭证、私有策略核心、历史私有回测结果或 QMT/券商连接。 | Local market catalogs, real fundamentals, account or capital material, credentials, private strategy cores, private historical results and QMT/broker connections are excluded. |

## 授权状态 / License status

项目代码、文档、测试和配置的项目许可证由所有者另行决定。当前公开包不附带项目根目录 `LICENSE`，因此“能够下载”不等于“已授予开源再分发权”。

The owner has not selected a project license for the application code, documentation, tests or configuration. This package does not include a project `LICENSE`; download access must not be read as an open-source redistribution grant.

第三方图表资源为 Lightweight Charts 4.2.0，许可证为 Apache-2.0。对应的完整许可证文本、NOTICE、来源版本和 SHA-256 均随包位于 `portfolio_app/chart_assets/`；页面保留 TradingView attribution。Apache-2.0 只覆盖该第三方资源及其上游声明。

The vendored chart runtime is Lightweight Charts 4.2.0 under Apache-2.0. Its full license text, NOTICE, source version and SHA-256 are included under `portfolio_app/chart_assets/`, and the page retains TradingView attribution. Apache-2.0 applies to that third-party resource and its upstream notices only.

Python dependencies are declared by version in `requirements.txt`; they are installed from their upstream package indexes and are not copied into this package. Their individual licenses remain governed by their respective distributions.

## 文件逐项记录 / Per-file record

下表覆盖 `PUBLIC_MANIFEST.json` 中的每个导出文件。`project-owned / license pending` 表示该文件属于本项目公开包范围，但项目所有者尚未选择项目许可证；它不表示第三方资源可以按该状态重新授权。

The table covers every file in `PUBLIC_MANIFEST.json`. `project-owned / license pending` means the file is part of this project's public package while the owner has not selected a project license; it does not relicense third-party resources.

| 导出路径 / Exported path | 来源与用途 / Provenance and purpose | 授权 / License |
| --- | --- | --- |
| `streamlit_app.py` | 公开应用启动入口 / public app entrypoint | project-owned / license pending |
| `public_workbench/__init__.py` | 公开包元信息 / package metadata | project-owned / license pending |
| `public_workbench/app.py` | 三个公开工作区和上传边界 / public workspaces and upload boundary | project-owned / license pending |
| `public_workbench/data.py` | 合成数据、上传内容验证和字段投影 / synthetic data and upload validation | project-owned / license pending |
| `public_workbench/strategies.py` | 公开策略模板适配层 / public strategy-template adapter | project-owned / license pending |
| `public_workbench/factors.py` | 公开因子诊断适配层 / public factor-diagnostic adapter | project-owned / license pending |
| `public_workbench/chart.py` | K 线和周期聚合适配层 / chart and period adapter | project-owned / license pending |
| `public_workbench/sample_data/README.md` | 合成样本说明 / synthetic sample record | project-owned / license pending |
| `README.md` | 中英文运行、限制和数据权利说明 / bilingual run, limits and data-rights guide | project-owned / license pending |
| `PUBLIC_ARTIFACTS.md` | 本清单 / this provenance record | project-owned / license pending |
| `tests/test_public_runtime.py` | 公开包运行、安全和口径测试 / public runtime, safety and methodology tests | project-owned / license pending |
| `pytest.ini` | 公开测试配置 / public test configuration | project-owned / license pending |
| `.gitignore` | 导出包忽略规则 / exported-package ignore rules | project-owned / license pending |
| `.gitattributes` | 导出包文本属性 / exported-package text attributes | project-owned / license pending |
| `requirements.txt` | 版本化依赖声明，不是依赖源码 / pinned dependency declarations, not vendored dependency source | project-owned declaration; upstream package licenses apply |
| `requirements-dev.txt` | 测试依赖声明 / test dependency declarations | project-owned declaration; upstream package licenses apply |
| `portfolio_app/__init__.py` | 复用的无状态包入口 / reused stateless package entrypoint | project-owned / license pending |
| `portfolio_app/research_charts.py` | 交互研究图表 / interactive research charts | project-owned / license pending |
| `portfolio_app/research_help.py` | 简洁说明入口 / methodology dialog links | project-owned / license pending |
| `portfolio_app/workbench_theme.py` | 冷色主题 / cool research theme | project-owned / license pending |
| `portfolio_app/workbench_theme.css` | 终端布局与响应式样式 / terminal and responsive styles | project-owned / license pending |
| `.streamlit/config.toml` | Streamlit 主题配置 / theme configuration | project-owned / license pending |
| `portfolio_app/strategies.py` | 已验收公开模板定义和信号计算 / verified template definitions and signals | project-owned / license pending |
| `portfolio_app/indicator_math.py` | 指标数学函数 / indicator mathematics | project-owned / license pending |
| `portfolio_app/indicators.py` | 指标注册表和计算 / indicator registry and calculations | project-owned / license pending |
| `portfolio_app/backtest.py` | 离线回测和公开事件投影所需计算 / offline backtest calculations | project-owned / license pending |
| `portfolio_app/contracts.py` | 计算契约和数据结构 / computation contracts and data structures | project-owned / license pending |
| `portfolio_app/chart_payload.py` | 有界 K 线、指标和事件 payload / bounded chart, indicator and event payload | project-owned / license pending |
| `portfolio_app/chart_bridge.py` | 离线图表 HTML 桥接 / offline chart HTML bridge | project-owned / license pending |
| `portfolio_app/market_periods.py` | 日、周、月周期聚合 / daily, weekly and monthly aggregation | project-owned / license pending |
| `portfolio_app/factor_contracts.py` | 因子和标签契约 / factor and label contracts | project-owned / license pending |
| `portfolio_app/factor_compute.py` | 基础因子计算 / basic factor calculations | project-owned / license pending |
| `portfolio_app/factor_labels.py` | 按标的构造未来标签 / per-symbol forward labels | project-owned / license pending |
| `portfolio_app/factor_analysis.py` | 横截面 IC 计算 / cross-sectional IC calculations | project-owned / license pending |
| `portfolio_app/factor_group_analysis.py` | 分位数组和描述性分组 / quantile groups and descriptive grouping | project-owned / license pending |
| `portfolio_app/chart_assets/lightweight-charts.standalone.production.js` | Lightweight Charts 4.2.0 离线运行时 / Lightweight Charts 4.2.0 offline runtime | Apache-2.0; see adjacent files |
| `portfolio_app/chart_assets/workbench.js` | 本项目图表交互桥接 / project chart interaction bridge | project-owned / license pending |
| `portfolio_app/chart_assets/workbench.css` | 本项目图表样式 / project chart styling | project-owned / license pending |
| `portfolio_app/chart_assets/LICENSE.txt` | Lightweight Charts 上游许可证全文 / full upstream license | Apache-2.0 text |
| `portfolio_app/chart_assets/NOTICE.txt` | TradingView、fancy-canvas、tslib attribution / upstream notices | upstream notices; see file |
| `portfolio_app/chart_assets/METADATA.json` | 版本、来源和运行时 SHA-256 / version, source and runtime checksum | metadata; upstream license applies |
| `PUBLIC_MANIFEST.json` | 导出后校验和与静态扫描结果 / post-export checksums and scan result | generated record; no project license grant |

## 复核方法 / Review method

导出器使用固定白名单，复制前扫描 import graph、私有 loader、绝对本地路径、凭证模式和文件大小；复制后 `PUBLIC_MANIFEST.json` 记录每个文件 SHA-256。旧版 `tools/export_portfolio.py` 的导出入口和旧公开目录不属于本包，不能混称为本次产物。

The exporter uses a fixed allowlist and scans imports, private loaders, absolute local paths, credential patterns and file sizes before copying. `PUBLIC_MANIFEST.json` records a SHA-256 for every copied file. The legacy `tools/export_portfolio.py` entrypoint and older public directories are outside this package and must not be conflated with this artifact.
