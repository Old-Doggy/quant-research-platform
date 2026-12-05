FROM node:24-bookworm-slim AS web-build
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORTFOLIO_MODE=local \
    PORTFOLIO_STATE_DIR=/app/runtime_io/web_state \
    PORTFOLIO_LOCAL_DATA_DIR=/app/data
COPY requirements.txt requirements-portfolio.txt requirements-web.txt ./
RUN python -m pip install --no-cache-dir -r requirements-web.txt
COPY api/ api/
COPY portfolio_app/ portfolio_app/
COPY tools/ tools/
COPY public_evidence/*.csv public_evidence/
COPY --from=web-build /build/dist web/dist
COPY --from=web-build /build/node_modules/plotly.js-dist-min/plotly.min.js web/node_modules/plotly.js-dist-min/plotly.min.js
RUN useradd --system --uid 10001 workbench \
    && mkdir -p /app/runtime_io /app/data /app/.local_state \
    && chown workbench /app/runtime_io
USER workbench
EXPOSE 8600
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8600"]
