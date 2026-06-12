"""記事一覧画面。検索・ソート・編集・削除。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from cms.lib.article import Article
from cms.lib.data_loader import (
    load_all_articles,
    load_search_queries,
    load_rewrite_priority,
    invalidate,
)
from cms.lib.github_client import GitHubClient


def render(client: GitHubClient) -> None:
    st.title("記事一覧")

    # ── ロードコントロール ────────────────────────────────────────
    col_refresh, col_count = st.columns([1, 5])
    with col_refresh:
        if st.button("更新", use_container_width=True):
            invalidate(f"articles_{client.repo}")
            st.rerun()

    articles = load_all_articles(client)
    sq       = load_search_queries(client)
    rp_list  = load_rewrite_priority(client)
    rp_by_slug = {r.get("slug", ""): r for r in rp_list if r.get("slug")}

    with col_count:
        st.caption(f"総記事数: **{len(articles)}** 件")

    # ── テーブルデータ構築 ────────────────────────────────────────
    rows = []
    for art in articles:
        gsc = sq.get(art.slug, {})
        rp  = rp_by_slug.get(art.slug, {})
        rows.append({
            "slug":           art.slug,
            "title":          art.title or art.slug,
            "service":        art.service,
            "error_type":     art.error_type or art.error_code,
            "tags":           ", ".join(art.tags),
            "date":           art.date,
            "lastmod":        art.lastmod,
            "impressions":    gsc.get("avg_impressions", 0),
            "ctr":            gsc.get("avg_ctr", 0.0),
            "position":       gsc.get("avg_position", 0.0),
            "priority_score": rp.get("priority_score", 0.0),
            "refresh_due":    art.refresh_due,
            "top_queries":    ", ".join(gsc.get("top_queries", [])[:2]),
        })

    df = pd.DataFrame(rows)

    # ── 検索・フィルター ──────────────────────────────────────────
    st.subheader("絞り込み")
    fc1, fc2, fc3, fc4 = st.columns(4)

    keyword = fc1.text_input("キーワード", placeholder="タイトル / slug")
    services = sorted(df["service"].dropna().unique().tolist())
    svc_filter = fc2.selectbox("service", ["すべて"] + services)
    etypes = sorted(df["error_type"].dropna().unique().tolist())
    et_filter = fc3.selectbox("error_type", ["すべて"] + etypes)
    sort_by = fc4.selectbox("ソート", [
        "lastmod 降順", "date 降順", "impressions 降順",
        "ctr 昇順", "ctr 降順", "priority_score 降順",
    ])

    # フィルター適用
    filtered = df.copy()
    if keyword:
        kw = keyword.lower()
        mask = (
            filtered["slug"].str.lower().str.contains(kw, na=False)
            | filtered["title"].str.lower().str.contains(kw, na=False)
            | filtered["tags"].str.lower().str.contains(kw, na=False)
        )
        filtered = filtered[mask]
    if svc_filter != "すべて":
        filtered = filtered[filtered["service"] == svc_filter]
    if et_filter != "すべて":
        filtered = filtered[filtered["error_type"] == et_filter]

    # ソート適用
    sort_map = {
        "lastmod 降順":        ("lastmod",        False),
        "date 降順":           ("date",           False),
        "impressions 降順":    ("impressions",    False),
        "ctr 昇順":            ("ctr",            True),
        "ctr 降順":            ("ctr",            False),
        "priority_score 降順": ("priority_score", False),
    }
    sort_col, sort_asc = sort_map[sort_by]
    filtered = filtered.sort_values(sort_col, ascending=sort_asc)

    st.caption(f"{len(filtered)} 件表示")

    # ── テーブル表示 ──────────────────────────────────────────────
    display_cols = ["slug", "title", "service", "error_type",
                    "date", "lastmod", "impressions", "ctr", "position",
                    "priority_score", "refresh_due"]

    st.dataframe(
        filtered[display_cols].reset_index(drop=True),
        use_container_width=True,
        column_config={
            "slug":           st.column_config.TextColumn("Slug", width="medium"),
            "title":          st.column_config.TextColumn("タイトル", width="large"),
            "service":        st.column_config.TextColumn("Service", width="small"),
            "error_type":     st.column_config.TextColumn("Error", width="small"),
            "date":           st.column_config.TextColumn("公開日", width="small"),
            "lastmod":        st.column_config.TextColumn("更新日", width="small"),
            "impressions":    st.column_config.NumberColumn("Impressions", format="%d"),
            "ctr":            st.column_config.NumberColumn("CTR", format="%.2%%"),
            "position":       st.column_config.NumberColumn("Position", format="%.1f"),
            "priority_score": st.column_config.NumberColumn("Priority", format="%.1f"),
            "refresh_due":    st.column_config.CheckboxColumn("Refresh"),
        },
        height=400,
    )

    # ── 記事選択・操作 ────────────────────────────────────────────
    st.divider()
    st.subheader("記事を選択して操作")

    slug_options = filtered["slug"].tolist()
    selected_slug = st.selectbox("記事を選択", slug_options, key="articles_select")

    if selected_slug:
        art_match = next((a for a in articles if a.slug == selected_slug), None)
        if art_match:
            col_edit, col_del, col_info = st.columns([1, 1, 4])
            with col_edit:
                if st.button("編集", type="primary", use_container_width=True):
                    st.session_state["edit_slug"] = selected_slug
                    st.session_state["current_page"] = "記事編集"
                    st.rerun()
            with col_del:
                if st.button("削除", type="secondary", use_container_width=True):
                    st.session_state["delete_slug"] = selected_slug
                    st.session_state["delete_sha"]  = art_match.sha
            with col_info:
                st.caption(
                    f"**{art_match.title or selected_slug}** "
                    f"| service: {art_match.service} "
                    f"| {art_match.date}"
                )

    # ── 削除確認ダイアログ ────────────────────────────────────────
    if st.session_state.get("delete_slug"):
        d_slug = st.session_state["delete_slug"]
        d_sha  = st.session_state["delete_sha"]
        st.warning(f"**{d_slug}** を削除しますか？この操作は取り消せません。")
        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("削除する", type="primary"):
                with st.spinner("削除中..."):
                    try:
                        client.delete_file(
                            f"content/posts/{d_slug}.md",
                            f"delete: remove {d_slug} article",
                            d_sha,
                        )
                        st.success(f"{d_slug} を削除しました。")
                        invalidate(f"articles_{client.repo}")
                        st.session_state.pop("delete_slug", None)
                        st.session_state.pop("delete_sha",  None)
                        st.rerun()
                    except Exception as e:
                        st.error(f"削除エラー: {e}")
        with col_no:
            if st.button("キャンセル"):
                st.session_state.pop("delete_slug", None)
                st.session_state.pop("delete_sha",  None)
                st.rerun()
