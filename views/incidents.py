"""インシデント管理画面。incident_flags.json の確認と関連記事リスト。"""
from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from cms.lib.data_loader import load_incident_flags, load_all_articles, load_search_queries
from cms.lib.github_client import GitHubClient


def render(client: GitHubClient) -> None:
    st.title("インシデント管理")
    st.caption("incident_sync.py が検知したサービス障害フラグを表示します。")

    flags = load_incident_flags(client)
    arts  = load_all_articles(client)
    sq    = load_search_queries(client)

    if not flags:
        st.success("インシデントフラグなし（検知済み障害はありません）。")
        return

    active = [f for f in flags if not f.get("resolved", False)]
    resolved = [f for f in flags if f.get("resolved", False)]

    c1, c2 = st.columns(2)
    c1.metric("アクティブ障害", len(active))
    c2.metric("解決済み",       len(resolved))

    # ── アクティブフラグ ──────────────────────────────────────────
    if active:
        st.subheader("アクティブ障害")
        for f in sorted(active, key=lambda x: x.get("detected_at", ""), reverse=True):
            _render_flag(f, arts, sq, resolved=False)

    # ── 解決済みフラグ ────────────────────────────────────────────
    if resolved:
        with st.expander(f"解決済み ({len(resolved)} 件)"):
            for f in sorted(resolved, key=lambda x: x.get("detected_at", ""), reverse=True):
                _render_flag(f, arts, sq, resolved=True)


def _render_flag(flag: dict, arts: list, sq: dict, resolved: bool) -> None:
    service    = flag.get("service", "?")
    keywords   = flag.get("keywords", [])
    detected   = flag.get("detected_at", "")
    ttl_h      = flag.get("ttl_hours", 72)
    source     = flag.get("source", "")

    # TTL 残時間計算
    ttl_str = ""
    if detected and not resolved:
        try:
            det_dt  = datetime.fromisoformat(detected.replace("Z", "+00:00"))
            now     = datetime.now(timezone.utc)
            elapsed = (now - det_dt).total_seconds() / 3600
            remain  = ttl_h - elapsed
            ttl_str = f"残 {max(remain, 0):.1f}h / {ttl_h}h"
        except Exception:
            ttl_str = ""

    status_icon = "✅" if resolved else "🔴"
    header = f"{status_icon} **{service}** — 検知: {detected}"
    if ttl_str:
        header += f"  |  TTL: {ttl_str}"

    with st.container():
        st.write(header)
        if keywords:
            st.caption(f"キーワード: {', '.join(keywords)}")
        if source:
            st.caption(f"ソース: {source}")

        # 関連記事（service フィールドまたはタグで一致）
        related_arts = [
            a for a in arts
            if (a.service and service.lower() in a.service.lower())
            or any(service.lower() in t.lower() for t in a.tags)
        ]
        if related_arts:
            with st.expander(f"関連記事 ({len(related_arts)} 件)"):
                for a in related_arts[:20]:
                    gsc = sq.get(a.slug, {})
                    impr = gsc.get("avg_impressions", 0)
                    ctr  = gsc.get("avg_ctr", 0.0)
                    st.write(
                        f"- `{a.slug}` — {a.title or a.slug}"
                        f"  impr={impr}  CTR={ctr:.2%}"
                    )
        st.divider()
