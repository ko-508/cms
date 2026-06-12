"""CTR 実験管理画面。リライト前後 CTR 比較。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from cms.lib.data_loader import load_rewrite_experiments
from cms.lib.github_client import GitHubClient


def render(client: GitHubClient) -> None:
    st.title("CTR 実験管理")
    st.caption("リライト前後の CTR 変化を計測します（計測期間: リライトから14日後）。")

    data = load_rewrite_experiments(client)
    exps = data.get("experiments", [])

    if not exps:
        st.info(
            "rewrite_experiments.json がありません。"
            "`update_rewrite_results.py` を実行してください（weekly_ga4.yml で自動実行）。"
        )
        return

    generated_at = data.get("generated_at", "")
    if generated_at:
        st.caption(f"最終更新: {generated_at}")

    # ── 全体サマリー ──────────────────────────────────────────────
    measured = [e for e in exps if e.get("after_ctr") is not None]
    if measured:
        ctr_changes = [e["after_ctr"] - e.get("before_ctr", 0) for e in measured]
        avg_delta   = sum(ctr_changes) / len(ctr_changes)
        improved    = sum(1 for d in ctr_changes if d > 0)
        degraded    = sum(1 for d in ctr_changes if d < 0)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("計測済み件数",   len(measured))
        c2.metric("CTR 改善件数",   improved)
        c3.metric("CTR 悪化件数",   degraded)
        avg_text = f"{avg_delta:+.2%}"
        delta_color = "normal" if avg_delta >= 0 else "inverse"
        c4.metric("平均 CTR 変化",  avg_text)

        pos_changes = [
            e.get("before_position", 0) - e.get("after_position", 0)
            for e in measured
            if e.get("after_position") is not None
        ]
        if pos_changes:
            avg_pos_delta = sum(pos_changes) / len(pos_changes)
            st.caption(f"平均掲載順位改善: {avg_pos_delta:+.1f} 位（正=改善）")

    st.divider()

    # ── タブ: 全件テーブル / 改善 TOP20 / 悪化 TOP20 ─────────────
    tab_all, tab_up, tab_down = st.tabs(["全件", "改善 TOP20", "悪化 TOP20"])

    with tab_all:
        _render_table(exps, sort_key="rewrite_date", ascending=False)

    with tab_up:
        improved_sorted = sorted(
            [e for e in measured if (e.get("after_ctr", 0) - e.get("before_ctr", 0)) > 0],
            key=lambda x: x.get("after_ctr", 0) - x.get("before_ctr", 0),
            reverse=True,
        )[:20]
        if improved_sorted:
            _render_table(improved_sorted, sort_key="ctr_change", ascending=False)
        else:
            st.info("CTR が改善した記事はまだありません。")

    with tab_down:
        degraded_sorted = sorted(
            [e for e in measured if (e.get("after_ctr", 0) - e.get("before_ctr", 0)) < 0],
            key=lambda x: x.get("after_ctr", 0) - x.get("before_ctr", 0),
        )[:20]
        if degraded_sorted:
            _render_table(degraded_sorted, sort_key="ctr_change", ascending=True)
        else:
            st.info("CTR が悪化した記事はまだありません。")


def _render_table(exps: list[dict], sort_key: str, ascending: bool) -> None:
    if not exps:
        st.info("データなし")
        return

    rows = []
    for e in exps:
        before_ctr  = e.get("before_ctr") or 0.0
        after_ctr   = e.get("after_ctr")
        ctr_change  = (after_ctr - before_ctr) if after_ctr is not None else None
        before_pos  = e.get("before_position") or 0.0
        after_pos   = e.get("after_position")
        pos_change  = (before_pos - after_pos) if after_pos is not None else None  # 正=改善

        rows.append({
            "slug":              e.get("slug", ""),
            "rewrite_date":      e.get("rewrite_date", ""),
            "before_ctr":        before_ctr,
            "after_ctr":         after_ctr if after_ctr is not None else float("nan"),
            "ctr_change":        ctr_change if ctr_change is not None else float("nan"),
            "before_position":   before_pos,
            "after_position":    after_pos if after_pos is not None else float("nan"),
            "position_change":   pos_change if pos_change is not None else float("nan"),
            "before_impressions":e.get("before_impressions") or 0,
            "after_impressions": e.get("after_impressions") or 0,
            "measured":          after_ctr is not None,
        })

    df = pd.DataFrame(rows)
    if sort_key in df.columns:
        df = df.sort_values(sort_key, ascending=ascending)

    st.dataframe(
        df.reset_index(drop=True),
        use_container_width=True,
        column_config={
            "slug":               st.column_config.TextColumn("Slug"),
            "rewrite_date":       st.column_config.TextColumn("リライト日"),
            "before_ctr":         st.column_config.NumberColumn("前 CTR",  format="%.2%%"),
            "after_ctr":          st.column_config.NumberColumn("後 CTR",  format="%.2%%"),
            "ctr_change":         st.column_config.NumberColumn("CTR 変化",format="%+.2%%"),
            "before_position":    st.column_config.NumberColumn("前 pos",  format="%.1f"),
            "after_position":     st.column_config.NumberColumn("後 pos",  format="%.1f"),
            "position_change":    st.column_config.NumberColumn("pos 改善",format="%+.1f"),
            "before_impressions": st.column_config.NumberColumn("前 impr", format="%d"),
            "after_impressions":  st.column_config.NumberColumn("後 impr", format="%d"),
            "measured":           st.column_config.CheckboxColumn("計測済"),
        },
        height=500,
    )
