# 量化研究与可视化平台

当前版本 **1.1.3**。FastAPI 与 React 工作台提供行情查看、数据检查、策略回测、因子与组合结果分析及离线报告。首次启动可用内置合成运行。

## 安装

准备 Python 3.12 或 3.13、Node.js 24 和 PowerShell 7。从源码安装 Python 依赖并构建前端。

```powershell
python -m pip install -r requirements-web.txt
Push-Location web
npm ci
npm run build
Pop-Location
```

## 启动

Windows 下运行 `pwsh -NoProfile -File scripts/start_workbench.ps1`，或双击 `启动工作台.cmd`。工作台在本机监听，启动脚本会打印访问地址。现有 Streamlit 入口也可用 `python -m streamlit run streamlit_app.py` 启动。

合成样例无需行情账号。真实运行使用有权限的本地行情与归档。已公开的作品摘要和曲线保留在仓库中。

[使用手册](docs/使用手册.md) · [升级手册](docs/升级手册.md) · [计算口径](docs/methodology.md) · [发布说明](RELEASE-NOTES.md)

## 打包

前端构建完成后运行 `pwsh -NoProfile -File scripts/package_release.ps1 -Zip`。在生成的包目录内执行 `pwsh -NoProfile -File scripts/release_check.ps1` 校验清单和演示。源码仓库的完整发布检查另需本地验收归档。

## 测试

安装 pytest、HTTPX 和 Chromium 后运行离线门禁。

```powershell
python -m pip install pytest httpx
Push-Location web
npx playwright install chromium
Pop-Location
pwsh -NoProfile -File scripts/run_checks.ps1 -Fixture
```

CI 使用合成行情、合成作品证据与临时运行目录。PIT 可见性依据日频近似，研究结论适用于各自样本和执行口径。[版本记录](CHANGELOG.md)
