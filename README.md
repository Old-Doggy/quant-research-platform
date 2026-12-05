# 量化研究与可视化平台

当前版本 **1.1.3**。FastAPI 与 React 工作台提供行情查看、数据检查、策略回测、因子与组合结果分析及离线报告。首次启动可用内置合成运行。

[![CI](https://github.com/Old-Doggy/quant-research-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Old-Doggy/quant-research-platform/actions/workflows/ci.yml)

[安装](#安装) · [启动](#启动) · [测试](#测试) · [贡献指南](CONTRIBUTING.md)

## 安装

准备 Python 3.12 或 3.13、Node.js 24。以下为 Windows PowerShell 命令，在克隆后的仓库根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-web.txt
Push-Location web
npm ci
npm run build
Pop-Location
```

Linux 和 macOS 下用 `source .venv/bin/activate` 激活环境，在 `web/` 中执行同样的 npm 命令。

## 启动

从仓库根目录生成五条演示运行并启动服务。

```powershell
python tools/seed_demo.py
python -m uvicorn api.main:app --host 127.0.0.1 --port 8620
```

打开 [工作台](http://127.0.0.1:8620/) 或检查 [API 健康状态](http://127.0.0.1:8620/api/health)。Windows 也可以在生成演示后双击 `启动工作台.cmd`。旧版 Streamlit 入口为 `python -m streamlit run streamlit_app.py`。

合成样例无需行情账号。真实运行使用有权限的本地行情与归档。已公开的作品摘要和曲线保留在仓库中。

[使用手册](docs/使用手册.md) · [升级手册](docs/升级手册.md) · [计算口径](docs/methodology.md) · [发布说明](RELEASE-NOTES.md)

## 打包

前端构建完成后运行 `pwsh -NoProfile -File scripts/package_release.ps1 -Zip`。在生成的包目录内执行 `pwsh -NoProfile -File scripts/release_check.ps1` 校验清单和演示。源码仓库的完整发布检查另需本地验收归档。

## 测试

安装 PowerShell 7、pytest、HTTPX 和 Chromium 后运行离线门禁。Ubuntu 上如缺少浏览器系统库，安装 Chromium 时使用 `npx playwright install --with-deps chromium`。

```powershell
python -m pip install pytest httpx
Push-Location web
npx playwright install chromium
Pop-Location
$env:CI = '1'  # 使用 Playwright 安装的 Chromium
pwsh -NoProfile -File scripts/run_checks.ps1 -Fixture
```

CI 使用合成行情、合成作品证据与临时运行目录。PIT 可见性依据日频近似，研究结论适用于各自样本和执行口径。[版本记录](CHANGELOG.md)
