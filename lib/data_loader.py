"""各種 JSON / CSV データファイルのローダー（セッションキャッシュ付き）。"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

from cms.lib.github_client import GitHubClient, GitHubError
from cms.lib.article import Article, parse

CACHE_TTL = 300  # 5分


# ── キャッシュユーティリティ ───────────────────────────────────────

def _cached(key: str, loader, ttl: int = CACHE_TTL) -> Any:
    ts_key = f"{key}__ts"
    now    = datetime.now().timestamp()
    if (
        key in st.session_state
        and st.session_state.get(ts_key, 0) + ttl > now
    ):
        return st.session_state[key]
    data = loader()
    st.session_state[key]    = data
    st.session_state[ts_key] = now
    return data


def invalidate(*prefixes: str) -> None:
    """指定プレフィックスのキャッシュを失効させる（指定なしで全削除）。"""
    keys = list(st.session_state.keys())
    for k in keys:
        if not prefixes or any(k.startswith(p) for p in prefixes):
            if k.endswith("__ts"):
                st.session_state[k] = 0


def _get_json(client: GitHubClient, path: str, default=None) -> Any:
    try:
        content, _ = client.get_file(path)
        return json.loads(content)
    except GitHubError as e:
        if e.status_code == 404:
            return default
        raise
    except Exception:
        return default


# ── データファイルローダー ─────────────────────────────────────────

def load_search_queries(client: GitHubClient) -> dict:
    """data/search_queries.json → {slug: {top_queries, avg_ctr, avg_position}}"""
    return _cached("sq", lambda: _get_json(client, "data/search_queries.json", {}))


def load_rewrite_priority(client: GitHubClient) -> list[dict]:
    """scripts/rewrite_priority.json → [{title, slug, priority_score, ...}]"""
    data = _cached("rp", lambda: _get_json(client, "scripts/rewrite_priority.json", []))
    return data if isinstance(data, list) else []


def load_content_gap_candidates(client: GitHubClient) -> list[dict]:
    """scripts/content_gap_candidates.json → [{query, score, suggested_title, ...}]"""
    data = _cached("cgc", lambda: _get_json(client, "scripts/content_gap_candidates.json", []))
    return data if isinstance(data, list) else []


def load_content_gap(client: GitHubClient) -> dict:
    """data/content_gap.json → {summary, uncovered, partial}"""
    return _cached("cgap", lambda: _get_json(client, "data/content_gap.json", {
        "summary": {"total_queries": 0, "covered": 0, "partial": 0,
                    "uncovered": 0, "coverage_rate": 0.0}
    }))


def load_rewrite_experiments(client: GitHubClient) -> dict:
    """data/rewrite_experiments.json → {generated_at, experiments: [...]}"""
    return _cached("rexp", lambda: _get_json(
        client, "data/rewrite_experiments.json", {"experiments": []}
    ))


def load_incident_flags(client: GitHubClient) -> list[dict]:
    """scripts/incident_flags.json → [{service, keywords, detected_at, ...}]"""
    for path in ("scripts/incident_flags.json", "data/incident_flags.json"):
        data = _cached(f"inc_{path.replace('/', '_')}", lambda p=path: _get_json(client, p, None))
        if data is not None:
            return data if isinstance(data, list) else []
    return []


def load_weekly_reports(client: GitHubClient) -> list[dict]:
    """reports/ga4/weekly_report_*.json を最大4件返す（新しい順）。"""
    def _load():
        items = client.list_dir("reports/ga4")
        report_files = sorted(
            [f for f in items if f.get("name", "").startswith("weekly_report_")],
            key=lambda x: x.get("name", ""),
            reverse=True,
        )[:4]
        reports = []
        for f in report_files:
            try:
                content, _ = client.get_file(f"reports/ga4/{f['name']}")
                reports.append(json.loads(content))
            except Exception:
                pass
        return reports
    return _cached("weekly_reports", _load)


def load_queue_csv(client: GitHubClient) -> tuple[list[dict], str | None]:
    """(rows, sha) を返す。404 なら ([], None)。"""
    def _load():
        try:
            content, sha = client.get_file("scripts/queue.csv")
            reader = csv.DictReader(io.StringIO(content))
            return list(reader), sha
        except GitHubError as e:
            if e.status_code == 404:
                return [], None
            raise
    return _cached("queue", _load)


def save_queue_csv(
    client: GitHubClient,
    rows: list[dict],
    sha: str | None,
    fieldnames: list[str],
) -> bool:
    """queue.csv を保存し、キャッシュを無効化する。"""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    try:
        client.put_file(
            "scripts/queue.csv",
            out.getvalue(),
            "cms: add article candidate to queue",
            sha,
        )
        invalidate("queue")
        return True
    except Exception as e:
        st.error(f"queue.csv 保存エラー: {e}")
        return False


# ── 記事一括ロード ──────────────────────────────────────────────────

def load_all_articles(client: GitHubClient, force: bool = False) -> list[Article]:
    """全記事を並列取得して Article リストを返す（5分キャッシュ）。"""
    cache_key = f"articles_{client.repo}_{client.branch}"
    ts_key    = f"{cache_key}__ts"

    if not force:
        if (
            cache_key in st.session_state
            and st.session_state.get(ts_key, 0) + CACHE_TTL > datetime.now().timestamp()
        ):
            return st.session_state[cache_key]

    with st.spinner(f"記事を読み込んでいます..."):
        raw_list = client.load_all_posts()

    articles = []
    for item in raw_list:
        if item.get("content"):
            slug = Path(item["path"]).stem
            articles.append(parse(item["content"], slug, item["sha"]))

    st.session_state[cache_key] = articles
    st.session_state[ts_key]    = datetime.now().timestamp()
    return articles
