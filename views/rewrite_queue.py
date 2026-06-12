"""リライト管理画面。rewrite_priority.json の確認と refresh_due フラグ付与。"""
from __future__ import annotations

from datetime import date as Date

import streamlit as st

from cms.lib.article import Article, serialize
from cms.lib.data_loader import load_all_articles, load_rewrite_priority, invalidate
from cms.lib.github_client import GitHubClient, GitHubError


def render(client: GitHubClient) -> None:
    st.title("リライト管理")
    st.caption(
        "GSC データに基づくリライト優先度リスト。`refresh_due: true` を付与するとワークフローが自動リライトします。"
    )

    rp  = load_rewrite_priority(client)
    arts = load_all_articles(client)
    art_by_slug = {a.slug: a for a in arts}

    if not rp:
        st.info(
            "rewrite_priority.json がありません。"
            "`fetch_search_console.py` を実行してください。"
        )
        return

    col_ref, col_cnt = st.columns([1, 5])
    with col_ref:
        if st.button("更新"):
            invalidate("rp", f"articles_{client.repo}")
            st.rerun()
    with col_cnt:
        eligible = [r for r in rp if r.get("rewrite_eligible", True)]
        st.caption(
            f"総候補: **{len(rp)}** 件 / リライト対象: **{len(eligible)}** 件"
        )

    st.divider()

    # ── フィルター ────────────────────────────────────────────────
    fc1, fc2, fc3 = st.columns(3)
    min_impr = fc1.number_input("最低 Impressions", min_value=0, value=50, step=10)
    max_ctr  = fc2.slider("最大 CTR (%)", min_value=0, max_value=100, value=10) / 100.0
    show_all = fc3.checkbox("refresh_due 済みも表示")

    filtered = [
        r for r in rp
        if r.get("impressions", 0) >= min_impr
        and r.get("gsc_ctr", 1.0) <= max_ctr
        and (show_all or not _is_refresh_due(r.get("slug", ""), art_by_slug))
    ]
    st.caption(f"{len(filtered)} 件表示")

    # ── 一括操作 ──────────────────────────────────────────────────
    if filtered:
        with st.expander("一括 refresh_due 付与"):
            st.warning("表示中の全候補に `refresh_due: true` を付与します。")
            n = st.number_input("上位 N 件", min_value=1, max_value=len(filtered), value=min(5, len(filtered)))
            if st.button("上位 N 件に付与", type="primary"):
                success, failed = 0, 0
                for r in filtered[:n]:
                    slug = r.get("slug", "")
                    art  = art_by_slug.get(slug)
                    if not art:
                        failed += 1
                        continue
                    ok = _set_refresh_due(client, art, True)
                    if ok:
                        success += 1
                    else:
                        failed += 1
                st.success(f"{success} 件付与完了（失敗: {failed}）")
                invalidate(f"articles_{client.repo}")
                st.rerun()

    st.divider()

    # ── 個別行 ────────────────────────────────────────────────────
    for idx, r in enumerate(filtered):
        slug       = r.get("slug", "?")
        title      = r.get("title", slug)[:50]
        score      = r.get("priority_score", 0.0)
        ctr        = r.get("gsc_ctr", 0.0)
        pos        = r.get("gsc_position", 0.0)
        impr       = r.get("impressions", 0)
        tq         = r.get("top_query", "")
        art        = art_by_slug.get(slug)
        already_rd = art.refresh_due if art else False

        with st.container():
            col_info, col_btn = st.columns([5, 1])
            with col_info:
                st.write(
                    f"**{idx+1}. {title}** (`{slug}`)  "
                    f"score=**{score:.1f}**  "
                    f"CTR={ctr:.2%}  pos={pos:.1f}  impr={impr}"
                )
                if tq:
                    st.caption(f"Top query: `{tq}`")
            with col_btn:
                if already_rd:
                    if st.button("解除", key=f"rd_off_{idx}", use_container_width=True):
                        if art:
                            ok = _set_refresh_due(client, art, False)
                            if ok:
                                invalidate(f"articles_{client.repo}")
                                st.rerun()
                else:
                    if st.button("付与", key=f"rd_on_{idx}", type="primary", use_container_width=True):
                        if art:
                            ok = _set_refresh_due(client, art, True)
                            if ok:
                                st.success(f"`{slug}` に refresh_due を付与しました。")
                                invalidate(f"articles_{client.repo}")
                                st.rerun()
                        else:
                            st.error(f"`{slug}` の記事データが見つかりません。")
        st.divider()


def _is_refresh_due(slug: str, art_by_slug: dict) -> bool:
    art = art_by_slug.get(slug)
    return art.refresh_due if art else False


def _set_refresh_due(client: GitHubClient, art, value: bool) -> bool:
    updated_art = Article(
        slug             = art.slug,
        sha              = art.sha,
        title            = art.title,
        date             = art.date,
        lastmod          = str(Date.today()),
        description      = art.description,
        tags             = art.tags,
        error_code       = art.error_code,
        service          = art.service,
        error_type       = art.error_type,
        components       = art.components,
        related_services = art.related_services,
        top_queries      = art.top_queries,
        refresh_due      = value,
        body             = art.body,
    )
    try:
        client.put_file(
            f"content/posts/{art.slug}.md",
            serialize(updated_art),
            f"cms: set refresh_due={value} for {art.slug}",
            art.sha,
        )
        return True
    except GitHubError as e:
        st.error(f"GitHub エラー ({art.slug}): {e}")
        return False
