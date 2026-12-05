# 脱敏研究结果契约 / Redacted Research Result Contract

## 中文说明

这份契约定义私人量化研究如何进入作品展示层。适配器可以在私人环境中读取真实研究产物，但公开页面只能接收经过筛选的聚合结果。

允许字段：

- 模型标识与公开名称；
- 研究类别和资产范围；
- 验证状态：`validated`、`validated_with_limitations`、`review_required`、`runtime_only`；
- 证据层名称，例如 `selection_validation`、`latest_local_backtest`、`runtime_state`；
- 研究区间或“未披露区间”说明；
- 年化收益、夏普比率、最大回撤等聚合指标；
- 成本口径；
- 已知限制；
- 固定的来源标签：`curated research summary`。

禁止字段：

- 精确策略参数、特征阈值、模型权重和训练配置；
- 标的级持仓、目标仓位、订单明细和账户信息；
- 原始行情、原始训练数据、完整审计目录和运行日志；
- 私人目录、绝对路径、券商、QMT、令牌或凭证；
- 将 `runtime_state` 当作历史收益或实盘状态的字段。

模型 2 和模型 6 的 `review_required` 必须保留。模型 7 必须把选择验证、最新本地回测和运行状态分成三层；运行状态没有收益指标时，展示层也必须保留为空。

当前实现见 `portfolio_app/redacted_results.py`。它只读取 `public_evidence/` 下的人工筛选摘要，并在返回页面前重新按白名单构造结果表。

## English Summary

This contract defines how private quantitative research can be represented in a portfolio interface. An adapter may read real research artifacts in a private workspace, but the presentation layer receives aggregate, reviewed results only.

Allowed fields:

- model identifier and public display name;
- research category and asset scope;
- validation status: `validated`, `validated_with_limitations`, `review_required`, or `runtime_only`;
- evidence-layer name, such as `selection_validation`, `latest_local_backtest`, or `runtime_state`;
- research period, or an explicit statement that the period was not disclosed;
- aggregate metrics such as annualized return, Sharpe ratio, and maximum drawdown;
- cost assumption;
- known limitations;
- the fixed source label `curated research summary`.

Forbidden fields:

- exact strategy parameters, feature thresholds, model weights, and training configuration;
- security-level holdings, target positions, order details, and account information;
- raw market data, raw training data, complete audit directories, and runtime logs;
- private directories, absolute paths, broker, QMT, tokens, or credentials;
- fields that present `runtime_state` as historical performance or live status.

The `review_required` status for models 2 and 6 must remain visible. Model 7 must keep selection validation, latest local backtest, and runtime state as separate evidence layers. If runtime state has no performance metrics, the presentation layer must keep those metrics blank.

The implementation is in `portfolio_app/redacted_results.py`. It reads only manually reviewed summaries under `public_evidence/` and reconstructs the output using an explicit allowlist before the result reaches the UI.
