# Quant Research Workbench

The current public positioning is Python data analysis and research engineering, with finance as the example domain. The root `README.md` is the authoritative GitHub-facing introduction; the root `DEPLOYMENT.md` records publication boundaries. This application note describes the original local workbench.

For a standalone public copy, upload the synthetic single-symbol or multi-symbol CSV under `sample_data/`. The portfolio-facing research pages use the reviewed redacted-result layer under `public_evidence/` by default. Raw private audit directories are available only in an explicitly opted-in local research mode and must not be exported or deployed.

This is the portfolio-facing research application for the quant project. It provides:

- local A-share daily-bar browsing from `data/daily_qfq_merged`, `daily_hfq_merged`, or `daily_raw_merged`;
- transparent trend, mean-reversion, and quality-momentum signals;
- next-day execution backtests with transaction costs;
- equal-weight multi-symbol portfolio backtests and per-symbol comparisons;
- CSV, Excel, and Parquet import for personal analysis;
- a packaged lightweight CSV demo dataset for a clean first run;
- interactive price, signal, and equity-curve charts.

## Quick start

From the repository root, install the portfolio-only dependencies:

```powershell
python -m pip install -r requirements-portfolio.txt
```

Start the application:

```powershell
python -m streamlit run portfolio_app/app.py
```

Then open the local Streamlit address shown in the terminal. The default data directory is `data`. If the full repository data directory is unavailable, use the `Quant Dashboard` or `数据分析` page's upload control with `portfolio_app/sample_data/quant_demo_daily.csv`.

## What to show in a portfolio demo

1. `个人作品集`: research scope, model status, and the evidence disclaimer.
2. `Quant Dashboard`: local daily bars, signals, next-day execution backtests, transaction costs, and equal-weight portfolio comparison.
3. `数据分析`: summary statistics, per-symbol return and risk statistics, and data-quality checks for local or uploaded files.
4. `模型比较`: a consistent model 1–7 comparison while preserving asset scope and validation status.
5. `研究项目`: research questions, completed work, limitations, evidence layers, and representative artifact downloads.

The small sample file is intentionally only for demonstrating the application workflow. It is not a claim about a real security or a production research result.

The app is a research and portfolio demonstration tool. It does not place live orders.

The research-project cards read aggregate redacted summaries. They are evidence snapshots, not live performance claims; each card keeps the source period, validation status, and known limitations visible without exposing private paths.

The portfolio mode aligns symbols by trading date, generates each symbol's signal independently, averages returns across active positions, and charges the configured transaction cost against average portfolio turnover. It is intentionally transparent and should be extended with universe-level selection, sector constraints, and capacity modeling before being used for broader research conclusions.

## Evidence and scope

Research cards read the reviewed redacted-result layer. They are evidence snapshots, not live performance claims. Formal audits, selection-validation summaries, latest local backtests, and runtime state are shown as separate evidence layers and must not be mixed.

The application is isolated from the existing `trading_core`, `capital_system`, QMT, and live-execution paths. The interactive backtest is for exploration and presentation; the model-specific formal audit artifacts remain the authoritative research records.

For the public-facing file list and hosted-deployment boundary, see `portfolio_app/DEPLOYMENT.md`.
