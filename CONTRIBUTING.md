# 贡献指南

从最新 `main` 创建分支，按 README 安装依赖并跑离线门禁。

- 前端依赖变更后，在 `web/` 用 Node.js 24 运行 `npm install --package-lock-only`，一起提交 `package.json` 和 `package-lock.json`。用 `npm ci` 和 `npm run build` 验证干净安装。
- Python 依赖变更后，用干净虚拟环境验证安装。提交前运行 `pwsh -NoProfile -File scripts/run_checks.ps1 -Fixture`。CI 同时检查 Python 3.12 和 3.13。
- 用合成数据复现问题。真实行情、运行归档、券商材料和本机凭据留在本地。

[安装与测试](README.md#安装)
