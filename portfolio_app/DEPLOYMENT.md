# Portfolio Deployment Package

For the current public-package instructions, use the root `DEPLOYMENT.md` and `README.md`. This note preserves the original local deployment outline. The public copy additionally includes reviewed `public_evidence/` summaries and the single-symbol/multi-symbol synthetic files; public evidence is not yet wired into the dynamic model pages. A license and hosted deployment are still pending.

This package is the portfolio-facing research application. It is intentionally separate from the repository's live-trading and capital-management paths.

## Required files

- `portfolio_app/app.py`
- `portfolio_app/data.py`
- `portfolio_app/backtest.py`
- `portfolio_app/strategies.py`
- `portfolio_app/evidence.py`
- `portfolio_app/projects.py`
- `portfolio_app/portfolio_content.md`
- `portfolio_app/sample_data/quant_demo_daily.csv`
- `requirements-portfolio.txt`

## Optional repository evidence

When the full repository is available, the research pages can read historical evidence from:

- `data/output/`
- `模型7/output/latest/`
- the model source directories referenced by the project cards

These files are optional for the basic dashboard demo. The lightweight sample CSV is enough to demonstrate upload, signal generation, backtesting, data analysis, and quality checks.

## Local deployment

From the repository root:

```powershell
python -m pip install -r requirements-portfolio.txt
python -m streamlit run portfolio_app/app.py
```

## Hosted deployment boundary

For a hosted portfolio page, publish the application files, requirements, and sample CSV. Do not publish broker credentials, QMT installations, runtime state, private account snapshots, or the complete local market-data archive. Historical research artifacts should only be included when their paths and contents are intended for public review.

The application does not place live orders. Its interactive backtest is an exploratory presentation tool; model-specific audit outputs remain the authoritative research records.
