"""Claude Haiku による記事下書き生成。daily_publish.py と同一ロジック。"""
from __future__ import annotations

import re

import anthropic

# ── ツール → タグ マッピング ───────────────────────────────────────
TOOL_TAGS: dict[str, str] = {
    "docker_compose": "Docker Compose",
    "docker":         "Docker",
    "aws_s3":         "AWS S3",
    "aws_lambda":     "AWS Lambda",
    "aws":            "AWS",
    "firebase":       "Firebase",
    "github_actions": "GitHub Actions",
    "github_api":     "GitHub API",
    "openai_api":     "OpenAI API",
    "kubernetes":     "Kubernetes",
    "nginx":          "Nginx",
    "stripe":         "Stripe",
    "slack":          "Slack",
    "gcp":            "GCP",
    "podman":         "Podman",
    "minikube":       "Minikube",
    "azure":          "Azure",
    "supabase":       "Supabase",
    "vercel":         "Vercel",
    "terraform":      "Terraform",
    "ansible":        "Ansible",
    "gitlab":         "GitLab",
    "bitbucket":      "Bitbucket",
    "postman":        "Postman",
    "jenkins":        "Jenkins",
    "circleci":       "CircleCI",
    "prometheus":     "Prometheus",
    "grafana":        "Grafana",
    "datadog":        "Datadog",
    "shopify":        "Shopify",
    "zoom":           "Zoom",
    "chatwork":       "Chatwork",
    "freee":          "freee",
    "base":           "BASE",
}


def safe_slug(tool: str, code: str) -> str:
    name = f"{tool}_{code}".lower()
    return re.sub(r"[^a-z0-9_]", "_", name)


def extract_tags(slug: str) -> list[str]:
    for prefix, label in TOOL_TAGS.items():
        if slug.startswith(prefix):
            return [label]
    return []


# ── システムプロンプト（daily_publish.py と同一） ──────────────────
_SYSTEM_PROMPT = """\
あなたは「ErrorLog（errorlog.jp）」専任のテクニカルライターです。
日本人エンジニア向けに、HTTPエラーの原因と解決策を実用的に解説する記事を執筆します。

## 必須セクション（この順番で記述）

### 1. エラーの概要（H2）
このエラーの公式な意味と、対象ツールでの典型的な発生状況を2〜3文で説明する。

### 2. 実際のエラーメッセージ例（H2）
対象ツールが実際に出力するエラーログ・JSONレスポンス・コンソール出力をコードブロックで1〜2個示す。

### 3. よくある原因と解決手順（H2）
原因ごとに「### 原因N：〇〇」(H3)で区切り、各原因に必ず以下のセットを含める:
- なぜ発生するかの説明
- Before/Afterコード対比（下記の**厳密な形式**で記述すること）:

**Before（エラーが起きるコード）：**

```言語名
# エラーが発生するコードや設定
```

**After（修正後）：**

```言語名
# 修正後のコードや設定
```

原因は最低3つ挙げる。

### 4. ツール固有の注意点（H2）
ツールの特性に応じた深掘りを記述する（サービス・設定ごとのパターン）。

### 5. それでも解決しない場合（H2）
確認すべきログの場所・デバッグコマンド・公式ドキュメントへの参照。

## 品質要件
- 全体で1500文字以上（日本語本文のみ。マークダウン記号・URL・コードは除いてカウント）
- H1タイトルは含めない
- コードブロックには必ず言語名を指定（bash, json, yaml, python, javascript等）
- プレースホルダーは `<your-xxx>` 形式
- ですます調・断定的に書く
- ふりがな補足は不要（「デプロイ（展開）」のような自明な言い換えは書かない）
- 「まとめ」セクションは不要
- 末尾に必ず以下の免責事項フッターを付ける:

---

*免責事項：本記事の内容は、執筆時点の公開情報をもとに作成したものです。ソフトウェアの仕様は予告なく変更されることがあります。最新の情報は各ツールの公式サポートページをご確認ください。本記事の情報を利用した結果生じたいかなる損害についても、著者および運営者は責任を負いかねます。*

記事本文のみ出力してください。前置きは不要です。"""


def generate_draft(row: dict, api_key: str) -> dict:
    """
    queue.csv の1行から記事下書きを生成する。

    Returns:
        slug, title, description, service, error_type, error_code, tags, body
    """
    tool    = row["tool"].strip()
    code    = row["status_code"].strip()
    meaning = row["official_meaning"].strip()
    causes  = [c.strip() for c in row.get("causes", "").split("|") if c.strip()]
    solns   = [s.strip() for s in row.get("solutions", "").split("|") if s.strip()]

    slug  = safe_slug(tool, code)
    title = f"{tool} の {code} エラー：原因と解決策"
    meaning_clean = meaning.rstrip("。．")
    if len(meaning_clean) > 60:
        meaning_clean = meaning_clean[:60].rstrip("。．、,")
    description = f"{meaning_clean}。{tool} {code} エラーの原因と解決策を解説します。"
    tags = extract_tags(slug)

    causes_text = "\n".join(f"- {c}" for c in causes)
    solns_text  = "\n".join(f"{i+1}. {s}" for i, s in enumerate(solns))

    user_prompt = (
        f"以下の情報をもとに **{tool} の {code} エラー** の解説記事を書いてください。\n\n"
        f"- ツール: {tool}\n"
        f"- エラーコード: {code}\n"
        f"- 公式の意味: {meaning}\n"
        f"- よくある原因:\n{causes_text}\n"
        f"- 解決策:\n{solns_text}"
    )

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=3000,
        system=[{
            "type": "text",
            "text": _SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{"role": "user", "content": user_prompt}],
    )
    body = message.content[0].text

    return {
        "slug":        slug,
        "title":       title,
        "description": description,
        "service":     tool,
        "error_type":  code,
        "error_code":  code,
        "tags":        ", ".join(tags),
        "body":        body,
    }
