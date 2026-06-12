"""errorlog.jp CMS — Streamlit メインエントリポイント。"""
from __future__ import annotations

import os

import streamlit as st

from cms.lib.github_client import GitHubClient
from cms.views import (
    dashboard,
    articles,
    article_edit,
    content_gap,
    rewrite_queue,
    experiments,
    incidents,
    settings,
)

# ── ページ設定 ────────────────────────────────────────────────────
st.set_page_config(
    page_title="errorlog.jp CMS",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── GitHub クライアント（環境変数から初期化） ───────────────────────
@st.cache_resource
def _get_client() -> GitHubClient:
    token  = os.environ.get("GH_TOKEN", "")
    repo   = os.environ.get("GH_REPO",   "ko-508/errorlog")
    branch = os.environ.get("GH_BRANCH", "main")
    return GitHubClient(token=token, repo=repo, branch=branch)


client = _get_client()

# ── サイドバーナビゲーション ──────────────────────────────────────
_PAGES = {
    "ダッシュボード":    dashboard,
    "記事一覧":         articles,
    "記事編集":         article_edit,
    "Content Gap":      content_gap,
    "リライト管理":     rewrite_queue,
    "CTR 実験":         experiments,
    "インシデント":      incidents,
    "設定":             settings,
}

with st.sidebar:
    st.title("errorlog.jp")
    st.caption("CMS")
    st.divider()

    # セッション状態でページを管理
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "ダッシュボード"

    for page_name in _PAGES:
        is_active = st.session_state["current_page"] == page_name
        btn_type  = "primary" if is_active else "secondary"
        if st.button(page_name, key=f"nav_{page_name}", use_container_width=True, type=btn_type):
            st.session_state["current_page"] = page_name
            # 記事編集画面以外へ移動したら edit_slug をクリア
            if page_name != "記事編集":
                st.session_state.pop("edit_slug", None)
            st.rerun()

    st.divider()

    # 接続状態表示
    repo_label = os.environ.get("GH_REPO", "ko-508/errorlog")
    branch_label = os.environ.get("GH_BRANCH", "main")
    st.caption(f"**{repo_label}** @ {branch_label}")

    if not os.environ.get("GH_TOKEN"):
        st.warning("GH_TOKEN が未設定です")

# ── ページルーティング ────────────────────────────────────────────
current = st.session_state.get("current_page", "ダッシュボード")
page_module = _PAGES.get(current, dashboard)
page_module.render(client)
