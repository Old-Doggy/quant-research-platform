<h1 align="center">量化研究与可视化平台</h1>

<p align="center">面向 A 股的研究工作台 · 本地单用户 · 当前版本 <strong>1.1.3</strong></p>

<p align="center"><a href="https://github.com/Old-Doggy/quant-research-platform/actions/workflows/ci.yml"><img src="https://github.com/Old-Doggy/quant-research-platform/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a></p>

<p align="center"><img src="docs/images/workbench-result.png" alt="组合结果页：净值与回撤、账户对账与逐日账本" width="920"></p>

　　面向 A 股的研究工作台：从行情与因子出发，完成策略回测、组合构建与结果核查，并导出一份可离线打开的完整报告。后端 FastAPI，前端 React + Plotly，本地单用户运行。

[特性](#特性) · [界面](#界面) · [安装](#安装) · [启动](#启动) · [测试](#测试) · [目录](#目录) · [文档](#文档) · [引用边界](#引用边界)

## 特性

- **一条链路走到底**：数据 → 因子 → 策略 → 组合 → 实验 → 作品，每一步的产物都能回到上一环核对。
- **PIT 复权**：信号只用决策日已知的公告与因子，成交按原始报价，分红送转在除权日入账；不再用"今天的复权因子"回算历史。
- **结果自带完整性标注**：每个运行标明因子基准、价格基准与可用性证明；不满足条件的结论在页面和报告里明确标为不可引用。
- **可核查**：账户对账（现金 + 市值 = 净值）、逐笔成交、逐日成本都可展开；报告导出为单个 HTML，离线可打开。

## 界面

<p align="center"><img src="docs/images/workbench-overview.png" alt="总览：研究线、最近运行与快捷入口" width="920"></p>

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

合成样例无需行情账号。真实运行需要本地行情目录与运行归档，见[使用手册](docs/使用手册.md)。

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

离线门禁使用合成行情、合成作品证据与临时运行目录，并在本机端口 5173 直接运行交付版 Web 构建。运行前请留出该端口。

完整 Python 回归可单独运行：

```powershell
python -m pytest tests -ra
```

Python 3.12 和 3.13 的 CI 都执行离线门禁与完整 Python 回归。曲线测试读取仓库已有的公开聚合曲线，私有产物解析与注册表测试使用独立生成的合成输入。

## 目录

```
api/             FastAPI 路由与服务
portfolio_app/   研究引擎：回测、组合、因子、PIT 复权
web/             React + Plotly 前端与端到端测试
tests/           Python 回归与合成夹具
scripts/         启动、打包、备份、门禁
tools/           数据准备与演示生成
docs/            手册、计算口径与架构说明
```

## 文档

- [使用手册](docs/使用手册.md)：八个工作区的用法与导出方式
- [升级与回滚](docs/升级手册.md)：备份、换包、恢复
- [计算口径](docs/methodology.md)：收益、费用、风险指标的约定
- [架构说明](docs/ARCHITECTURE.md)
- [贡献指南](CONTRIBUTING.md)
- [发布说明](RELEASE-NOTES.md) · [版本记录](CHANGELOG.md)

## 引用边界

1. 仓库内的真实档案是**固定样本**（30 只标的级别），结论不能外推到全市场。
2. PIT 可见性采用**日频近似**（公告日视为可见），不等于逐笔可证明的时点合同。
3. 结果是**离线模拟**：按下一共同观测日成交、10 bp 模型佣金，不含真实冲击成本与容量约束。
4. 服务**无鉴权**，只绑定 `127.0.0.1`，不能直接暴露到公网。
5. 真实行情与运行归档**不进仓库**，需本地数据目录；仓库内提供合成演示用于快速体验。

## 许可

见 [LICENSE](LICENSE)。