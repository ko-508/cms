"""設定画面。GitHub 接続確認 + ワークフロートリガー。"""
from __future__ import annotations

import streamlit as st

from cms.lib.data_loader import invalidate
from cms.lib.github_client import GitHubClient, GitHubError


_WORKFLOWS = [
    ("daily.yml",            "記事公開 + 品質チェック + デプロイ"),
    ("quarterly_refresh.yml","古い記事リライト"),
    ("weekly_ga4.yml",       "GA4 / GSC 週次レポート"),
    ("replenish_queue.yml",  "キュー補充 + ツール記事生成"),
    ("expand_articles.yml",  "薄い記事の拡張"),
    ("zenn_sync.yml",        "Zenn 同期"),
]


def render(client: GitHubClient) -> None:
    st.title("設定")

    # ── 接続情報 ──────────────────────────────────────────────────
    st.subheader("GitHub 接続情報")
    col1, col2, col3 = st.columns(3)
    col1.text_input("リポジトリ",  value=client.repo,   disabled=True, key="cfg_repo")
    col2.text_input("ブランチ",    value=client.branch, disabled=True, key="cfg_branch")
    token_display = (client.token[:4] + "****") if client.token else "(未設定)"
    col3.text_input("トークン",    value=token_display, disabled=True, key="cfg_token")

    if st.button("接続テスト"):
        with st.spinner("確認中..."):
            ok, msg = client.test_connection()
        if ok:
            st.success(f"接続成功: {msg}")
        else:
            st.error(f"接続失敗: {msg}")

    st.caption(
        "トークン・リポジトリ・ブランチを変更するには、"
        "環境変数 `GH_TOKEN` / `GH_REPO` / `GH_BRANCH` を設定して再起動してください。"
    )

    st.divider()

    # ── キャッシュ操作 ────────────────────────────────────────────
    st.subheader("キャッシュ管理")
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("全キャッシュをクリア", use_container_width=True):
            invalidate()
            st.success("全キャッシュをクリアしました。")
            st.rerun()
    with col_b:
        if st.button("記事キャッシュをクリア", use_container_width=True):
            invalidate(f"articles_{client.repo}")
            st.success("記事キャッシュをクリアしました。")
            st.rerun()

    st.divider()

    # ── ワークフロートリガー ──────────────────────────────────────
    st.subheader("GitHub Actions ワークフロートリガー")
    st.caption(
        "手動でワークフローをトリガーします。`workflow_dispatch` が有効な場合のみ動作します。"
    )

    for wf_file, wf_desc in _WORKFLOWS:
        col_name, col_btn = st.columns([5, 1])
        col_name.write(f"`{wf_file}` — {wf_desc}")
        with col_btn:
            if st.button("実行", key=f"wf_{wf_file}", use_container_width=True):
                with st.spinner(f"{wf_file} をトリガー中..."):
                    try:
                        ok = client.trigger_workflow(wf_file)
                        if ok:
                            st.success(f"`{wf_file}` をトリガーしました。")
                        else:
                            st.warning(f"`{wf_file}` のトリガーに失敗しました（レスポンス確認）。")
                    except GitHubError as e:
                        st.error(f"エラー: {e}")

    st.divider()

    # ── バージョン情報 ────────────────────────────────────────────
    st.subheader("バージョン情報")
    st.write("**errorlog.jp CMS**")
    st.write("- Hugo v0.146+ / PaperMod テーマ / GitHub Pages + Cloudflare CDN")
    st.write("- Streamlit CMS — GitHub API 経由で記事を管理")
    st.caption("既存ワークフロー・Front Matter スキーマ・Markdown 配置ルールには一切変更を加えません。")
