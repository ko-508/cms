"""GitHub REST API クライアント。"""
from __future__ import annotations

import base64
import concurrent.futures
from typing import Optional
import requests


class GitHubError(Exception):
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code


class GitHubClient:
    BASE = "https://api.github.com"

    def __init__(self, token: str, repo: str, branch: str = "main"):
        self.token  = token
        self.repo   = repo
        self.branch = branch
        self._s     = requests.Session()
        self._s.headers.update({
            "Authorization":        f"token {token}",
            "Accept":               "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def _url(self, path: str) -> str:
        return f"{self.BASE}/{path}"

    def _check(self, resp: requests.Response) -> dict | list:
        if resp.status_code not in (200, 201):
            raise GitHubError(
                f"GitHub API {resp.status_code}: {resp.text[:300]}",
                resp.status_code,
            )
        return resp.json()

    # ── ファイル操作 ──────────────────────────────────────────────

    def get_file(self, path: str) -> tuple[str, str]:
        """(decoded_content, sha) を返す。"""
        resp = self._s.get(
            self._url(f"repos/{self.repo}/contents/{path}"),
            params={"ref": self.branch},
        )
        data = self._check(resp)
        if isinstance(data, list):
            raise GitHubError(f"{path} はディレクトリです", 400)
        content = base64.b64decode(data["content"]).decode("utf-8")
        return content, data["sha"]

    def put_file(
        self,
        path: str,
        content: str,
        message: str,
        sha: Optional[str] = None,
    ) -> dict:
        """ファイル作成 or 更新。更新時は sha 必須。"""
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        body: dict = {"message": message, "content": encoded, "branch": self.branch}
        if sha:
            body["sha"] = sha
        resp = self._s.put(self._url(f"repos/{self.repo}/contents/{path}"), json=body)
        return self._check(resp)

    def delete_file(self, path: str, message: str, sha: str) -> dict:
        resp = self._s.delete(
            self._url(f"repos/{self.repo}/contents/{path}"),
            json={"message": message, "sha": sha, "branch": self.branch},
        )
        return self._check(resp)

    def list_dir(self, path: str) -> list[dict]:
        """ディレクトリの内容一覧を返す。404 なら []。"""
        resp = self._s.get(
            self._url(f"repos/{self.repo}/contents/{path}"),
            params={"ref": self.branch},
        )
        if resp.status_code == 404:
            return []
        data = self._check(resp)
        return data if isinstance(data, list) else []

    # ── Git Tree / Blob API（バルクロード用）────────────────────

    def list_posts(self) -> list[dict]:
        """content/posts/*.md のファイルツリーを返す [{path, sha, size}]。"""
        resp = self._s.get(
            self._url(f"repos/{self.repo}/git/trees/{self.branch}"),
            params={"recursive": "1"},
        )
        data = self._check(resp)
        return [
            {"path": item["path"], "sha": item["sha"], "size": item.get("size", 0)}
            for item in data.get("tree", [])
            if item["path"].startswith("content/posts/")
            and item["path"].endswith(".md")
            and item.get("type") == "blob"
        ]

    def get_blob(self, sha: str) -> str:
        """blob SHA からファイル内容を取得する。"""
        resp = self._s.get(self._url(f"repos/{self.repo}/git/blobs/{sha}"))
        data = self._check(resp)
        return base64.b64decode(data["content"]).decode("utf-8")

    def load_all_posts(self, max_workers: int = 8) -> list[dict]:
        """全記事を並列取得して [{content, sha, path}] を返す。"""
        tree_items = self.list_posts()

        def _fetch(item):
            try:
                return {"content": self.get_blob(item["sha"]), "sha": item["sha"], "path": item["path"]}
            except Exception as e:
                return {"content": None, "sha": item["sha"], "path": item["path"], "error": str(e)}

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
            results = list(ex.map(_fetch, tree_items))
        return results

    # ── Workflow ──────────────────────────────────────────────────

    def trigger_workflow(self, workflow_file: str) -> bool:
        """workflow_dispatch イベントを発火する。成功なら True。"""
        resp = self._s.post(
            self._url(f"repos/{self.repo}/actions/workflows/{workflow_file}/dispatches"),
            json={"ref": self.branch},
        )
        return resp.status_code == 204

    def list_workflows(self) -> list[dict]:
        resp = self._s.get(self._url(f"repos/{self.repo}/actions/workflows"))
        if resp.status_code != 200:
            return []
        return resp.json().get("workflows", [])

    def get_rate_limit(self) -> dict:
        resp = self._s.get(self._url("rate_limit"))
        return resp.json().get("rate", {}) if resp.status_code == 200 else {}

    def test_connection(self) -> tuple[bool, str]:
        try:
            resp = self._s.get(self._url(f"repos/{self.repo}"))
            if resp.status_code == 200:
                d = resp.json()
                return True, f"接続成功: {d['full_name']} ({d['visibility']})"
            elif resp.status_code == 401:
                return False, "トークンが無効です"
            elif resp.status_code == 404:
                return False, f"リポジトリ '{self.repo}' が見つかりません"
            else:
                return False, f"HTTP {resp.status_code}"
        except Exception as e:
            return False, str(e)
