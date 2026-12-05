# Quant Research Workbench — Architecture / 系统结构

## 中文概览

工作台采用“数据上下文 → 研究服务 → 结果视图 → 作品展示”的分层结构。Streamlit 负责本地交互和页面路由；研究计算使用离线、显式提交的研究模拟。页面不会因为改变图表范围或修改草案参数而偷偷运行研究。

```mermaid
flowchart LR
    A[数据来源<br/>合成数据 / 文件导入 / 本地历史行情] --> B[数据中心与质量检查]
    B --> C[研究上下文<br/>dataset · as-of · 周期 · 价格口径]
    C --> D[研究服务]
    D --> D1[看盘与指标]
    D --> D2[因子诊断]
    D --> D3[策略离线回测]
    D --> D4[组合账本与风险]
    D --> D5[实验比较]
    D1 --> E[结果状态与归档]
    D2 --> E
    D3 --> E
    D4 --> E
    D5 --> E
    E --> F[本地研究页]
    E --> G[脱敏作品页]
```

## 分层职责

### 1. 数据来源与数据中心

`portfolio_app/data.py`、数据中心服务和数据目录负责读取允许的数据来源、标准化字段、生成质量报告并记录数据集身份。研究上下文保留数据集、截止日期、日期范围、价格口径和 K 线周期，使页面能够解释结果使用的输入。

支持的主要入口包括：

- 合成示例数据：用于公开演示和无数据环境的本地试运行；
- 用户导入数据：CSV、Excel 和 Parquet；
- 本地历史行情：只在本地模式使用；
- 公开研究摘要：作品页使用的脱敏聚合结果。

数据导入成功不等于数据已经适合研究。重复键、缺失必需字段、OHLC 异常、时间可用性和价格口径仍需要在质量报告中确认。

### 2. 研究上下文与路由

`portfolio_app/research_context.py` 定义可序列化的上下文契约；`workspace_router.py` 和 `workspace_navigation.py` 管理看盘、因子、策略、组合、数据、实验和作品七个工作区。上下文不携带可执行对象、账户信息或私有运行路径。

每个研究上下文至少表达：

- 数据集身份；
- 工作区；
- as-of 截止日期；
- 标的或标的集合；
- 日、周、月周期；
- 价格和数据来源口径；
- 研究披露模式。

### 3. 研究服务与执行边界

看盘服务负责行情序列、技术指标和事件展示；因子服务负责标签、IC、分组、换手和稳定性诊断；策略服务负责显式提交的离线回测、信号、订单、成交和成本；组合服务负责现金、持仓、贡献、风险和拒单；实验服务负责保存运行摘要并核对多次运行的可比性。

研究运行具有明确的状态生命周期：草案、排队、计算、结果、过期和失败恢复。状态栏反映当前工作区的研究状态，旧结果不能被当前已改变的草案继续使用。执行口径是历史离线研究模拟，不连接 QMT、xtquant、券商账户或实盘。

### 4. 结果与归档

结果视图按照“摘要 → 详情 → 限制 → 归档”组织。策略和组合结果保留成本与执行假设；因子结果保留标签和统计限制；实验页在数据、期间、成本、引擎或执行规则不一致时禁止直接排名。公开作品页只读取经过登记的脱敏聚合结果，不把私有原始运行文件转换成下载入口。

### 5. 图表层

看盘图表使用仓库内的 Lightweight Charts 资源。Python 侧生成经过边界校验的图表 payload，前端负责 K 线、成交量、指标、事件和范围交互。可见 K 线数量受到数据长度、最小可读密度和最大范围共同限制；周 K、月 K 的聚合含义和不完整周期在页面中说明。

### 6. 作品展示与公开边界

`showcase.py`、项目 dossier 和证据视图将研究项目映射为公开展示合同。合同保留研究问题、已完成工作、验证状态、限制和允许的摘要文件；不包含精确参数、原始路径、账户、持仓、模型权重或完整运行 payload。

当前完整工作区和独立公开包是两个边界。公开包应从白名单目录重新导出，并在发布前扫描路径、凭证、私有依赖、数据权利和第三方许可证。当前项目不把工作区直接当作公开仓库，也不自动作出许可证或部署决定。

## 当前范围与后续方向

当前范围是本地离线研究、合成数据演示、用户文件导入、历史摘要展示和可复核的研究交互。实时行情、QMT、券商账户、实盘下单、分钟/Tick 高频回测、机器学习训练服务、在线并发和生产部署不属于当前工作台的能力声明。

## English overview

The workbench follows a layered flow: **data context → research services → result views → portfolio showcase**. Streamlit provides local interaction and workspace routing. Research calculations are explicit offline simulations. Changing a chart range or editing a draft does not silently start a research run.

```mermaid
flowchart LR
    A[Data sources<br/>synthetic / imported / local history] --> B[Data center and quality checks]
    B --> C[Research context<br/>dataset · as-of · period · price basis]
    C --> D[Research services]
    D --> D1[Charts and indicators]
    D --> D2[Factor diagnostics]
    D --> D3[Offline strategy backtest]
    D --> D4[Portfolio ledger and risk]
    D --> D5[Experiment comparison]
    D1 --> E[Run state and archive]
    D2 --> E
    D3 --> E
    D4 --> E
    D5 --> E
    E --> F[Local research views]
    E --> G[Redacted showcase]
```

### Responsibilities by layer

- **Data sources and data center** normalize approved inputs, produce quality reports, and retain dataset identity. Supported sources are synthetic demo data, user CSV/Excel/Parquet imports, local historical data, and curated public summaries.
- **Research context and routing** keep dataset, as-of date, symbol scope, bar period, price basis, and disclosure mode explicit across the seven workspaces.
- **Research services** provide charting, factor diagnostics, offline strategy simulation, portfolio accounting, risk views, and comparability checks for experiments.
- **Results and archives** preserve costs, execution assumptions, limitations, and run identity. Mismatched experiments cannot be ranked directly.
- **Charting** uses local Lightweight Charts assets with bounded visible ranges, synchronized indicators, event details, and explicit period aggregation notes.
- **Showcase and disclosure** expose only registered redacted summaries and project descriptions. Exact parameters, raw data, account information, positions, weights, and unreviewed runtime payloads remain private.

The current scope is local offline research, synthetic demonstration data, user file import, curated historical summaries, and reviewable research interaction. Live quotes, QMT, broker accounts, order submission, minute/Tick backtesting, hosted training, online concurrency, and production deployment are outside the current capability claim.
