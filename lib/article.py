"""Article モデル・パーサー・シリアライザー・バリデーター。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import Path

import yaml


@dataclass
class Article:
    slug:             str
    sha:              str
    title:            str = ""
    date:             str = ""
    lastmod:          str = ""
    description:      str = ""
    tags:             list[str] = field(default_factory=list)
    error_code:       str = ""
    service:          str = ""
    error_type:       str = ""
    components:       list[str] = field(default_factory=list)
    related_services: list[str] = field(default_factory=list)
    top_queries:      list[str] = field(default_factory=list)
    refresh_due:      bool = False
    body:             str = ""
    raw:              str = ""


def parse(content: str, slug: str, sha: str) -> Article:
    """Markdown 文字列を Article に変換する。"""
    art = Article(slug=slug, sha=sha, raw=content)

    fm_m = re.match(r'^---\n(.*?)\n---\s*\n', content, re.DOTALL)
    if not fm_m:
        art.body = content.strip()
        return art

    try:
        fm = yaml.safe_load(fm_m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}

    art.title            = fm.get("title", "")
    art.date             = str(fm.get("date", ""))
    art.lastmod          = str(fm.get("lastmod", ""))
    art.description      = fm.get("description", "")
    art.tags             = _to_list(fm.get("tags"))
    art.error_code       = str(fm.get("errorCode", ""))
    art.service          = fm.get("service", "")
    art.error_type       = str(fm.get("error_type", ""))
    art.components       = _to_list(fm.get("components"))
    art.related_services = _to_list(fm.get("related_services"))
    art.top_queries      = _to_list(fm.get("top_queries"))
    art.refresh_due      = bool(fm.get("refresh_due", False))
    art.body             = content[fm_m.end():].strip()
    return art


def serialize(art: Article) -> str:
    """Article を Markdown 文字列に変換する（既存フォーマット維持）。"""
    lines = ["---"]

    def s(key, val):
        if val:
            lines.append(f'{key}: "{str(val).replace(chr(34), chr(92)+chr(34))}"')

    def li(key, vals):
        if vals is not None:
            items = ", ".join(f'"{v}"' for v in vals)
            lines.append(f"{key}: [{items}]")

    def lb(key, vals):
        if vals:
            lines.append(f"{key}:")
            for v in vals:
                lines.append(f'- "{v}"')

    s("title",       art.title)
    s("date",        art.date or str(Date.today()))
    s("description", art.description)
    li("tags",       art.tags)
    s("errorCode",   art.error_code)
    if art.lastmod:
        s("lastmod", art.lastmod)
    s("service",     art.service)
    s("error_type",  art.error_type)
    li("components",       art.components)
    li("related_services", art.related_services)
    lb("top_queries",      art.top_queries)
    if art.refresh_due:
        lines.append("refresh_due: true")

    lines.append("---")
    return "\n".join(lines) + "\n\n" + art.body + "\n"


def validate(art: Article) -> list[str]:
    """バリデーションエラーリストを返す（空 = OK）。"""
    errors = []
    if not art.title:
        errors.append("title が未設定です")
    if not art.date:
        errors.append("date が未設定です")
    if not art.body:
        errors.append("本文が空です")

    # 文字数（URL・MD記号除外）
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', art.body)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'[`*#\[\]()>|_\-=~^]', ' ', text)
    text = re.sub(r'\s+', '', text)
    if len(text) < 1500:
        errors.append(f"本文が短すぎます（{len(text)} 文字 / 最低 1500 文字）")

    return errors


def char_count(art: Article) -> int:
    """有効文字数を返す。"""
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', art.body)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'[`*#\[\]()>|_\-=~^]', ' ', text)
    return len(re.sub(r'\s+', '', text))


def _to_list(val) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(v) for v in val]
    return [str(val)]
