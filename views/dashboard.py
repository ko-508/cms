"""ダッシュボード画面。"""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from cms.lib.data_loader import (
    load_content_gap,
    load_rewrite_priority,
    load_search_queries,
    load_weekly_reports,
    load_content_gap_candidates,
)
from cms.lib.github_client import GitHubClient


def render(client: GitHubClient) -> None:
    st.title("Dashboard")

    sq      = load_search_queries(client)
    rp      = load_rewrite_priority(client)
    gap     = load_content_gap(client)
    cgc     = load_content_gap_candidates(client)
    reports = load_weekly_reports(client)

    # ── 記事統計 ──────────────────────────────────────────────────
    tree_items = client.list_posts()
    total_articles = len(tree_items)

    today     = date.today()
    week_ago  = today - timedelta(days=7)
    # 週次追加・リライト数は weekly_report から取得
    latest    = reports[0] if reports else {}
    snap      = latest.get("metrics_snapshot", {})

    # ── GSC 集計 ──────────────────────────────────────────────────
    total_impressions = 0
    total_clicks      = 0
    positions         = []
    ctrs              = []
    for slug_data in sq.values():
        avg_ctr = slug_data.get("avg_ctr", 0.0)
        avg_pos = slug_data.get("avg_position", 0.0)
        if avg_ctr is not None:
            ctrs.append(avg_ctr)
        if avg_pos:
            positions.append(avg_pos)

    avg_ctr_all = sum(ctrs) / len(ctrs) if ctrs else 0.0
    avg_pos_all = sum(positions) / len(positions) if positions else 0.0

    # ── メトリクスカード ──────────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("総記事数",           f"{total_articles} 件")
    c2.metric("GSC 連携スラグ数",    f"{len(sq)} 件")
    c3.metric("平均 CTR",           f"{avg_ctr_all:.2%}")
    c4.metric("平均掲載順位",         f"{avg_pos_all:.1f} 位")
    c5.metric("リライト候補",         f"{len(rp)} 件")

    c6, c7, c8 = st.columns(3)
    gap_summary = gap.get("summary", {})
    c6.metric("Content Gap 候補",   f"{len(cgc)} 件")
    c7.metric("Coverage Rate",      f"{gap_summary.get('coverage_rate', 0):.1%}")
    c8.metric("Uncovered クエリ",   f"{gap_summary.get('uncovered', 0)} 件")

    st.divider()

    # ── GA4 スナップショット ──────────────────────────────────────
    if snap:
        st.subheader("GA4 週次スナップショット（最新）")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("アクティブユーザー", f"{int(snap.get('active_users', 0)):,}")
        col2.metric("セッション",        f"{int(snap.get('sessions', 0)):,}")
        col3.metric("エンゲージメント率", f"{snap.get('eng_rate', 0):.1%}")
        col4.metric("直帰率",            f"{snap.get('bounce_rate', 0):.1%}")

    st.divider()

    # ── リライト優先度 Top10 ──────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("リライト優先度 Top10")
        eligible = [r for r in rp if r.get("rewrite_eligible", True)][:10]
        if eligible:
            for i, r in enumerate(eligible, 1):
                title = r.get("title", r.get("slug", "?"))[:40]
                score = r.get("priority_score", 0)
                ctr   = r.get("gsc_ctr", 0)
                st.write(f"{i}. **{title}**  score={score:.1f}  CTR={ctr:.2%}")
        else:
            st.info("リライト候補なし")

    with col_right:
        st.subheader("Content Gap Top10")
        for i, c in enumerate(cgc[:10], 1):
            st.write(
                f"{i}. `{c.get('query','')}`  "
                f"score={c.get('score', 0):.1f}  "
                f"({c.get('coverage', '?')})"
            )
        if not cgc:
            st.info("Content Gap 候補なし（query_coverage_analyzer.py を実行してください）")

    st.divider()

    # ── 最新週次レポートサマリー ──────────────────────────────────
    if reports:
        with st.expander(f"最新週次レポート（{latest.get('period', '')}）"):
            st.write(f"**Issue タイトル**: {latest.get('issue_title', '')}")
            st.write(f"**ボトルネック件数**: {latest.get('bottlenecks_count', 0)}")
