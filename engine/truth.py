#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
真相档案（M2-D）—— 唯一共享记忆库，多 agent 的"单一事实源"。

治多 agent 整合不了的根：所有角色读同一份事实、改它带影响范围，杜绝各写各的、
人物/设定前后漂移。M2 先落最小可用版：分类事实条目 + 影响范围标记。

存 <project_dir>/truth.json：
  { "facts": [ <fact>, ... ], "version": N }

一条事实（fact）：
  id        自增字符串
  category  world(世界规则) / character(人物) / seed(伏笔坑) / timeline(时间线) / other
  key       简短标识（人物名 / 规则名 / 坑编号）
  value     事实内容
  source    哪个角色/哪层写入的（chief_writer / architect …）
  chapters  涉及章节（list，空=全局）—— 改这条事实时，这些章节需重审（影响范围）
"""
import os, json, time

CATEGORIES = ["world", "character", "character_state", "seed", "timeline", "style", "other"]


def truth_path(project_dir: str) -> str:
    return os.path.join(project_dir, "truth.json")


def load_truth(project_dir: str) -> dict:
    p = truth_path(project_dir)
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                return normalize_truth(json.load(f))
        except Exception:
            pass
    return normalize_truth({})


def normalize_truth(truth: dict) -> dict:
    if not isinstance(truth, dict):
        truth = {}
    truth.setdefault("facts", [])
    truth.setdefault("conflicts", [])
    truth.setdefault("chapters", {})
    truth["version"] = max(int(truth.get("version", 1) or 1), 2)
    if not isinstance(truth["facts"], list):
        truth["facts"] = []
    if not isinstance(truth["conflicts"], list):
        truth["conflicts"] = []
    if not isinstance(truth["chapters"], dict):
        truth["chapters"] = {}
    truth["facts"] = _compact_retry_duplicates(truth["facts"])
    return truth


def _compact_retry_duplicates(facts: list) -> list:
    """Collapse same-key facts re-extracted from the same chapter after retries."""
    compacted = []
    for raw in facts:
        if not isinstance(raw, dict):
            continue
        category = raw.get("category") if raw.get("category") in CATEGORIES else "other"
        key = _clean(raw.get("key"))
        value = _clean(raw.get("value"))
        chapters = _chapters(raw.get("chapters"))
        match = next((item for item in compacted
                      if item.get("category") == category and item.get("key") == key
                      and (item.get("value") == value
                           or bool(set(_chapters(item.get("chapters"))) & set(chapters)))), None)
        if match is None:
            item = dict(raw)
            item["category"] = category
            item["key"] = key
            item["value"] = value
            item["chapters"] = chapters
            compacted.append(item)
            continue
        match["chapters"] = sorted(set(_chapters(match.get("chapters")) + chapters))
        if value and value != match.get("value"):
            history = list(match.get("history") or [])
            history.append({"value": match.get("value", ""), "source": match.get("source", ""),
                            "updated_at": match.get("updated_at", "")})
            match["history"] = history[-8:]
            match["value"] = value
        for field in ("source", "status", "updated_at", "evidence"):
            if raw.get(field):
                match[field] = raw[field]
    for idx, fact in enumerate(compacted, start=1):
        fact["id"] = str(idx)
    return compacted


def save_truth(project_dir: str, truth: dict):
    os.makedirs(project_dir, exist_ok=True)
    truth = normalize_truth(truth)
    tmp = truth_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
    os.replace(tmp, truth_path(project_dir))


def add_fact(project_dir: str, category: str, key: str, value: str,
             source: str = "", chapters=None) -> dict:
    truth = load_truth(project_dir)
    fact = _merge_fact(truth, {
        "category": category,
        "key": key,
        "value": value,
        "source": source,
        "chapters": chapters or [],
    })
    save_truth(project_dir, truth)
    return fact


def merge_delta(project_dir: str, delta: dict, source: str = "") -> dict:
    """Merge model-extracted facts/conflicts into truth.json.

    Retries from the same chapter are idempotent. Mutable state keys are updated
    with bounded history; cross-chapter changes to immutable facts become conflicts.
    """
    truth = load_truth(project_dir)
    if not isinstance(delta, dict):
        delta = {}
    for fact in delta.get("facts") or []:
        if isinstance(fact, dict):
            if source and not fact.get("source"):
                fact["source"] = source
            _merge_fact(truth, fact)
    for conflict in delta.get("conflicts") or []:
        if isinstance(conflict, dict):
            if source and not conflict.get("source"):
                conflict["source"] = source
            _merge_conflict(truth, conflict)
    for chapter_id, payload in (delta.get("chapters") or {}).items():
        if isinstance(payload, dict):
            rec = truth["chapters"].setdefault(str(chapter_id), {})
            rec.update(payload)
            rec["updated_at"] = _now()
            if source:
                rec.setdefault("source", source)
    truth["updated_at"] = _now()
    save_truth(project_dir, truth)
    return truth


def unresolved_conflicts(project_dir: str) -> list:
    truth = load_truth(project_dir)
    return [c for c in truth.get("conflicts", []) if c.get("status", "open") != "resolved"]


def _merge_fact(truth: dict, raw: dict) -> dict:
    category = raw.get("category") if raw.get("category") in CATEGORIES else "other"
    key = _clean(raw.get("key"))
    value = _clean(raw.get("value"))
    if not key or not value:
        key = key or "未命名事实"
        value = value or "（空）"
    chapters = _chapters(raw.get("chapters"))
    now = _now()
    same_key = [fact for fact in truth["facts"]
                if fact.get("category") == category and fact.get("key") == key]
    for fact in same_key:
        if fact.get("value") == value:
            fact["chapters"] = sorted(set(_chapters(fact.get("chapters")) + chapters))
            if raw.get("source"):
                fact["source"] = raw.get("source")
            fact["updated_at"] = now
            return fact
    for fact in same_key:
        existing_chapters = _chapters(fact.get("chapters"))
        same_chapter_retry = bool(set(existing_chapters) & set(chapters))
        mutable = category in {"character_state", "other"}
        if same_chapter_retry or mutable:
            history = list(fact.get("history") or [])
            history.append({"value": fact.get("value", ""), "source": fact.get("source", ""),
                            "updated_at": fact.get("updated_at", "")})
            fact["history"] = history[-8:]
            fact["value"] = value
            fact["chapters"] = sorted(set(existing_chapters + chapters))
            if raw.get("source"):
                fact["source"] = raw.get("source")
            if raw.get("evidence"):
                fact["evidence"] = _clean(raw.get("evidence"))[:500]
            fact["updated_at"] = now
            return fact
        _merge_conflict(truth, {
            "category": category,
            "key": key,
            "value": f"已有事实“{fact.get('value', '')}”；新章候选“{value}”",
            "source": raw.get("source"),
            "chapters": sorted(set(existing_chapters + chapters)),
            "severity": "P1",
        })
        return fact
    fid = str(len(truth["facts"]) + 1)
    fact = {
        "id": fid,
        "category": category,
        "key": key,
        "value": value,
        "source": _clean(raw.get("source")),
        "chapters": chapters,
        "status": raw.get("status") or "confirmed",
        "created_at": now,
        "updated_at": now,
    }
    if raw.get("evidence"):
        fact["evidence"] = _clean(raw.get("evidence"))[:500]
    truth["facts"].append(fact)
    return fact


def _merge_conflict(truth: dict, raw: dict) -> dict:
    key = _clean(raw.get("key")) or "未命名冲突"
    value = _clean(raw.get("value") or raw.get("description")) or "未描述"
    chapters = _chapters(raw.get("chapters"))
    now = _now()
    for conflict in truth["conflicts"]:
        if conflict.get("key") == key and conflict.get("value") == value:
            conflict["chapters"] = sorted(set(_chapters(conflict.get("chapters")) + chapters))
            conflict["updated_at"] = now
            return conflict
    cid = str(len(truth["conflicts"]) + 1)
    conflict = {
        "id": cid,
        "category": raw.get("category") if raw.get("category") in CATEGORIES else "other",
        "key": key,
        "value": value,
        "severity": raw.get("severity") or "P1",
        "source": _clean(raw.get("source")),
        "chapters": chapters,
        "status": raw.get("status") or "open",
        "created_at": now,
        "updated_at": now,
    }
    if raw.get("evidence"):
        conflict["evidence"] = _clean(raw.get("evidence"))[:500]
    truth["conflicts"].append(conflict)
    return conflict


def facts_by_category(project_dir: str) -> dict:
    truth = load_truth(project_dir)
    out = {c: [] for c in CATEGORIES}
    for f in truth["facts"]:
        out.setdefault(f.get("category", "other"), []).append(f)
    return out


def as_context(project_dir: str, categories=None) -> str:
    """把真相档案拼成给下游角色的上下文文本（喂进 prompt）。"""
    truth = load_truth(project_dir)
    state_ctx = ""
    try:
        import story_state as story_state_mod
        state_ctx = story_state_mod.as_context(project_dir)
    except Exception:
        state_ctx = ""
    if not truth["facts"] and not truth.get("conflicts"):
        return state_ctx
    lines = ["【真相档案 · 须严格遵守的既定事实】"]
    label = {"world": "世界规则", "character": "人物", "seed": "伏笔坑",
             "character_state": "人物阶段状态", "timeline": "时间线",
             "style": "语言风格", "other": "其它"}
    conflicts = [c for c in truth.get("conflicts", []) if c.get("status", "open") != "resolved"]
    if conflicts:
        lines.append("# 未解决冲突（不得当作事实，必须修正或避开）")
        for c in conflicts[:20]:
            ch = _chapter_text(c.get("chapters"))
            lines.append(f"- [{c.get('severity','P1')}] {c.get('key','?')}：{c.get('value','')}{ch}")
    for c in CATEGORIES:
        items = [f for f in truth["facts"] if f.get("category") == c and (not categories or c in categories)]
        if not items:
            continue
        lines.append(f"# {label[c]}")
        for f in items[:40]:
            lines.append(f"- [{f.get('id','?')}] {f.get('key','?')}：{f.get('value','')}{_chapter_text(f.get('chapters'))}")
    if state_ctx:
        lines.append("")
        lines.append(state_ctx)
    return "\n".join(lines)


def _chapters(value) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    out = []
    for x in value:
        try:
            out.append(int(x))
        except Exception:
            pass
    return sorted(set(out))


def _clean(value) -> str:
    return " ".join(str(value or "").strip().split())


def _chapter_text(chapters) -> str:
    ids = _chapters(chapters)
    if not ids:
        return ""
    shown = "、".join(str(x) for x in ids[:12])
    suffix = "…" if len(ids) > 12 else ""
    return f"（章：{shown}{suffix}）"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")
