# Quant Research Portfolio

## Positioning

I build reproducible quantitative research workflows that connect market data, signal design, portfolio construction, backtesting, risk controls, and execution timing.

## Selected Projects

### Model 7: Multi-pool portfolio construction

Combined several stock pools, applied top-k selection, single-name and industry exposure caps, and modeled next-open execution. The validated small-capital profile recorded 30.33% annualized return, 1.79 Sharpe, and -8.97% maximum drawdown in the project documentation.

### Model 2: Dividend, quality, and low-volatility defense

Compared dividend, profitability, valuation, and low-volatility factors. Preserved a defensive baseline after testing trend and momentum additions, with emphasis on turnover, drawdown, and robustness.

### Model 1: Machine-learning stock selection

Built a feature-to-ranking workflow with rolling out-of-sample validation, parameter stability checks, and fixed-platform candidate ranking. The research artifacts separate exploratory results from production-selectable candidates.

### Model 3: ETF trend allocation

Studied ETF momentum and trend states for cross-asset allocation, with portfolio-level risk and execution timing treated as part of the strategy rather than as an afterthought.

### Model 5: Earnings-event research

Built an earnings-event workflow around information availability, price confirmation, and conservative T+1 execution. The design explicitly controls announcement-timing leakage.

### Model 4: Convertible-bond timing and execution audit

Separated convertible-bond timing from stock strategies, then connected signal generation, execution windows, trading constraints, and order-semantic audit artifacts.

### Model 6: Low-volatility portfolio screening

Ran ablation experiments and stock-pool validation around low-volatility and quality signals, while keeping research candidates separate from production-enabled models.

### Quant Research Workbench

Developed an interactive Streamlit application for local daily-bar browsing, strategy signals, next-day backtests, transaction costs, equal-weight multi-stock portfolio comparison, equity curves, and personal CSV, Excel, or Parquet imports.

## Resume Version

Developed a Python-based quantitative research platform integrating local market-data ingestion, interpretable trend/mean-reversion/quality-momentum signals, next-day execution backtesting, transaction-cost modeling, interactive Plotly visualizations, and portfolio-facing documentation; separately organized machine-learning, factor, ETF allocation, event-driven, and multi-pool portfolio research into reproducible project artifacts.

The portfolio interface exposes historical audit evidence with explicit validation status, sample period, cost stress, walk-forward metrics, and known limitations, including negative research outcomes that were not promoted to production.
