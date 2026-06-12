"""記事編集・新規作成画面。"""
from __future__ import annotations

import os
from datetime import date as Date

import markdown as md_lib
import streamlit as st

from cms.lib.article import Article, serialize, validate, char_count
from cms.lib.data_loader import load_all_articles, load_queue_csv, invalidate
from cms.lib.generator import generate_draft, safe_slug
from cms.lib.github_client import GitHubClient, GitHubError


_MD_EXTENSIONS = ["fenced_code", "tables", "nl2br", "sane_lists"]

# ── CSS: 既存記事編集用（シンプル） ───────────────────────────────
_EDITOR_CSS = """
<style>
body { font-family: sans-serif; font-size: 15px; line-height: 1.7; color: #1a1a1a;
       max-width: 800px; margin: 0 auto; padding: 16px; }
h2, h3 { border-bottom: 1px solid #e0e0e0; padding-bottom: 6px; margin-top: 28px; }
pre { background: #1e1e1e; color: #d4d4d4; border-radius: 6px; padding: 12px;
      overflow-x: auto; font-size: 13px; margin: 10px 0; }
code { background: #f3f4f6; padding: 2px 5px; border-radius: 4px;
       font-size: 13px; color: #be185d; }
pre code { background: transparent; color: inherit; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
th { background: #f4f4f4; }
blockquote { border-left: 4px solid #ccc; margin: 0; padding-left: 16px; color: #666; }
</style>
"""

# ── CSS: 新規記事プレビュー（errorlog.jp 風） ─────────────────────
_ARTICLE_CSS = """
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
       font-size: 15px; line-height: 1.75; color: #1a1a1a;
       background: #fff; max-width: 860px; margin: 0 auto; padding: 24px 20px; }
.art-header { margin-bottom: 20px; }
.art-meta { font-size: 12px; color: #888; margin-bottom: 8px; }
.art-title { font-size: 21px; font-weight: 700; line-height: 1.4; margin-bottom: 10px; color: #111; }
.tag { display: inline-block; background: #eef2ff; color: #4f46e5;
       padding: 2px 10px; border-radius: 12px; font-size: 12px;
       margin-right: 6px; font-weight: 500; }
hr { border: none; border-top: 1px solid #e5e7eb; margin: 18px 0; }
h2 { font-size: 18px; font-weight: 700; border-bottom: 2px solid #e5e7eb;
     padding-bottom: 6px; margin-top: 32px; margin-bottom: 12px; }
h3 { font-size: 15px; font-weight: 600; margin-top: 20px; margin-bottom: 8px; }
p { margin-bottom: 12px; }
pre { background: #1e1e1e; color: #d4d4d4; border-radius: 6px; padding: 14px;
      overflow-x: auto; font-size: 13px; margin: 10px 0; }
code { background: #f3f4f6; padding: 2px 5px; border-radius: 4px;
       font-size: 13px; color: #be185d; }
pre code { background: transparent; color: inherit; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 14px; }
th, td { border: 1px solid #e5e7eb; padding: 8px 12px; text-align: left; }
th { background: #f9fafb; font-weight: 600; }
blockquote { border-left: 4px solid #4f46e5; margin: 12px 0; padding: 8px 16px;
             background: #f5f3ff; color: #4b5563; }
ul, ol { padding-left: 24px; margin-bottom: 12px; }
li { margin-bottom: 4px; }
strong { font-weight: 600; }
em { color: #555; }
.empty-hint { color: #aaa; font-style: italic; padding: 40px 0; text-align: center; }
</style>
"""


def _render_body_html(body: str) -> str:
    """既存記事エディタ用プレビュー（本文のみ）。"""
    html = md_lib.markdown(body, extensions=_MD_EXTENSIONS)
    return _EDITOR_CSS + html


def _render_article_html(
    title: str, body: str, date: str, tags: list[str],
) -> str:
    """errorlog.jp スタイルの完全記事プレビュー。"""
    tag_html = "".join(f'<span class="tag">{t}</span>' for t in tags)
    title_disp = title or '<span style="color:#aaa">(タイトル未入力)</span>'
    header = (
        f'<div class="art-header">'
        f'<div class="art-meta">{date}</div>'
        f'<div class="art-title">{title_disp}</div>'
        f'<div>{tag_html}</div>'
        f'</div><hr>'
    )
    if body.strip():
        content = md_lib.markdown(body, extensions=_MD_EXTENSIONS)
    else:
        content = '<div class="empty-hint">本文を入力するか「記事を生成」で自動生成してください。</div>'
    return _ARTICLE_CSS + header + content


# ── セッションステートキー（新規作成用） ──────────────────────────
_NEW_KEYS = ["new_f_slug", "new_f_title", "new_f_desc", "new_f_svc",
             "new_f_ecode", "new_f_etype", "new_f_tags", "new_f_body"]


def render(client: GitHubClient) -> None:
    st.title("記事編集")

    articles  = load_all_articles(client)
    slug_list = [a.slug for a in articles]

    preset = st.session_state.get("edit_slug", "")
    default_idx = slug_list.index(preset) if preset and preset in slug_list else 0

    col_sel, col_new = st.columns([4, 1])
    with col_sel:
        selected_slug = st.selectbox(
            "編集する記事", slug_list, index=default_idx, key="edit_select"
        )
    with col_new:
        st.write("")
        new_mode = st.toggle("新規作成")

    if new_mode:
        _render_new(client, articles)
        return

    if not selected_slug:
        st.info("記事を選択してください。")
        return

    art = next((a for a in articles if a.slug == selected_slug), None)
    if not art:
        st.warning("記事が見つかりません。")
        return

    _render_editor(client, art)


# ─────────────────────────────────────────────────────────────────
# 新規記事作成
# ─────────────────────────────────────────────────────────────────

def _render_new(client: GitHubClient, articles: list[Article]) -> None:
    st.subheader("新規記事作成")

    # ── キュー読み込み ─────────────────────────────────────────────
    queue_rows, q_sha = load_queue_csv(client)
    existing_slugs = {a.slug for a in articles}
    pending = [
        r for r in queue_rows
        if safe_slug(r["tool"].strip(), r["status_code"].strip()) not in existing_slugs
    ]

    # ── Queue セレクター ───────────────────────────────────────────
    col_sel, col_ref = st.columns([5, 1])
    with col_sel:
        q_labels = ["(手動入力 — queue を使わない)"] + [
            f"{r['tool']} / {r['status_code']} — {r['official_meaning'][:40]}"
            for r in pending
        ]
        sel_idx = st.selectbox(
            f"未処理キュー ({len(pending)} 件)",
            range(len(q_labels)),
            format_func=lambda i: q_labels[i],
            key="new_queue_sel",
        )
    with col_ref:
        st.write("")
        if st.button("🔄 更新", help="キャッシュをリフレッシュ"):
            invalidate("queue", f"articles_{client.repo}")
            st.rerun()

    sel_row = pending[sel_idx - 1] if sel_idx > 0 else None

    # 選択アイテム詳細
    if sel_row:
        with st.expander("キュー詳細"):
            st.write(f"**意味**: {sel_row.get('official_meaning', '')}")
            causes = [c.strip() for c in sel_row.get("causes", "").split("|") if c.strip()]
            solns  = [s.strip() for s in sel_row.get("solutions", "").split("|") if s.strip()]
            if causes:
                st.write("**原因**: " + " / ".join(causes))
            if solns:
                st.write("**解決策**: " + " / ".join(solns[:3]))

    # ── 記事生成ボタン ──────────────────────────────────────────────
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    col_btn, col_hint = st.columns([1, 4])
    with col_btn:
        gen_btn = st.button(
            "記事を生成",
            type="primary",
            disabled=(sel_row is None or not api_key),
            use_container_width=True,
        )
    with col_hint:
        if not api_key:
            st.caption("⚠️ ANTHROPIC_API_KEY 未設定。手動入力は可能です。")
        elif sel_row is None:
            st.caption("キューからアイテムを選択してください。")
        else:
            st.caption(
                f"Claude Haiku で **{sel_row['tool']} {sel_row['status_code']}** を生成します（30〜60 秒）。"
            )

    # 生成処理（フォーム描画より前に session_state を更新）
    if gen_btn and sel_row and api_key:
        with st.spinner("Claude Haiku で生成中..."):
            try:
                draft = generate_draft(sel_row, api_key)
                st.session_state["new_f_slug"]  = draft["slug"]
                st.session_state["new_f_title"] = draft["title"]
                st.session_state["new_f_desc"]  = draft["description"]
                st.session_state["new_f_svc"]   = draft["service"]
                st.session_state["new_f_ecode"] = draft["error_code"]
                st.session_state["new_f_etype"] = draft["error_type"]
                st.session_state["new_f_tags"]  = draft["tags"]
                st.session_state["new_f_body"]  = draft["body"]
                st.success("生成完了。内容を確認・編集してから「記事を作成」を押してください。")
            except Exception as e:
                st.error(f"生成エラー: {e}")

    st.divider()

    # ── 現在値を先読み（プレビュー + 文字数カウンタ用） ─────────────
    cur_title = st.session_state.get("new_f_title", "")
    cur_tags  = _split(st.session_state.get("new_f_tags", ""))
    cur_body  = st.session_state.get("new_f_body", "")

    # ── 左：編集フォーム  /  右：プレビュー ──────────────────────
    col_edit, col_prev = st.columns(2)

    with col_edit:
        st.caption("**Front Matter**")
        st.text_input("slug",       key="new_f_slug",  placeholder="ansible_400")
        st.text_input("title",      key="new_f_title", placeholder="Ansible の 400 エラー：原因と解決策")
        st.text_area("description", key="new_f_desc",  height=80)

        c1, c2 = st.columns(2)
        c1.text_input("service",    key="new_f_svc",   placeholder="Ansible")
        c2.text_input("errorCode",  key="new_f_ecode", placeholder="400")
        c3, c4 = st.columns(2)
        c3.text_input("error_type", key="new_f_etype", placeholder="400")
        c4.text_input("tags (カンマ区切り)", key="new_f_tags", placeholder="Ansible")

        st.caption("**本文 (Markdown)**")
        st.text_area(
            "body",
            key="new_f_body",
            height=440,
            label_visibility="collapsed",
            placeholder="「記事を生成」で自動生成するか、ここに直接入力してください。",
        )

        # 文字数カウンター（cur_body は session_state から先読み済み）
        cc = char_count(Article(slug="", sha="", body=cur_body))
        ok_mark = "✅" if cc >= 1500 else "⚠️"
        st.caption(f"{ok_mark} {cc} 文字（基準: 1500文字以上）")

        # アクションボタン
        b1, b2 = st.columns([3, 1])
        with b1:
            create_btn = st.button(
                "記事を作成", type="primary", use_container_width=True
            )
        with b2:
            if st.button("リセット", use_container_width=True):
                for k in _NEW_KEYS:
                    st.session_state.pop(k, None)
                st.rerun()

    with col_prev:
        st.caption("**プレビュー**（errorlog.jp スタイル）")
        preview_html = _render_article_html(
            title=cur_title,
            body=cur_body,
            date=str(Date.today()),
            tags=cur_tags,
        )
        st.components.v1.html(preview_html, height=780, scrolling=True)

    # ── GitHub コミット ────────────────────────────────────────────
    if create_btn:
        _do_create(client, articles)


def _do_create(client: GitHubClient, articles: list[Article]) -> None:
    """セッションステートの内容を検証して GitHub にコミットする。"""
    slug  = st.session_state.get("new_f_slug",  "").strip()
    title = st.session_state.get("new_f_title", "").strip()
    desc  = st.session_state.get("new_f_desc",  "").strip()
    svc   = st.session_state.get("new_f_svc",   "").strip()
    ecode = st.session_state.get("new_f_ecode", "").strip()
    etype = st.session_state.get("new_f_etype", "").strip()
    tags  = _split(st.session_state.get("new_f_tags", ""))
    body  = st.session_state.get("new_f_body",  "")

    if not slug:
        st.error("slug を入力してください。")
        return
    if any(a.slug == slug for a in articles):
        st.error(f"`{slug}` はすでに存在します。")
        return

    new_art = Article(
        slug=slug, sha="",
        title=title, date=str(Date.today()), lastmod=str(Date.today()),
        description=desc, tags=tags, error_code=ecode,
        service=svc, error_type=etype,
        components=[], related_services=[], top_queries=[],
        refresh_due=False, body=body,
    )
    errs = validate(new_art)
    for e in errs:
        st.warning(e)

    with st.spinner("GitHub にコミット中..."):
        try:
            client.put_file(
                f"content/posts/{slug}.md",
                serialize(new_art),
                f"feat: add {slug} article",
                sha=None,
            )
            st.success(f"`{slug}` を作成しました。GitHub Actions が自動デプロイします。")
            invalidate(f"articles_{client.repo}")
            for k in _NEW_KEYS:
                st.session_state.pop(k, None)
            st.rerun()
        except GitHubError as e:
            st.error(f"GitHub エラー: {e}")


# ─────────────────────────────────────────────────────────────────
# 既存記事編集
# ─────────────────────────────────────────────────────────────────

def _render_editor(client: GitHubClient, art: Article) -> None:
    cc = char_count(art)
    st.caption(f"slug: `{art.slug}` | 文字数: {cc} 文字 | SHA: `{art.sha[:8]}`")

    tab_fm, tab_body = st.tabs(["Front Matter", "本文 + プレビュー"])

    with tab_fm:
        with st.form("fm_form"):
            fm_title = st.text_input("title", value=art.title)
            fm_desc  = st.text_area("description", value=art.description, height=80)

            col1, col2 = st.columns(2)
            fm_date    = col1.text_input("date (YYYY-MM-DD)", value=art.date)
            fm_lastmod = col2.text_input("lastmod", value=art.lastmod)

            col3, col4 = st.columns(2)
            fm_service    = col3.text_input("service",    value=art.service)
            fm_error_type = col4.text_input("error_type", value=art.error_type)

            col5, col6 = st.columns(2)
            fm_error_code = col5.text_input("errorCode", value=art.error_code)
            fm_refresh    = col6.checkbox("refresh_due", value=art.refresh_due)

            fm_tags = st.text_input(
                "tags (カンマ区切り)", value=", ".join(art.tags)
            )
            fm_components = st.text_input(
                "components (カンマ区切り)", value=", ".join(art.components)
            )
            fm_related = st.text_input(
                "related_services (カンマ区切り)", value=", ".join(art.related_services)
            )
            fm_top_queries = st.text_area(
                "top_queries (1行1クエリ)", value="\n".join(art.top_queries), height=80
            )
            submitted = st.form_submit_button("FM を保存", type="primary")

        if submitted:
            updated = Article(
                slug             = art.slug,
                sha              = art.sha,
                title            = fm_title.strip(),
                date             = fm_date.strip(),
                lastmod          = fm_lastmod.strip() or str(Date.today()),
                description      = fm_desc.strip(),
                tags             = _split(fm_tags),
                error_code       = fm_error_code.strip(),
                service          = fm_service.strip(),
                error_type       = fm_error_type.strip(),
                components       = _split(fm_components),
                related_services = _split(fm_related),
                top_queries      = [q.strip() for q in fm_top_queries.splitlines() if q.strip()],
                refresh_due      = fm_refresh,
                body             = art.body,
            )
            _commit(client, updated, f"edit: update {art.slug} frontmatter")

    with tab_body:
        col_edit, col_prev = st.columns(2)

        with col_edit:
            st.subheader("Markdown 編集")
            new_body = st.text_area(
                "body", value=art.body, height=620,
                label_visibility="collapsed", key="body_editor",
            )
            col_save, col_stat = st.columns([1, 2])
            with col_save:
                if st.button("本文を保存", type="primary", use_container_width=True):
                    updated = Article(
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
                        refresh_due      = art.refresh_due,
                        body             = new_body,
                    )
                    _commit(client, updated, f"edit: update {art.slug} article")
            with col_stat:
                clean_count = char_count(Article(slug="", sha="", body=new_body))
                ok_mark = "✅" if clean_count >= 1500 else "⚠️"
                st.caption(f"{ok_mark} {clean_count} 文字（基準: 1500文字以上）")

        with col_prev:
            st.subheader("プレビュー")
            body_to_preview = st.session_state.get("body_editor", new_body)
            html = _render_body_html(body_to_preview)
            st.components.v1.html(html, height=640, scrolling=True)


def _commit(client: GitHubClient, art: Article, message: str) -> None:
    errs = validate(art)
    for e in errs:
        st.warning(e)

    with st.spinner("保存中..."):
        try:
            client.put_file(
                f"content/posts/{art.slug}.md",
                serialize(art),
                message,
                art.sha,
            )
            st.success(f"保存しました（`{message}`）")
            invalidate(f"articles_{client.repo}")
        except GitHubError as e:
            if e.status_code == 409:
                st.error("競合エラー: 別のコミットが先行しています。再読み込みしてください。")
            else:
                st.error(f"GitHub エラー: {e}")


def _split(text: str) -> list[str]:
    return [t.strip() for t in text.split(",") if t.strip()]
