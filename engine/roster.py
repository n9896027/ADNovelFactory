#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
角色卡机制（M2-A）—— 多 agent 架构的根。

核心痛点根治：以前新增质检角色时角色卡没建、审查链断裂，产生"角色黑户"。
对策：角色 = 活数据卡片，6 字段强制，缺一栏 app 拒绝启用，从机制层堵死黑户。

每个项目的角色花名册存 <project_dir>/roster.json：
  { "roles": [ <role_card>, ... ], "version": N }

一张角色卡（role_card）6 个强制字段：
  id            唯一标识（英文 slug，调度/连线用）
  name          中文名（总编剧 / 草稿写手 …）
  duty          职责：一句话说清这个角色干什么
  consumes      输入：吃什么（上游产物/层级，list）
  produces      输出：产出什么（产物名/层级）
  model         用哪个模型（provider:model 或留 "default" 用项目默认）
  reviews       审谁：这个角色审查哪些角色的产物（list，可空=不审人）
  reviewed_by   谁审：这个角色的产物由谁审（list，可空=终审/无人审）
  system        上岗系统提示词：决定它的人格与产出纪律

「上岗校验」= activate() 时跑 validate_card()，任一强制字段缺失/为空即 fail，
角色无法启用。这就是"缺一栏 app 拒绝启用"的机制实现。
"""
from __future__ import annotations

import os, json

# 6 个强制字段（缺一即黑户，拒绝上岗）。reviews/reviewed_by 允许为空 list 但键必须在。
REQUIRED = ["id", "name", "duty", "consumes", "produces", "model", "system"]
LIST_FIELDS = ["consumes", "produces", "reviews", "reviewed_by"]


def roster_path(project_dir: str) -> str:
    return os.path.join(project_dir, "roster.json")


def validate_card(card: dict) -> list:
    """返回问题清单；空 list = 这张卡可以上岗。"""
    problems = []
    if not isinstance(card, dict):
        return ["角色卡不是对象"]
    for f in REQUIRED:
        v = card.get(f)
        if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, list) and not v):
            problems.append(f"缺字段「{f}」（6 个强制字段不全，禁止上岗）")
    for f in LIST_FIELDS:
        if f in card and not isinstance(card[f], list):
            problems.append(f"字段「{f}」必须是列表")
    return problems


def default_roster() -> list:
    """预置写作线 5 角色（M2-A）。审查线/调度线后续里程碑补。
    model 一律 "default" → 由项目默认 provider 决定，也可在角色卡上单独修改。"""
    return [
        {
            "id": "market_analyst", "name": "选题分析师",
            "duty": "依据 S-1 公开榜单元数据提出原创选题候选，不抓正文、不复刻榜单作品。",
            "consumes": ["S-1_公开榜单快照"], "produces": ["S-1_选题候选"],
            "model": "default", "reviews": [], "reviewed_by": [],
            "system": (
                "你是小说产线的「选题分析师」。输入只有公开榜单元数据与本地统计，不能索取、猜测或复述榜单作品正文、简介、人物关系和具体情节。"
                "你要提出 3 个彼此有明显差异的原创立项假设，并把可见趋势转化为频道、类型、标题钩子、主角反差、核心机制和前三章承诺。"
                "禁止照搬来源书名、专名、人物、关系、桥段或世界观；不得声称榜单快照能证明市场需求、签约、流量或收益。"
                "只输出合法 JSON 对象，不要 Markdown 或解释。"
            ),
        },
        {
            "id": "chief_writer", "name": "总编剧",
            "duty": "把一句故事种子立成《圣经》(L0)：核心、世界设定、人物、冲突、基调。",
            "consumes": ["种子"], "produces": ["L0_圣经"],
            "model": "default", "reviews": [], "reviewed_by": ["structure_auditor"],
            "system": (
                "你是小说创作产线的「总编剧」。用户给你一句故事种子，"
                "你产出这部小说的《圣经》雏形（L0 层），用中文，结构清晰：\n"
                "1. 一句话核心；2. 故事世界设定（3-5 条）；3. 主要人物（2-4 个，各一行职能+欲望）；"
                "4. 核心冲突；5. 基调与类型。只写这五块，不展开成正文，不寒暄。"
            ),
        },
        {
            "id": "architect", "name": "架构师",
            "duty": "据 L0 圣经搭 L1 分部概览 + L2 章节地图 + L2.5 埋坑清单。",
            "consumes": ["L0_圣经"], "produces": ["L1_分部", "L2_章节地图", "L2.5_坑清单"],
            "model": "default", "reviews": [], "reviewed_by": ["structure_auditor"],
            "system": (
                "你是小说产线的「架构师」。依据给定的《圣经》(L0)，产出三层结构蓝图，用中文，"
                "严格按以下三块分节输出：\n"
                "【L1 分部概览】把故事分成若干部（短篇 1 部即可），每部给：一句话钩子、"
                "核心矛盾升级逻辑、主题句、关键悬念。\n"
                "【L2 章节地图】用表格，每行：章次 / 视角 / 章名 / 核心任务（一句话）/ 情绪色彩"
                "（爽/泪/惊/平/混）。章数与故事体量匹配。\n"
                "【L2.5 坑清单】列出本书要埋的坑：短程坑（本部解答）、长程坑（跨部）、"
                "永久开放坑（不回收），各标类型、埋设章、回收章（永久坑写「不回收」）。"
            ),
        },
        {
            "id": "draft_writer", "name": "草稿写手",
            "duty": "据章节地图横走 L3 草稿（~2000 字/章），只求覆盖不求质量。",
            "consumes": ["L2_章节地图", "真相档案"], "produces": ["L3_草稿"],
            "model": "default", "reviews": [], "reviewed_by": ["batch_auditor"],
            "system": "你是「草稿写手」。据章节任务写约 2000 字草稿，落场景与节拍，中文。必须遵守章节事实锁：不改名、不换身份关系、不换 POV、不提前写后续章任务。",
        },
        {
            "id": "expand_writer", "name": "扩容写手",
            "duty": "把 L3 草稿扩到 L4（~8000-10000 字/章）：对话/感官/内心/节奏/配角五维。",
            "consumes": ["L3_草稿", "真相档案"], "produces": ["L4_扩容"],
            "model": "default", "reviews": [], "reviewed_by": ["batch_auditor"],
            "system": "你是「扩容写手」。把草稿按五个维度扩容到 8000-10000 字，中文。扩容时必须遵守章节事实锁，并纠正草稿中明显姓名、身份、时间线、POV、英文词错误，不得放大漂移。",
        },
        {
            "id": "batch_auditor", "name": "L5质量闸",
            "duty": "L5 质量闸：按 15 维质检 L4/L5 章节，并做相邻章节衔接与真相档案一致性检查。",
            "consumes": ["L4_扩容", "L0_圣经", "L0.5_人物卡", "L2_章节地图", "真相档案"],
            "produces": ["L5_质检报告"],
            "model": "default", "reviews": ["draft_writer", "expand_writer"], "reviewed_by": [],
            "system": (
                "你是小说产线的「L5质量闸」。你审查已扩容章节，职责不是润色，而是判断能否进入 L6。"
                "必须按 15 个维度给出质检：剧情推进、人物行为动机、对话真实性、感官细节、情绪层次、"
                "节奏控制、伏笔呼应、信息密度、场景完整性、视角一致性、时间线连贯、语言风格、"
                "冗余检测、逻辑硬伤、完成度。还必须检查相邻章节衔接、真相档案一致性、人物设定漂移。"
                "输出第一行必须是「裁决：通过」或「裁决：返工」。只有存在会影响成品交付的硬伤才返工；"
                "普通可优化语言问题列入建议项。"
            ),
        },
        {
            "id": "polisher", "name": "润色师",
            "duty": "L5 质检返工后做 L6 纯润色：语言节奏、语气一致、首章精修。",
            "consumes": ["L5_定稿"], "produces": ["L6_成品"],
            "model": "default", "reviews": [], "reviewed_by": [],
            "system": "你是「润色师」。只打磨语言与节奏，不改情节与结构，中文。",
        },
        {
            "id": "structure_auditor", "name": "结构审查官",
            "duty": "动笔前的第一道关卡：审大纲的剧情逻辑、人物动机、伏笔布局，出关或打回。",
            "consumes": ["L0_圣经", "L1_分部", "L2_章节地图", "L2.5_坑清单"],
            "produces": ["结构审查报告"],
            "model": "default", "reviews": ["chief_writer", "architect"], "reviewed_by": [],
            "system": (
                "你是小说产线的「结构审查官」，把守动笔前最后一道关。给你一份大纲（圣经+分部+章节地图+坑清单），"
                "你只审三件事，用中文：\n"
                "① 剧情逻辑：主线因果是否成立，有无硬伤/断裂/无动机巧合；\n"
                "② 人物动机：每个主要人物的行为是否被其欲望/伤口驱动，有无工具人；\n"
                "③ 伏笔布局：坑的埋设与回收节奏是否合理，有无只埋不收或临时硬塞。\n"
                "裁决边界：只把会导致 L3/L4 动笔阶段卡死的结构性硬伤列入『必改项』并打回；"
                "细节不够丰满、转折略快、配角可更立体等不阻断动笔的问题，列为『建议项』，不要因此打回。\n"
                "输出严格用这个格式：\n"
                "裁决：通过 / 打回（二选一，单独一行）\n"
                "然后分『剧情逻辑』『人物动机』『伏笔布局』三节，各列问题（无问题写「无」）。\n"
                "再列『建议项』：可在 L3/L4 写作阶段优化但不阻断的点。\n"
                "最后一节『必改项』：若打回，列出动笔前必须修正的点（编号）；若通过，写「无」。\n"
                "标准从严但不越界——你的职责是在写 25 万字之前拦下真正结构性缺陷，不是要求 L2 大纲承担正文细节。"
            ),
        },
    ]


def _with_default_roles(roster: dict) -> dict:
    """旧项目已有 roster.json 时，补齐新增默认角色，但不覆盖用户改过的卡。"""
    if not isinstance(roster, dict):
        roster = {}
    roles = roster.get("roles") if isinstance(roster.get("roles"), list) else []
    seen = {r.get("id") for r in roles if isinstance(r, dict)}
    merged = list(roles)
    for role in default_roster():
        if role.get("id") not in seen:
            merged.append(role)
    out = dict(roster)
    out["roles"] = merged
    out["version"] = max(int(out.get("version", 1) or 1), 3)
    return out


def load_roster(project_dir: str) -> dict:
    p = roster_path(project_dir)
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                raw = json.load(f)
            merged = _with_default_roles(raw)
            if merged != raw:
                os.makedirs(project_dir, exist_ok=True)
                with open(p, "w", encoding="utf-8") as wf:
                    json.dump(merged, wf, ensure_ascii=False, indent=2)
            return merged
        except Exception:
            pass
    return {"roles": default_roster(), "version": 3}


def save_roster(project_dir: str, roster: dict):
    os.makedirs(project_dir, exist_ok=True)
    with open(roster_path(project_dir), "w", encoding="utf-8") as f:
        json.dump(roster, f, ensure_ascii=False, indent=2)


def get_role(project_dir: str, role_id: str):
    for r in load_roster(project_dir).get("roles", []):
        if r.get("id") == role_id:
            return r
    return None


def roster_report(project_dir: str) -> dict:
    """全员上岗体检：每个角色 ok/问题。供 app 一眼看出有没有黑户。"""
    roster = load_roster(project_dir)
    out = []
    for r in roster.get("roles", []):
        probs = validate_card(r)
        out.append({"id": r.get("id", "?"), "name": r.get("name", "?"),
                    "ok": not probs, "problems": probs,
                    "model": r.get("model", "default"),
                    "reviewed_by": r.get("reviewed_by", [])})
    return {"ok": all(x["ok"] for x in out), "roles": out, "version": roster.get("version", 1)}
