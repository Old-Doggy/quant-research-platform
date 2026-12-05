"""Local showcase entry and explicit publication boundaries."""
from portfolio_app.research_help import help_link
import streamlit as st

from portfolio_app.project_artifact_registry import list_project_artifacts
from portfolio_app.project_dossier_view import render_project_dossiers


def render_showcase_workspace(root, *, language="zh", mode="public"):
    if language not in {"zh", "en"}:
        raise ValueError("language must be 'zh' or 'en'")
    zh = language == "zh"
    if mode != "local":
        st.info("历史作品仅在本地研究入口浏览；当前公开版本提供合成数据演示，不读取历史研究证据。" if zh else
            "Historical projects are available through the local research entry. The current public app provides a synthetic-data demo and does not read historical evidence.")
        return None
    def _explain_16():
        sections = (
            ("本地可浏览", "七个项目的问题、工作说明、历史逐日回测曲线、汇总结果和已登记 CSV。"),
            ("暂不发布", "历史研究摘要的再分发权利和许可证待确认，当前 GitHub 包不包含这些作品证据。"),
            ("保持私有", "策略核心、精确公式和配置、原始行情、逐标的仓位、账户及原始运行文件。作品入口不提供这些文件的下载。"),
            ("曲线口径", "净值读取对应模型与成本情景的逐日回测记录，数据说明中可查看来源；运行状态单独展示。")
        ) if zh else (
            ("Available locally", "Seven projects, work descriptions, historical daily backtest curves, summary results and registered CSV files. Local downloads do not grant publication rights."),
            ("Excluded from publication", "Historical summaries have pending redistribution rights and licensing; the current GitHub package excludes this evidence."),
            ("Kept private", "Strategy cores, exact formulas and configurations, raw market data, security-level positions, accounts and original runtime files. This entry offers no downloads of these files."),
            ("Curve methodology", "Historical daily curves follow the selected model and cost scenario. Source records are listed under About this data; complete audits and training materials are kept separately.")
        )
        for title, text in sections:
            st.markdown(f"**{title}**")
            st.write(text)
    artifacts = [row for i in range(1, 8) for row in list_project_artifacts(root, f"model{i}", language=language)]
    invalid = [row for row in artifacts if row["status"] not in {"verified", "missing"}]
    if invalid:
        st.warning("研究证据与登记版本不一致或不可读取，展示前需复核。为避免读取未经复核的内容，本次暂不展示历史结果。" if zh else
            "Historical evidence: review required before display. Registered content changed, is unreadable or is outside its allowed location. Historical results are temporarily unavailable.")
        for row in invalid:
            st.caption(row["artifact_id"])
        return None
    selected = render_project_dossiers(root, language=language, local_results=True)
    help_link("浏览范围与导出限制" if zh else "Browsing and export boundaries", _explain_16, key='showcase_workspace.py_explain_16')
    return selected
