#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2 state split helpers for world.json and foreshadowing.json.

world.json is top-down canon from S0/L0/manual settings.
foreshadowing.json tracks planned and live hook lifecycle.
truth.json remains bottom-up and rebuildable from chapters.
"""
import json
import os
import re
import time


def world_path(project_dir: str) -> str:
    return os.path.join(project_dir, "world.json")


def foreshadowing_path(project_dir: str) -> str:
    return os.path.join(project_dir, "foreshadowing.json")


def load_world(project_dir: str) -> dict:
    return _load_json(world_path(project_dir), normalize_world)


def load_foreshadowing(project_dir: str) -> dict:
    return _load_json(foreshadowing_path(project_dir), normalize_foreshadowing)


def save_world(project_dir: str, world: dict):
    _save_json(world_path(project_dir), normalize_world(world))


def save_foreshadowing(project_dir: str, foreshadowing: dict):
    _save_json(foreshadowing_path(project_dir), normalize_foreshadowing(foreshadowing))


def normalize_world(world: dict) -> dict:
    if not isinstance(world, dict):
        world = {}
    world.setdefault("schema_version", 1)
    world.setdefault("kind", "world")
    world.setdefault("entries", [])
    if not isinstance(world["entries"], list):
        world["entries"] = []
    world["entries"] = [_normalize_entry(x, "world") for x in world["entries"] if isinstance(x, dict)]
    return world


def normalize_foreshadowing(data: dict) -> dict:
    if not isinstance(data, dict):
        data = {}
    data.setdefault("schema_version", 1)
    data.setdefault("kind", "foreshadowing")
    data.setdefault("entries", [])
    if not isinstance(data["entries"], list):
        data["entries"] = []
    entries = []
    for item in data["entries"]:
        if not isinstance(item, dict):
            continue
        rec = _normalize_entry(item, "foreshadowing")
        rec["status"] = _foreshadowing_status(rec.get("status"))
        entries.append(rec)
    data["entries"] = entries
    return data


def initialize_from_project(project_dir: str, truth=None, overwrite: bool = False) -> dict:
    """Copy top-down state into dedicated files without mutating truth.json."""
    world = normalize_world({} if overwrite else load_world(project_dir))
    foreshadowing = normalize_foreshadowing({} if overwrite else load_foreshadowing(project_dir))
    before_world = len(world["entries"])
    before_hooks = len(foreshadowing["entries"])

    spec = _load_project_spec(project_dir)
    if spec:
        _merge_world_entry(world, "S0", "频道", spec.get("audience_channel"), source="S0")
        _merge_world_entry(world, "S0", "主类型", spec.get("primary_genre"), source="S0")
        _merge_world_entry(world, "S0", "题材标签", "、".join(spec.get("genre_tags") or []), source="S0")
        _merge_world_entry(world, "S0", "调性标签", "、".join(spec.get("tone_tags") or []), source="S0")
        _merge_world_entry(world, "S0", "全书目标字数", spec.get("target_total_words"), source="S0")
        chapter_count = (spec.get("chapter_count") or {}).get("value")
        _merge_world_entry(world, "S0", "目标章节数", chapter_count, source="S0")
        _merge_world_entry(world, "S0", "L3草稿字数范围", _range_value(spec.get("l3_words")), source="S0")
        _merge_world_entry(world, "S0", "L4扩写字数范围", _range_value(spec.get("l4_words")), source="S0")
        _merge_world_entry(world, "S0", "规格指纹", spec.get("spec_fingerprint"), source="S0")
        if spec.get("seed"):
            _merge_hook_entry(
                foreshadowing, "project_seed", "故事种子", spec.get("seed"),
                source="S0", status="planned",
            )

    bible = _read_text(os.path.join(project_dir, "L0_bible.md"))
    if bible.strip():
        _merge_world_entry(
            world, "L0", "L0圣经硬约束", _clip(bible.strip(), 7000),
            source="L0_bible.md",
        )

    outline = _read_text(os.path.join(project_dir, "L2_outline.md"))
    pits = _extract_l25_section(outline)
    if pits.strip():
        # L2.5 is regenerated from the current outline. Drop older parser output first;
        # otherwise legacy chapter-map rows survive forever as fake foreshadowing hooks.
        foreshadowing["entries"] = [
            item for item in foreshadowing.get("entries", [])
            if item.get("source") != "L2_outline.md"
        ]
        parsed_hooks = _parse_l25_hooks(pits)
        if parsed_hooks:
            max_done = _max_completed_chapter(project_dir)
            for hook in parsed_hooks:
                plant = _chapters_from_text(hook.get("plant_text", ""))
                payoff = _chapters_from_text(hook.get("payoff_text", ""))
                status = _planned_hook_status(hook.get("hook_type", ""), plant, payoff, hook.get("payoff_text", ""), max_done)
                _merge_hook_entry(
                    foreshadowing,
                    hook.get("group", "planned"),
                    hook.get("key", ""),
                    hook.get("value", ""),
                    source="L2_outline.md",
                    chapters=sorted(set(plant + payoff)),
                    status=status,
                    hook_type=hook.get("hook_type", ""),
                    plant_chapters=plant,
                    payoff_chapters=payoff,
                    payoff_text=hook.get("payoff_text", ""),
                )
        else:
            _merge_hook_entry(
                foreshadowing, "planned", "L2.5坑清单", _clip(pits.strip(), 9000),
                source="L2_outline.md", status="planned",
            )

    if isinstance(truth, dict):
        for fact in truth.get("facts") or []:
            if not isinstance(fact, dict):
                continue
            category = fact.get("category")
            if category == "world":
                _merge_world_entry(
                    world, "truth_legacy", fact.get("key"), fact.get("value"),
                    source=fact.get("source") or "truth.json",
                    chapters=fact.get("chapters"),
                    origin_id=fact.get("id"),
                )
            elif category == "seed":
                if "标题" in _clean(fact.get("key")):
                    continue
                status = "seeded" if _chapters(fact.get("chapters")) else "planned"
                _merge_hook_entry(
                    foreshadowing, "truth_seed", fact.get("key"), fact.get("value"),
                    source=fact.get("source") or "truth.json",
                    chapters=fact.get("chapters"),
                    status=status,
                    origin_id=fact.get("id"),
                )

    now = _now()
    world["updated_at"] = now
    foreshadowing["updated_at"] = now
    save_world(project_dir, world)
    save_foreshadowing(project_dir, foreshadowing)
    return {
        "world": world,
        "foreshadowing": foreshadowing,
        "state_stats": stats(project_dir, truth=truth),
        "added": {
            "world": max(0, len(world["entries"]) - before_world),
            "foreshadowing": max(0, len(foreshadowing["entries"]) - before_hooks),
        },
    }


def stats(project_dir: str, truth=None) -> dict:
    world = load_world(project_dir)
    hooks = load_foreshadowing(project_dir)
    by_status = {}
    for item in hooks.get("entries") or []:
        status = item.get("status") or "planned"
        by_status[status] = by_status.get(status, 0) + 1
    out = {
        "world_entries": len(world.get("entries") or []),
        "foreshadowing_entries": len(hooks.get("entries") or []),
        "foreshadowing_by_status": by_status,
    }
    if isinstance(truth, dict):
        out["truth_facts"] = len(truth.get("facts") or [])
        out["truth_conflicts"] = len(truth.get("conflicts") or [])
    return out


def as_context(project_dir: str) -> str:
    sections = []
    world = load_world(project_dir)
    world_entries = world.get("entries") or []
    if world_entries:
        lines = ["【World / 世界规则 · 自顶向下硬约束】"]
        for item in world_entries[:60]:
            prefix = f"{item.get('group') or 'world'} / {item.get('key') or '未命名'}"
            lines.append(f"- {prefix}：{_clip(item.get('value') or '', 900)}{_chapter_text(item.get('chapters'))}")
        sections.append("\n".join(lines))

    hooks = load_foreshadowing(project_dir)
    hook_entries = hooks.get("entries") or []
    if hook_entries:
        lines = ["【Foreshadowing / 伏笔状态 · 计划与回收约束】"]
        for item in hook_entries[:80]:
            status = item.get("status") or "planned"
            prefix = f"{status} / {item.get('key') or '未命名'}"
            lines.append(f"- {prefix}：{_clip(item.get('value') or '', 900)}{_chapter_text(item.get('chapters'))}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _merge_world_entry(world: dict, group: str, key, value, source: str = "", chapters=None, origin_id=None):
    _merge_entry(world, {
        "group": group or "world",
        "key": key,
        "value": value,
        "source": source,
        "chapters": chapters,
        "origin": "truth.json" if origin_id else "",
        "origin_id": origin_id or "",
    }, "w")


def _merge_hook_entry(data: dict, group: str, key, value, source: str = "", chapters=None,
                      status: str = "planned", origin_id=None, hook_type: str = "",
                      plant_chapters=None, payoff_chapters=None, payoff_text: str = ""):
    _merge_entry(data, {
        "group": group or "planned",
        "key": key,
        "value": value,
        "source": source,
        "chapters": chapters,
        "status": _foreshadowing_status(status),
        "origin": "truth.json" if origin_id else "",
        "origin_id": origin_id or "",
        "hook_type": hook_type,
        "plant_chapters": plant_chapters or [],
        "payoff_chapters": payoff_chapters or [],
        "payoff_text": payoff_text,
    }, "f")


def _merge_entry(container: dict, raw: dict, prefix: str) -> dict:
    key = _clean(raw.get("key"))
    value = _clean(raw.get("value"))
    if not key or not value:
        return {}
    group = _clean(raw.get("group")) or ("world" if prefix == "w" else "planned")
    chapters = _chapters(raw.get("chapters"))
    now = _now()
    for item in container.get("entries") or []:
        same_entry = item.get("group") == group and item.get("key") == key and item.get("value") == value
        same_hook = prefix == "f" and item.get("key") == key and item.get("value") == value
        if same_entry or same_hook:
            item["chapters"] = sorted(set(_chapters(item.get("chapters")) + chapters))
            if raw.get("source"):
                item["source"] = _clean(raw.get("source"))
            if raw.get("status"):
                item["status"] = _foreshadowing_status(raw.get("status"))
            if raw.get("origin_id"):
                item["origin_id"] = str(raw.get("origin_id"))
                item["origin"] = raw.get("origin") or item.get("origin", "")
            for field in ("hook_type", "plant_chapters", "payoff_chapters", "payoff_text"):
                if raw.get(field):
                    item[field] = raw.get(field)
            item["updated_at"] = now
            return item
    item = _normalize_entry({
        "id": _next_id(container.get("entries") or [], prefix),
        "group": group,
        "key": key,
        "value": value,
        "source": _clean(raw.get("source")),
        "chapters": chapters,
        "origin": _clean(raw.get("origin")),
        "origin_id": str(raw.get("origin_id") or ""),
        "status": raw.get("status") or "planned",
        "hook_type": raw.get("hook_type") or "",
        "plant_chapters": raw.get("plant_chapters") or [],
        "payoff_chapters": raw.get("payoff_chapters") or [],
        "payoff_text": raw.get("payoff_text") or "",
        "created_at": now,
        "updated_at": now,
    }, "foreshadowing" if prefix == "f" else "world")
    container.setdefault("entries", []).append(item)
    return item


def _normalize_entry(item: dict, kind: str) -> dict:
    now = _now()
    out = {
        "id": _clean(item.get("id")) or "",
        "group": _clean(item.get("group")) or ("planned" if kind == "foreshadowing" else "world"),
        "key": _clean(item.get("key")),
        "value": _clean(item.get("value")),
        "source": _clean(item.get("source")),
        "chapters": _chapters(item.get("chapters")),
        "origin": _clean(item.get("origin")),
        "origin_id": _clean(item.get("origin_id")),
        "created_at": _clean(item.get("created_at")) or now,
        "updated_at": _clean(item.get("updated_at")) or now,
    }
    if kind == "foreshadowing":
        out["status"] = _foreshadowing_status(item.get("status"))
        out["hook_type"] = _clean(item.get("hook_type"))
        out["plant_chapters"] = _chapters(item.get("plant_chapters"))
        out["payoff_chapters"] = _chapters(item.get("payoff_chapters"))
        out["payoff_text"] = _clean(item.get("payoff_text"))
    return out


def _foreshadowing_status(value) -> str:
    allowed = {"planned", "seeded", "advanced", "paid_off", "overdue", "dropped"}
    status = _clean(value).lower()
    return status if status in allowed else "planned"


def _next_id(entries: list, prefix: str) -> str:
    used = {str(x.get("id", "")) for x in entries if isinstance(x, dict)}
    n = len(entries) + 1
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


def _extract_l25_section(outline: str) -> str:
    if not outline:
        return ""
    m = re.search(r"^(?:#+\s*)?【?L2\.5[^】\n]*坑清单】?.*$", outline, re.M)
    if not m:
        return ""
    rest = outline[m.start():]
    n = re.search(r"^#+\s*【?L[0-9](?:\.[0-9])?[^】\n]*】?.*$", rest[m.end() - m.start():], re.M)
    if not n:
        return rest
    return rest[:m.end() - m.start() + n.start()]


def _parse_l25_hooks(section: str) -> list:
    hooks = []
    current_group = "planned"
    current_type = ""
    pending = None
    pending_field = ""

    def flush_pending():
        nonlocal pending, pending_field
        if not pending:
            return
        hook_type = pending.get("hook_type") or current_type or _infer_hook_type(
            pending.get("payoff_text", ""), pending.get("group", current_group),
        )
        group = _hook_group(hook_type, pending.get("group", current_group))
        description = _clean(pending.get("description"))
        plant_text = _clean(pending.get("plant_text"))
        payoff_text = _clean(pending.get("payoff_text"))
        payoff_content = _clean(pending.get("payoff_content"))
        key = description or f"{hook_type or group}伏笔{len(hooks) + 1}"
        value_parts = [f"类型：{hook_type or group}"]
        if description:
            value_parts.append(f"坑描述：{description}")
        value_parts.append(f"埋设章：{plant_text or '未标注'}")
        value_parts.append(f"回收章：{payoff_text or '未标注'}")
        if payoff_content:
            value_parts.append(f"回收内容：{payoff_content}")
        hooks.append({
            "group": group,
            "hook_type": hook_type,
            "key": key,
            "value": "；".join(value_parts),
            "plant_text": plant_text,
            "payoff_text": payoff_text,
        })
        pending = None
        pending_field = ""

    for raw in (section or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if "短程" in line and "|" not in line:
            flush_pending()
            current_group = "short"
            current_type = "短程"
            continue
        if ("长程" in line or "跨部" in line) and "|" not in line:
            flush_pending()
            current_group = "long"
            current_type = "跨部"
            continue
        if ("永久" in line or "开放坑" in line) and "|" not in line:
            flush_pending()
            current_group = "permanent"
            current_type = "永久"
            continue

        numbered = re.match(r"^\d+[.、]\s*坑类型\s*[：:]\s*(.+)$", line)
        if numbered:
            flush_pending()
            pending = {
                "group": current_group,
                "hook_type": numbered.group(1).strip(),
            }
            continue
        if pending is not None:
            field = re.match(r"^(坑描述|埋设章|回收章|回收内容)\s*[：:]\s*(.*)$", line)
            if field:
                key = {
                    "坑描述": "description",
                    "埋设章": "plant_text",
                    "回收章": "payoff_text",
                    "回收内容": "payoff_content",
                }[field.group(1)]
                pending[key] = field.group(2).strip()
                pending_field = key
            elif pending_field and raw[:1].isspace():
                pending[pending_field] = _clean(f"{pending.get(pending_field, '')} {line}")
            continue

        if "|" not in line:
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        if any(set(c.replace(" ", "")) <= {"-", ":"} for c in cells[:4]):
            continue
        if cells[0] in ("坑", "伏笔", "问题") or "埋设" in cells[2]:
            continue
        key, typ, plant_text, payoff_text = cells[:4]
        if not key:
            continue
        hook_type = typ or current_type or _infer_hook_type(payoff_text, current_group)
        group = _hook_group(hook_type, current_group)
        value = f"类型：{hook_type or group}；埋设章：{plant_text or '未标注'}；回收章：{payoff_text or '未标注'}"
        hooks.append({
            "group": group,
            "hook_type": hook_type,
            "key": key,
            "value": value,
            "plant_text": plant_text,
            "payoff_text": payoff_text,
        })
    flush_pending()
    return hooks


def _infer_hook_type(payoff_text: str, fallback: str) -> str:
    text = _clean(payoff_text)
    if "不回收" in text or fallback == "permanent":
        return "永久"
    if "跨部" in text or fallback == "long":
        return "跨部"
    return "短程"


def _hook_group(hook_type: str, fallback: str) -> str:
    text = _clean(hook_type)
    if "永久" in text:
        return "permanent"
    if "跨部" in text or "长程" in text:
        return "long"
    if "短程" in text or "本部" in text:
        return "short"
    return fallback or "planned"


def _chapters_from_text(text: str) -> list:
    value = _clean(text)
    if not value or "全文" in value or "跨部" in value or "不回收" in value or "未回收" in value:
        return []
    chapters = set()
    for match in re.finditer(r"第\s*(\d+)\s*(?:[-—~～至到]\s*(\d+))?\s*章", value):
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if end >= start and end - start <= 200:
            chapters.update(range(start, end + 1))
        else:
            chapters.add(start)
            chapters.add(end)
    return sorted(chapters)


def _planned_hook_status(hook_type: str, plant: list, payoff: list, payoff_text: str, max_done: int) -> str:
    typ = _clean(hook_type)
    payoff_raw = _clean(payoff_text)
    if "不回收" in payoff_raw or "跨部" in payoff_raw or "永久" in typ:
        return "seeded" if plant and max_done >= min(plant) else "planned"
    if payoff and max_done >= max(payoff):
        return "paid_off"
    if plant and max_done >= min(plant):
        return "seeded"
    return "planned"


def _max_completed_chapter(project_dir: str) -> int:
    try:
        with open(os.path.join(project_dir, "chapters.json"), encoding="utf-8") as f:
            chapters = json.load(f)
    except Exception:
        chapters = []
    max_done = 0
    for ch in chapters if isinstance(chapters, list) else []:
        if not isinstance(ch, dict):
            continue
        try:
            cid = int(ch.get("id") or 0)
        except Exception:
            continue
        for stage in ("L6", "L5", "L4", "L3"):
            if os.path.exists(os.path.join(project_dir, f"{stage}_ch{cid}.md")):
                max_done = max(max_done, cid)
                break
    return max_done


def _range_value(data) -> str:
    if not isinstance(data, dict):
        return ""
    lo = data.get("min")
    hi = data.get("max")
    if lo and hi:
        return f"{lo}-{hi} 字"
    if lo:
        return f">= {lo} 字"
    if hi:
        return f"<= {hi} 字"
    return ""


def _load_project_spec(project_dir: str) -> dict:
    data = _load_json(os.path.join(project_dir, "project_spec.json"), lambda x: x if isinstance(x, dict) else {})
    return data if isinstance(data, dict) else {}


def _load_json(path: str, normalizer):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return normalizer(json.load(f))
        except Exception:
            pass
    return normalizer({})


def _save_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _chapters(value) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    out = []
    for item in value:
        try:
            out.append(int(item))
        except Exception:
            pass
    return sorted(set(out))


def _chapter_text(chapters) -> str:
    ids = _chapters(chapters)
    if not ids:
        return ""
    shown = "、".join(str(x) for x in ids[:12])
    suffix = "…" if len(ids) > 12 else ""
    return f"（章：{shown}{suffix}）"


def _clean(value) -> str:
    return " ".join(str(value or "").strip().split())


def _clip(value, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")
