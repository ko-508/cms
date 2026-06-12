"""Content Gap 管理画面。未カバークエリの確認と queue.csv への追加。"""
from __future__ import annotations

import streamlit as st

from cms.lib.data_loader import (
    load_content_gap,
    load_content_gap_candidates,
    load_queue_csv,
    save_queue_csv,
)
from cms.lib.github_client import GitHubClient

_QUEUE_FIELDS = ["tool", "status_code", "official_meaning", "causes", "solutions"]


def render(client: GitHubClient) -> None:
    st.title("Content Gap 管理")
    st.caption("query_coverage_analyzer.py の結果をもとに、記事化すべきクエリを管理します。")

    gap  = load_content_gap(client)
    cgc  = load_content_gap_candidates(client)
    q_rows, q_sha = load_queue_csv(client)

    # ── サマリー ──────────────────────────────────────────────────
    summary = gap.get("summary", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("総クエリ数",   summary.get("total_queries", 0))
    c2.metric("Covered",     summary.get("covered", 0))
    c3.metric("Partial",     summary.get("partial", 0))
    c4.metric("Uncovered",   summary.get("uncovered", 0))

    cov_rate = summary.get("coverage_rate", 0.0)
    st.progress(min(cov_rate, 1.0), text=f"Coverage Rate: {cov_rate:.1%}")

    st.divider()

    # ── タブ: 候補一覧 / Uncovered / Partial ─────────────────────
    tab_cand, tab_unc, tab_par = st.tabs(["記事化候補", "Uncovered クエリ", "Partial クエリ"])

    with tab_cand:
        _render_candidates(client, cgc, q_rows, q_sha)

    with tab_unc:
        _render_query_table(gap.get("uncovered_queries", []), "Uncovered")

    with tab_par:
        _render_query_table(gap.get("partial_queries", []), "Partial")


def _render_candidates(
    client: GitHubClient,
    cgc: list[dict],
    q_rows: list[dict],
    q_sha: str | None,
) -> None:
    if not cgc:
        st.info("候補がありません。`query_coverage_analyzer.py` を実行してください。")
        return

    existing_in_queue = {r.get("tool", "") + "_" + r.get("status_code", "") for r in q_rows}

    st.caption(f"{len(cgc)} 件の候補")

    # フィルター
    fc1, fc2 = st.columns(2)
    cov_filter = fc1.selectbox("Coverage", ["すべて", "uncovered", "partial"])
    sort_by    = fc2.selectbox("ソート", ["opportunity_score 降順", "impressions 降順", "ctr 昇順"])

    filtered = cgc
    if cov_filter != "すべて":
        filtered = [c for c in filtered if c.get("coverage") == cov_filter]

    sort_key_map = {
        "opportunity_score 降順": ("opportunity_score", True),
        "impressions 降順":       ("impressions",       True),
        "ctr 昇順":               ("ctr",               False),
    }
    sk, rev = sort_key_map[sort_by]
    filtered = sorted(filtered, key=lambda x: x.get(sk, 0), reverse=rev)

    for idx, c in enumerate(filtered):
        q     = c.get("query", "")
        cov   = c.get("coverage", "?")
        score = c.get("opportunity_score", 0)
        impr  = c.get("impressions", 0)
        ctr_v = c.get("ctr", 0.0)
        pos   = c.get("position", 0.0)
        title = c.get("suggested_title", "")
        tool  = c.get("suggested_tool", "")
        code  = c.get("suggested_code", "")

        badge = "🔴" if cov == "uncovered" else "🟡"
        with st.expander(f"{badge} `{q}` — score={score:.1f}  Impressions={impr}  CTR={ctr_v:.2%}"):
            col1, col2 = st.columns(2)
            col1.write(f"**推奨タイトル**: {title}")
            col1.write(f"**tool**: `{tool}` / **code**: `{code}`")
            col1.write(f"**Coverage**: {cov} / **Position**: {pos:.1f}")

            queue_key = f"{tool}_{code}"
            already   = queue_key in existing_in_queue

            with col2:
                if already:
                    st.info("すでに queue.csv に追加済みです")
                else:
                    if st.button("queue.csv に追加", key=f"add_q_{idx}"):
                        new_row = {
                            "tool":            tool,
                            "status_code":     code,
                            "official_meaning": title,
                            "causes":           q,
                            "solutions":        "",
                        }
                        new_rows = q_rows + [new_row]
                        ok = save_queue_csv(client, new_rows, q_sha, _QUEUE_FIELDS)
                        if ok:
                            st.success(f"`{queue_key}` を queue.csv に追加しました。")
                            st.rerun()


def _render_query_table(queries: list, label: str) -> None:
    if not queries:
        st.info(f"{label} クエリなし")
        return

    st.caption(f"{len(queries)} 件")
    for q in queries[:100]:
        if isinstance(q, dict):
            st.write(
                f"- `{q.get('query','')}` "
                f"impressions={q.get('impressions',0)} "
                f"CTR={q.get('ctr',0):.2%} "
                f"pos={q.get('position',0):.1f}"
            )
        else:
            st.write(f"- `{q}`")
