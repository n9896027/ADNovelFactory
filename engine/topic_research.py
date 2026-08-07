#!/usr/bin/env python3
"""Public-metadata topic research for ADNovelFactory.

The collector deliberately avoids chapter pages and does not persist source HTML or
book blurbs. It turns a bounded public ranking snapshot into auditable metadata and
local statistics that can inform, but never prove, demand or profitability.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import math
import os
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request


SCHEMA_VERSION = 2
SOURCE_ID = "qimao_public_rankings"
SOURCE_LABEL = "七猫中文网公开榜单"
SOURCE_HOST = "www.qimao.com"
CACHE_SECONDS = 30 * 60
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_PER_SOURCE = 20
REQUEST_DELAY_SECONDS = 0.12
MIN_MATRIX_COVERAGE = 0.75
ALLOWED_CHANNELS = {"boy": "男频", "girl": "女频"}
ALLOWED_RANKINGS = {
    "new": "新书榜",
    "hot": "大热榜",
    "over": "完结榜",
    "collect": "收藏榜",
    "update": "更新榜",
}
ALLOWED_PERIODS = {"date": "日榜", "month": "月榜"}
ALLOWED_SCOPES = {"single": "单榜", "channel": "频道全榜", "site": "全站全榜"}
RANKING_PERIODS = {
    "new": ("date", "month"),
    "hot": ("date", "month"),
    "over": ("date", "month"),
    "collect": ("date",),
    "update": ("date",),
}

TITLE_SIGNALS = {
    "身份反差": ("杂役", "保安", "赘婿", "女婿", "少主", "掌门", "师尊", "奶爸", "大佬"),
    "开局机制": ("开局", "重生", "穿越", "下山", "出狱", "退婚", "闪婚"),
    "金手指": ("系统", "签到", "模拟器", "戒指", "托梦", "面板", "空间", "读心"),
    "强冲突": ("复仇", "逆袭", "斩神", "灭门", "无敌", "狠人", "杀"),
    "题材场景": ("都市", "乱世", "末世", "高武", "玄幻", "诡异", "年代", "七零", "八零"),
    "疑问钩子": ("？", "怎么", "为什么", "竟然", "偏要", "非要"),
}


def snapshot_path(project_dir: str) -> str:
    return os.path.join(project_dir, "S-1_market_research.json")


def report_path(project_dir: str) -> str:
    return os.path.join(project_dir, "S-1_market_research.md")


def candidates_path(project_dir: str) -> str:
    return os.path.join(project_dir, "S-1_topic_candidates.json")


def candidates_report_path(project_dir: str) -> str:
    return os.path.join(project_dir, "S-1_topic_candidates.md")


def _atomic_json(path: str, value: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)


def _atomic_text(path: str, value: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(value.rstrip() + "\n")
    os.replace(tmp, path)


def load_snapshot(project_dir: str) -> dict:
    try:
        with open(snapshot_path(project_dir), encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def load_candidates(project_dir: str) -> dict:
    try:
        with open(candidates_path(project_dir), encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _classes(attrs) -> set[str]:
    return set(dict(attrs).get("class", "").split())


def _clean_text(value: str) -> str:
    return " ".join((value or "").replace("\xa0", " ").split())


class _QimaoRankParser(HTMLParser):
    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    FIELD_CLASSES = {
        "rank-number": "rank",
        "s-book-title": "title",
        "s-book-info": "info",
        "s-book-update": "update",
        "rank-tag": "rank_tag",
        "rank-num": "heat_number",
        "rank-unit": "heat_unit",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self.current: dict | None = None
        self.stack: list[str | None] = []
        self.li_depth = 0

    def handle_starttag(self, tag, attrs):
        classes = _classes(attrs)
        if tag == "li" and "rank-list-item" in classes and self.current is None:
            self.current = {"info": [], "update": [], "rank_tag": []}
            self.li_depth = len(self.stack) + 1
        inherited = self.stack[-1] if self.stack else None
        field = inherited
        for class_name, candidate in self.FIELD_CLASSES.items():
            if class_name in classes:
                field = candidate
                break
        if tag not in self.VOID_TAGS:
            self.stack.append(field)
        if self.current is None:
            return
        attrs_dict = dict(attrs)
        if field == "title" and tag == "a":
            href = attrs_dict.get("href", "")
            if href.startswith("https://www.qimao.com/shuku/"):
                self.current["url"] = href
                match = re.search(r"/shuku/(\d+)/", href)
                if match:
                    self.current["book_id"] = match.group(1)
        if tag == "img" and not self.current.get("cover_url"):
            src = attrs_dict.get("src", "")
            if src.startswith("https://"):
                self.current["cover_url"] = src

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.current is None or not self.stack:
            return
        value = _clean_text(data)
        if not value:
            return
        field = self.stack[-1]
        if field in ("info", "update", "rank_tag"):
            self.current[field].append(value)
        elif field:
            self.current[field] = (self.current.get(field, "") + value).strip()

    def handle_endtag(self, tag):
        depth = len(self.stack)
        if self.stack:
            self.stack.pop()
        if tag == "li" and self.current is not None and depth == self.li_depth:
            item = _finalize_item(self.current)
            if item:
                self.items.append(item)
            self.current = None
            self.li_depth = 0


def _heat_value(number: str, unit: str) -> int:
    try:
        value = float(number)
    except (TypeError, ValueError):
        return 0
    multiplier = 100_000_000 if "亿" in (unit or "") else 10_000 if "万" in (unit or "") else 1
    return int(value * multiplier)


def _word_value(label: str) -> int:
    match = re.search(r"([\d.]+)\s*(万)?字", label or "")
    if not match:
        return 0
    value = float(match.group(1))
    return int(value * (10_000 if match.group(2) else 1))


def _finalize_item(raw: dict) -> dict:
    title = _clean_text(raw.get("title", ""))
    if not title or not raw.get("book_id"):
        return {}
    info = [_clean_text(item) for item in raw.get("info", []) if _clean_text(item)]
    word_label = next((item for item in info if re.search(r"[\d.]+\s*(?:万)?字", item)), "")
    status = next((item for item in info if "连载" in item or "完结" in item), "")
    descriptive = [item for item in info if item not in (word_label, status)]
    author = descriptive[0] if descriptive else ""
    category = descriptive[1] if len(descriptive) > 1 else "未分类"
    subcategory = descriptive[2] if len(descriptive) > 2 else ""
    update_text = _clean_text(" ".join(raw.get("update", [])))
    date_match = re.search(r"20\d\d-\d\d-\d\d(?:\s+\d\d:\d\d:\d\d)?", update_text)
    heat_number = _clean_text(raw.get("heat_number", ""))
    heat_unit = _clean_text(raw.get("heat_unit", ""))
    try:
        rank = int(re.sub(r"\D", "", raw.get("rank", "")) or 0)
    except ValueError:
        rank = 0
    return {
        "rank": rank,
        "book_id": str(raw.get("book_id", "")),
        "title": title,
        "author": author,
        "category": category,
        "subcategory": subcategory,
        "status": status,
        "word_count_label": word_label,
        "word_count": _word_value(word_label),
        "heat_label": (heat_number + heat_unit).strip(),
        "heat": _heat_value(heat_number, heat_unit),
        "rank_tag": _clean_text(" ".join(raw.get("rank_tag", []))),
        "updated_at": date_match.group(0) if date_match else "",
        "url": raw.get("url", ""),
        "cover_url": raw.get("cover_url", ""),
    }


def parse_rank_html(html: str, limit: int = 20) -> list[dict]:
    parser = _QimaoRankParser()
    parser.feed(html or "")
    parser.close()
    items = [item for item in parser.items if item.get("rank", 0) > 0]
    items.sort(key=lambda item: item["rank"])
    return items[:max(1, min(int(limit or 20), MAX_PER_SOURCE))]


def _safe_params(channel: str, ranking: str, period: str, limit: int,
                 scope: str = "channel") -> tuple[str, str, str, int, str]:
    channel = str(channel or "boy").strip().lower()
    ranking = str(ranking or "new").strip().lower()
    period = str(period or "date").strip().lower()
    scope = str(scope or "channel").strip().lower()
    if channel not in ALLOWED_CHANNELS:
        raise ValueError("频道只允许 boy/girl。")
    if ranking not in ALLOWED_RANKINGS:
        raise ValueError("榜单不在允许范围内。")
    if period not in ALLOWED_PERIODS:
        raise ValueError("周期只允许 date/month。")
    if scope not in ALLOWED_SCOPES:
        raise ValueError("扫描范围只允许 single/channel/site。")
    if scope == "single" and period not in RANKING_PERIODS[ranking]:
        raise ValueError(f"{ALLOWED_RANKINGS[ranking]}只提供日榜。")
    return channel, ranking, period, max(5, min(int(limit or 20), MAX_PER_SOURCE)), scope


def ranking_url(channel: str, ranking: str, period: str) -> str:
    channel, ranking, period, _, _ = _safe_params(channel, ranking, period, 20, "single")
    return f"https://{SOURCE_HOST}/paihang/{channel}/{ranking}/{period}/"


def _collection_queries(channel: str, ranking: str, period: str, scope: str) -> list[tuple[str, str, str]]:
    if scope == "single":
        return [(channel, ranking, period)]
    channels = tuple(ALLOWED_CHANNELS) if scope == "site" else (channel,)
    return [
        (candidate_channel, candidate_ranking, candidate_period)
        for candidate_channel in channels
        for candidate_ranking, periods in RANKING_PERIODS.items()
        for candidate_period in periods
    ]


def _source_id(channel: str, ranking: str, period: str) -> str:
    return f"{channel}:{ranking}:{period}"


def _source_descriptor(channel: str, ranking: str, period: str) -> dict:
    return {
        "id": _source_id(channel, ranking, period),
        "label": f"{ALLOWED_CHANNELS[channel]} / {ALLOWED_RANKINGS[ranking]} / {ALLOWED_PERIODS[period]}",
        "url": ranking_url(channel, ranking, period),
        "channel": channel,
        "ranking": ranking,
        "period": period,
    }


class _QimaoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != SOURCE_HOST:
            raise urllib.error.HTTPError(req.full_url, code, "拒绝跨站榜单重定向。", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_html(url: str, timeout: int = 20) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != SOURCE_HOST:
        raise ValueError("只允许访问固定的七猫 HTTPS 榜单地址。")
    request = urllib.request.Request(url, headers={
        "User-Agent": "ADNovelFactory/1.0 topic-research (+https://github.com/n9896027/ADNovelFactory)",
        "Accept": "text/html,application/xhtml+xml",
    })
    opener = urllib.request.build_opener(_QimaoRedirectHandler())
    with opener.open(request, timeout=max(5, min(int(timeout or 20), 30))) as response:
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type.lower():
            raise RuntimeError("榜单返回的不是 HTML 页面。")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RuntimeError("榜单页面超过 4MB 安全上限。")
    return raw.decode("utf-8", "ignore")


def _merge_observations(observations: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for observation in observations:
        source = observation["source"]
        for item in observation["entries"]:
            key = str(item.get("book_id") or _clean_text(item.get("title", "")).lower())
            if not key:
                continue
            appearance = {
                "source_id": source["id"],
                "source_label": source["label"],
                "channel": source["channel"],
                "ranking": source["ranking"],
                "period": source["period"],
                "rank": int(item.get("rank") or 0),
                "heat": int(item.get("heat") or 0),
            }
            if key not in merged:
                merged[key] = dict(item)
                merged[key]["appearances"] = [appearance]
                continue
            current = merged[key]
            current["appearances"].append(appearance)
            if int(item.get("heat") or 0) > int(current.get("heat") or 0):
                current["heat"] = int(item.get("heat") or 0)
                current["heat_label"] = item.get("heat_label", "")
            ranks = [int(row.get("rank") or 0) for row in current["appearances"] if int(row.get("rank") or 0) > 0]
            current["rank"] = min(ranks) if ranks else int(current.get("rank") or 0)
            if int(item.get("word_count") or 0) > int(current.get("word_count") or 0):
                current["word_count"] = int(item.get("word_count") or 0)
                current["word_count_label"] = item.get("word_count_label", "")
            if str(item.get("updated_at") or "") > str(current.get("updated_at") or ""):
                current["updated_at"] = item.get("updated_at", "")
    for item in merged.values():
        item["appearance_count"] = len(item.get("appearances") or [])
        item["best_rank"] = int(item.get("rank") or 0)
    return sorted(
        merged.values(),
        key=lambda item: (
            -int(item.get("appearance_count") or 0),
            -int(item.get("heat") or 0),
            int(item.get("best_rank") or 9999),
            str(item.get("title") or ""),
        ),
    )


def _stats(entries: list[dict], observations: list[dict] | None = None) -> dict:
    observations = observations or []
    genre_counter = Counter(item.get("category") or "未分类" for item in entries)
    subgenre_counter = Counter(item.get("subcategory") or "未分类" for item in entries)
    heat_by_genre: dict[str, list[int]] = defaultdict(list)
    for item in entries:
        heat_by_genre[item.get("category") or "未分类"].append(int(item.get("heat") or 0))
    total_heat = sum(int(item.get("heat") or 0) for item in entries)
    top3_heat = sum(sorted((int(item.get("heat") or 0) for item in entries), reverse=True)[:3])
    word_counts = [int(item.get("word_count") or 0) for item in entries if int(item.get("word_count") or 0) > 0]
    china_today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    title_signal_counts = {
        label: sum(1 for item in entries if any(token in item.get("title", "") for token in tokens))
        for label, tokens in TITLE_SIGNALS.items()
    }
    genres = []
    for name, count in genre_counter.most_common():
        heats = heat_by_genre.get(name, [])
        genres.append({
            "name": name,
            "count": count,
            "share": round(count / max(1, len(entries)), 4),
            "average_heat": round(sum(heats) / max(1, len(heats))),
        })
    return {
        "sample_size": len(entries),
        "observation_count": sum(len(item.get("entries") or []) for item in observations) or len(entries),
        "source_count": len(observations) or (1 if entries else 0),
        "cross_list_books": sum(1 for item in entries if int(item.get("appearance_count") or 1) > 1),
        "cross_list_share": round(
            sum(1 for item in entries if int(item.get("appearance_count") or 1) > 1) / max(1, len(entries)), 4
        ),
        "genres": genres,
        "subgenres": [
            {"name": name, "count": count, "share": round(count / max(1, len(entries)), 4)}
            for name, count in subgenre_counter.most_common()
        ],
        "total_heat": total_heat,
        "top3_heat_share": round(top3_heat / total_heat, 4) if total_heat else 0.0,
        "median_word_count": int(statistics.median(word_counts)) if word_counts else 0,
        "updated_today": sum(1 for item in entries if str(item.get("updated_at", "")).startswith(china_today)),
        "title_signals": title_signal_counts,
        "sources": [
            {
                "id": item["source"]["id"],
                "label": item["source"]["label"],
                "count": len(item.get("entries") or []),
            }
            for item in observations
        ],
    }


def snapshot_report(snapshot: dict) -> str:
    stats = snapshot.get("stats") or {}
    entries = snapshot.get("entries") or []
    genre_lines = [
        f"- {item.get('name')}：{item.get('count')} 本（{float(item.get('share') or 0) * 100:.0f}%），平均热度 {int(item.get('average_heat') or 0):,}"
        for item in (stats.get("genres") or [])
    ] or ["- 无可用分类数据"]
    signal_lines = [
        f"- {name}：{count} 本"
        for name, count in (stats.get("title_signals") or {}).items() if int(count or 0) > 0
    ] or ["- 未命中预置标题信号"]
    source_lines = []
    for source in snapshot.get("sources") or [snapshot.get("source") or {}]:
        if source.get("error"):
            source_lines.append(f"- 失败：{source.get('label')}（{source.get('error')}）")
        else:
            source_lines.append(f"- {source.get('label')}：{int(source.get('entry_count') or 0)} 条 · {source.get('url', '')}")
    rows = [
        "| 最佳排名 | 跨榜 | 书名 | 分类 | 字数 | 最高热度 | 更新 |",
        "| ---: | ---: | --- | --- | ---: | ---: | --- |",
    ]
    for item in entries:
        title = str(item.get("title") or "").replace("|", "｜")
        category = " / ".join(filter(None, [item.get("category"), item.get("subcategory")]))
        rows.append(
            f"| {item.get('best_rank', item.get('rank'))} | {item.get('appearance_count', 1)} | [{title}]({item.get('url')}) | {category} | "
            f"{item.get('word_count_label') or '-'} | {item.get('heat_label') or '-'} | {item.get('updated_at') or '-'} |"
        )
    source = snapshot.get("source") or {}
    return f"""# S-1 选题市场快照

- 来源：{source.get('label', SOURCE_LABEL)}
- 范围：{snapshot.get('scope_label', '单榜')}
- 榜单：{snapshot.get('channel_label')} / {snapshot.get('ranking_label')} / {snapshot.get('period_label')}
- 采集时间：{snapshot.get('fetched_at')}
- 去重样本：{len(entries)} 本
- 榜单观察：{int(stats.get('observation_count') or len(entries))} 条 / {int(stats.get('source_count') or 1)} 个榜单
- 跨榜出现：{int(stats.get('cross_list_books') or 0)} 本（{float(stats.get('cross_list_share') or 0) * 100:.1f}%）

> 边界：本报告只保存公开榜单元数据，不抓取正文、不保存简介或原始网页。榜单快照反映可见排名，不等于真实需求、签约概率或收益证明。

## 数据源

{chr(10).join(source_lines) or '- 无可用数据源'}

## 题材分布

{chr(10).join(genre_lines)}

## 标题信号

{chr(10).join(signal_lines)}

## 节奏观察

- 榜单头部 3 本热度占比：{float(stats.get('top3_heat_share') or 0) * 100:.1f}%
- 样本字数中位数：{int(stats.get('median_word_count') or 0):,} 字
- 今日更新：{int(stats.get('updated_today') or 0)} / {len(entries)} 本

## 样本明细

{chr(10).join(rows)}
"""


def collect(project_dir: str, channel: str = "boy", ranking: str = "new",
            period: str = "date", limit: int = 20, scope: str = "channel",
            force: bool = False, html_override: str | None = None,
            html_overrides: dict[str, str] | None = None) -> dict:
    if not project_dir:
        raise ValueError("选题调研需要项目目录。")
    channel, ranking, period, limit, scope = _safe_params(channel, ranking, period, limit, scope)
    queries = _collection_queries(channel, ranking, period, scope)
    primary_url = ranking_url(*queries[0])
    cached = load_snapshot(project_dir)
    expected_period = period if scope == "single" else "all"
    same_query = (
        cached.get("scope", "single") == scope and cached.get("channel") == ("all" if scope == "site" else channel)
        and cached.get("ranking") == (ranking if scope == "single" else "all")
        and cached.get("period") == expected_period and int(cached.get("requested_limit") or 0) == limit
    )
    if not force and same_query and time.time() - float(cached.get("fetched_unix") or 0) < CACHE_SECONDS:
        return {"snapshot": cached, "report": snapshot_report(cached), "cached": True}
    observations = []
    sources = []
    html_overrides = html_overrides or {}
    for index, query in enumerate(queries):
        source = _source_descriptor(*query)
        try:
            if source["id"] in html_overrides:
                html = html_overrides[source["id"]]
            elif html_override is not None:
                html = html_override
            else:
                if index:
                    time.sleep(REQUEST_DELAY_SECONDS)
                html = _fetch_html(source["url"])
            source_entries = parse_rank_html(html, limit=limit)
            if len(source_entries) < min(5, limit):
                raise RuntimeError(f"只解析到 {len(source_entries)} 本")
            source["entry_count"] = len(source_entries)
            observations.append({"source": source, "entries": source_entries})
        except Exception as exc:
            source["entry_count"] = 0
            source["error"] = _clean_text(str(exc))[:240]
        sources.append(source)
    required = 1 if scope == "single" else math.ceil(len(queries) * MIN_MATRIX_COVERAGE)
    if len(observations) < required:
        raise RuntimeError(
            f"多榜扫描只完成 {len(observations)}/{len(queries)} 个榜单，低于 {required} 个安全下限，未覆盖旧快照。"
        )
    entries = _merge_observations(observations)
    if len(entries) < min(5, limit):
        raise RuntimeError(f"去重后仅得到 {len(entries)} 本，页面结构可能已变更，未覆盖旧快照。")
    now = datetime.now(timezone.utc)
    aggregate_source = {
        "id": SOURCE_ID,
        "label": SOURCE_LABEL,
        "url": primary_url if scope == "single" else f"https://{SOURCE_HOST}/paihang/",
    }
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "source": aggregate_source,
        "sources": sources,
        "scope": scope,
        "scope_label": ALLOWED_SCOPES[scope],
        "channel": "all" if scope == "site" else channel,
        "channel_label": "男频 + 女频" if scope == "site" else ALLOWED_CHANNELS[channel],
        "ranking": ranking if scope == "single" else "all",
        "ranking_label": ALLOWED_RANKINGS[ranking] if scope == "single" else "5 类榜单",
        "period": period if scope == "single" else "all",
        "period_label": ALLOWED_PERIODS[period] if scope == "single" else "日榜 + 月榜（可用项）",
        "requested_limit": limit,
        "fetched_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "fetched_unix": time.time(),
        "entries": entries,
        "stats": _stats(entries, observations),
        "policy": {
            "metadata_only": True,
            "stores_raw_html": False,
            "stores_blurbs": False,
            "stores_chapters": False,
            "interpretation": "ranking_snapshot_not_demand_or_profit_proof",
            "minimum_source_coverage": MIN_MATRIX_COVERAGE,
        },
    }
    report = snapshot_report(snapshot)
    _atomic_json(snapshot_path(project_dir), snapshot)
    _atomic_text(report_path(project_dir), report)
    for stale_path in (candidates_path(project_dir), candidates_report_path(project_dir)):
        try:
            os.remove(stale_path)
        except FileNotFoundError:
            pass
    return {"snapshot": snapshot, "report": report, "cached": False}


def save_candidates(project_dir: str, snapshot: dict, candidates: list[dict], model: str, provider: str) -> dict:
    value = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source_snapshot": {
            "source": (snapshot.get("source") or {}).get("id", SOURCE_ID),
            "fetched_at": snapshot.get("fetched_at", ""),
            "channel": snapshot.get("channel", ""),
            "ranking": snapshot.get("ranking", ""),
            "period": snapshot.get("period", ""),
            "scope": snapshot.get("scope", "single"),
            "sample_size": int((snapshot.get("stats") or {}).get("sample_size") or 0),
            "observation_count": int((snapshot.get("stats") or {}).get("observation_count") or 0),
        },
        "model": model,
        "provider": provider,
        "candidates": candidates,
        "policy": {
            "metadata_only": True,
            "requires_human_selection": True,
            "no_source_text_reproduction": True,
        },
    }
    lines = [
        "# S-1 选题候选", "",
        f"- 生成时间：{value['generated_at']}",
        f"- 数据快照：{snapshot.get('channel_label')} / {snapshot.get('ranking_label')} / {snapshot.get('period_label')}",
        "", "> 候选只是立项假设，不代表流量、签约或收益承诺；采用后仍需在 S0 人工确认。", "",
    ]
    for index, candidate in enumerate(candidates, 1):
        lines.extend([
            f"## {index}. {candidate.get('title', '未命名候选')}", "",
            f"- 核心钩子：{candidate.get('core_hook', '')}",
            f"- 频道/类型：{candidate.get('audience_channel', '')} / {candidate.get('primary_genre', '')}",
            f"- 主角反差：{candidate.get('protagonist', '')} / {candidate.get('contrast', '')}",
            f"- 机制：{candidate.get('mechanism', '')}",
            f"- 差异化：{candidate.get('differentiation', '')}",
            f"- 种子：{candidate.get('seed', '')}", "",
            "### 前三章承诺", "",
            *[f"- {item}" for item in candidate.get("opening_plan", [])[:3]], "",
            "### 依据与风险", "",
            *[f"- 依据：{item}" for item in candidate.get("evidence", [])[:4]],
            *[f"- 风险：{item}" for item in candidate.get("risks", [])[:4]], "",
        ])
    report = "\n".join(lines).rstrip() + "\n"
    _atomic_json(candidates_path(project_dir), value)
    _atomic_text(candidates_report_path(project_dir), report)
    return {"value": value, "report": report}
