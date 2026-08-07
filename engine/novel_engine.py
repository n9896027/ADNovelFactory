#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小说工厂 · Python 引擎（M1 最小闭环版）

职责：Swift 壳通过子进程 stdin 喂一段 JSON，引擎调模型干活，stdout 吐一段 JSON。
采用纯子进程 JSON 协议，无常驻进程、无第三方 Python 依赖（只用标准库）。

输入 JSON（stdin）：
  {
    "action": "gen_bible",          # 当前支持：ping / gen_bible
    "project_dir": "/abs/path",     # 项目目录（成本账落这里）
    "payload": { "seed": "一句故事种子", "model": "可选，覆盖默认模型" }
  }

输出 JSON（stdout，单行）：
  { "ok": true, "text": "...", "model": "...",
    "usage": {"input": N, "output": N},
    "cost": {"usd": 0.0, "cny": 0.0},
    "stage": "L0", "elapsed": 1.2 }
  失败：{ "ok": false, "error": "可读的中文原因" }
"""
import sys, json, time, os, re, hashlib, shutil, subprocess, urllib.request, urllib.error, urllib.parse, difflib, pwd
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # 让 import roster 在任意 cwd 下可用
import roster as roster_mod
import truth as truth_mod
import story_state as story_state_mod
import topic_research as topic_research_mod

# NorthDipper 中转站（默认）
NORTHDIPPER_ENDPOINT = "https://northdipper.ai/v1/chat/completions"
NORTHDIPPER_KEYCHAIN_SERVICE = "NovelFactoryNorthDipperAPIKey"

# 本机 MLX（OpenAI 兼容），开发模式
MLX_ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_MODEL = ""   # 留空 → 运行时查 /v1/models 取本地路径 id（见 _resolve_model）

# 本地配置不保存明文 API Key。结构见 ~/ADNovelFactory/engine_config.json
CONFIG_PATH = os.path.expanduser("~/ADNovelFactory/engine_config.json")
LEGACY_CONFIG_PATH = os.path.expanduser("~/NovelFactory/engine_config.json")

# NorthDipper 价格表（每百万 token 人民币）
# 来源：https://northdipper.ai/pricing
NORTHDIPPER_PRICING = {
    "deepseek-v4-flash": {"input": 0.4, "output": 1.6},
    "deepseek-v4-pro": {"input": 2.0, "output": 8.0},
    "kimi-k2.6": {"input": 1.0, "output": 2.0},
    "qwen3.7-plus": {"input": 0.8, "output": 2.0},
    "_local": {"input": 0.0, "output": 0.0},  # 本机 MLX 不花钱
}
USD_TO_CNY = 7.2


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _iso_from_ts(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts))


def _load_config() -> dict:
    for path in (CONFIG_PATH, LEGACY_CONFIG_PATH):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            continue
    return {}


def _keychain_secret(service: str) -> str:
    """从 macOS Keychain 读取本机密钥；失败返回空串，避免把密钥写进仓库或配置文件。"""
    try:
        account = pwd.getpwuid(os.getuid()).pw_name
        r = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-a", account,
             "-s", service, "-w"],
            capture_output=True, text=True, timeout=5
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _clean_config_text(value) -> str:
    text = str(value or "")
    for ch in ("\ufeff", "\u200b", "\u200c", "\u200d", "\u2060"):
        text = text.replace(ch, "")
    return text.strip()


def _chat_endpoint(base_url: str) -> str:
    endpoint = _clean_config_text(base_url).rstrip("/")
    if endpoint and not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    return endpoint


def _openai_endpoint(base_url: str) -> str:
    return _chat_endpoint(base_url)


def _https_origin(url: str):
    try:
        parsed = urllib.parse.urlsplit(_clean_config_text(url))
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        return parsed.hostname.lower(), parsed.port or 443
    except (TypeError, ValueError):
        return None


def _same_https_origin(source_url: str, target_url: str) -> bool:
    source = _https_origin(source_url)
    return source is not None and source == _https_origin(target_url)


def _remote_endpoint_error(endpoint: str) -> str:
    if _https_origin(endpoint) is None:
        return "远程 Provider Base URL 必须是有效的 HTTPS 地址，且不能在 URL 中携带用户名或密码。"
    return ""


class _SameOriginHTTPSRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _same_https_origin(req.full_url, newurl):
            raise urllib.error.HTTPError(
                req.full_url,
                code,
                "模型接口重定向被拒绝：仅允许同一 HTTPS origin。",
                headers,
                fp,
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _env_key_name(provider_id: str) -> str:
    safe = re.sub(r"[^0-9A-Za-z]+", "_", provider_id or "").strip("_").upper()
    return f"NOVELFACTORY_{safe}_API_KEY" if safe else ""


def _split_model_ref(model_ref: str) -> tuple[str, str]:
    """UI 存成 provider::model；普通模型名和 env:kimi-for-coding 保持原样。"""
    ref = (model_ref or "").strip()
    if "::" not in ref:
        return "", ref
    provider_id, model = ref.split("::", 1)
    return provider_id.strip(), model.strip()


def _model_list_from_profile(profile: dict) -> list[str]:
    raw = str(profile.get("models_text") or profile.get("modelsText") or "")
    pieces = [
        _clean_config_text(p)
        for p in re.split(r"[,，\n]+", raw)
        if _clean_config_text(p)
    ]
    default = _clean_config_text(profile.get("default_model") or profile.get("defaultModel") or "")
    out = []
    for item in [default] + pieces:
        if item and item not in out:
            out.append(item)
    return out


def _provider_from_profile(cfg: dict, provider_id: str, profile: dict) -> dict:
    """把 UI 的 provider 配置翻译成引擎可调用的 provider。"""
    label = _clean_config_text(profile.get("label") or provider_id)
    kind = _clean_config_text(profile.get("kind") or "openai")
    if provider_id == "regression":
        kind = "regression"
    is_northdipper_channel = provider_id == "northdipper" or provider_id.startswith("northdipper_")
    if is_northdipper_channel:
        kind = "openai"
    if kind not in ("openai", "mlx", "regression"):
        return {"endpoint": "", "key": "", "model": "", "kind": kind,
                "provider_id": provider_id, "label": label,
                "config_error": f"ADNovelFactory 当前只支持 NorthDipper/OpenAI-compatible、MLX、本地 regression，不支持协议：{kind}。"}
    enabled = bool(profile.get("enabled", True))
    default_model = _clean_config_text((_model_list_from_profile(profile) or [""])[0])

    # northdipper 默认模型
    if is_northdipper_channel and not default_model:
        default_model = "deepseek-v4-flash"

    if kind == "regression":
        if not enabled:
            return {"endpoint": "", "key": "", "model": default_model or "local-regression", "kind": "regression",
                    "provider_id": provider_id, "label": label,
                    "config_error": f"{label} 已禁用，请在 Agent/API 设置页启用后再使用。"}
        return {"endpoint": "", "key": "", "model": default_model or "local-regression",
                "kind": "regression", "provider_id": provider_id, "label": label,
                "timeout": int(profile.get("timeout") or 30)}
    if not enabled:
        return {"endpoint": "", "key": "", "model": default_model, "kind": kind,
                "provider_id": provider_id, "label": label,
                "config_error": f"{label} 已禁用，请在 Agent/API 设置页启用后再使用。"}

    if kind == "mlx":
        base_url = _clean_config_text(profile.get("base_url") or "http://127.0.0.1:8080/v1")
        return {"endpoint": _openai_endpoint(base_url) or MLX_ENDPOINT, "key": "",
                "model": "" if default_model == "local" else default_model,
                "kind": "mlx", "provider_id": provider_id, "label": label,
                "timeout": int(profile.get("timeout") or 600)}

    base_url = _clean_config_text(profile.get("base_url") or "")
    if is_northdipper_channel and not base_url:
        base_url = "https://northdipper.ai/v1"
    endpoint = _openai_endpoint(base_url)
    if not endpoint:
        return {"endpoint": "", "key": "", "model": default_model, "kind": kind,
                "provider_id": provider_id, "label": label,
                "config_error": f"{label} 缺少 Base URL，请在 Agent/API 设置页补齐。"}
    endpoint_error = _remote_endpoint_error(endpoint)
    if endpoint_error:
        return {"endpoint": "", "key": "", "model": default_model, "kind": kind,
                "provider_id": provider_id, "label": label,
                "config_error": endpoint_error}
    service = _clean_config_text(profile.get("api_key_service") or f"NovelFactoryProvider_{provider_id}")
    if provider_id == "northdipper" and not _clean_config_text(profile.get("api_key_service")):
        service = "NovelFactoryNorthDipperAPIKey"
    env_name = _env_key_name(provider_id)
    key = ((os.environ.get(env_name, "") if env_name else "") or _keychain_secret(service))
    if not key:
        return {"endpoint": endpoint, "key": "", "model": default_model, "kind": kind,
                "provider_id": provider_id, "label": label,
                "config_error": f"{label} 缺少 API Key：请在 Agent/API 设置页重新保存该通道的凭据。"}
    return {"endpoint": endpoint, "key": key, "model": default_model,
            "kind": provider_id if is_northdipper_channel else kind, "provider_id": provider_id, "label": label,
            "timeout": int(profile.get("timeout") or 300)}


def _provider(provider_id: str = "") -> dict:
    """返回 provider 的 {endpoint, key, model}。

    默认使用 NorthDipper 中转站（付费），可选本地 MLX（免费开发模式）。
    """
    cfg = _load_config()
    providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    wanted = _clean_config_text(provider_id or cfg.get("provider") or "northdipper")

    # 强制使用本地 MLX（开发模式）
    if cfg.get("dev_mode"):
        wanted = "mlx"

    profile = providers.get(wanted)

    # ADNovelFactory 当前收口为 NorthDipper 多通道 + 本地 MLX。其它旧 provider 不参与运行时路由。
    allowed_northdipper_profile = False
    if isinstance(profile, dict):
        base_url = _clean_config_text(profile.get("base_url") or "")
        kind = _clean_config_text(profile.get("kind") or "openai")
        allowed_northdipper_profile = (
            wanted == "northdipper"
            or wanted.startswith("northdipper_")
            or ("northdipper.ai" in base_url and kind == "openai")
        )

    if wanted not in ("northdipper", "mlx", "regression") and not allowed_northdipper_profile:
        return {"endpoint": "", "key": "", "model": "", "kind": wanted,
                "provider_id": wanted, "label": wanted,
                "config_error": f"ADNovelFactory 当前只支持 NorthDipper 多 Key 通道、本地 MLX、隐藏 regression 测试通道，不支持 provider：{wanted}。"}

    if isinstance(profile, dict):
        return _provider_from_profile(cfg, wanted, profile)

    if wanted == "regression":
        return {"endpoint": "", "key": "", "model": "local-regression",
                "kind": "regression", "provider_id": "regression", "label": "Regression",
                "timeout": 30}

    if wanted == "mlx":
        return {"endpoint": MLX_ENDPOINT, "key": "", "model": DEFAULT_MODEL,
                "kind": "mlx", "provider_id": "mlx", "label": "MLX 本机",
                "timeout": 600}

    # 兼容旧配置结构，但密钥只从环境变量或 Keychain 读取。
    key = os.environ.get("NORTHDIPPER_API_KEY", "") or _keychain_secret(NORTHDIPPER_KEYCHAIN_SERVICE)

    if not key:
        return {"endpoint": "", "key": "", "model": "",
                "kind": "northdipper", "provider_id": "northdipper", "label": "NorthDipper",
                "config_error": "请先配置 NorthDipper API Key：在设置页输入你的 API Key。"}

    # 默认模型：deepseek-v4-flash（快速起稿）
    default_model = cfg.get("default_model", "deepseek-v4-flash")

    return {"endpoint": NORTHDIPPER_ENDPOINT, "key": key, "model": default_model,
            "kind": "northdipper", "provider_id": "northdipper", "label": "NorthDipper",
            "timeout": int(cfg.get("timeout") or 600)}


def _resolve_model(override: str, prov: dict) -> str:
    if override:
        return override
    if prov.get("model"):
        return prov["model"]
    if prov["kind"] == "mlx":
        # 查本地 MLX 当前加载的模型 id（请求体 model 必须填这个本地路径 id）
        try:
            req = urllib.request.Request("http://127.0.0.1:8080/v1/models")
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            return data["data"][0]["id"]
        except Exception:
            return "local"
    return "unknown"


def _regression_response(text: str) -> dict:
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
    }


def _regression_chapter_count(user: str, fallback: int = 3) -> int:
    patterns = [
        r"正好\s*(\d{1,3})\s*章",
        r"覆盖\s*(\d{1,3})\s*章",
        r"全书共\s*(\d{1,3})\s*章",
        r"目标章节数[：:\s]*(\d{1,3})",
        r"章节数[：:\s]*(\d{1,3})",
    ]
    for pat in patterns:
        m = re.search(pat, user or "")
        if m:
            return max(1, min(int(m.group(1)), 800))
    return fallback


def _regression_chapter_number(stage: str, user: str) -> int:
    for raw in (stage or "", user or ""):
        m = re.search(r"ch\s*(\d{1,4})", raw, flags=re.I)
        if m:
            return int(m.group(1))
        m = re.search(r"第\s*(\d{1,4})\s*章", raw)
        if m:
            return int(m.group(1))
    return 1


def _regression_word_range(stage: str, user: str) -> tuple[int, int]:
    text = user or ""
    range_patterns = [
        r"(?:请写|扩容到|保持在|目标|L3|L4)[^\n]{0,40}?(\d{3,6})\s*[-－—~到]\s*(\d{3,6})\s*字",
        r"(\d{3,6})\s*[-－—~到]\s*(\d{3,6})\s*字",
    ]
    for pat in range_patterns:
        m = re.search(pat, text)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            return max(300, min(lo, hi)), max(lo, hi)
    normalized = (stage or "").upper()
    if normalized.startswith("L3"):
        return 1200, 1800
    if normalized.startswith(("L4", "L5_FIX", "L6", "L6_FINAL_REPAIR")):
        return 1800, 2400
    return 800, 1200


def _regression_repeat_to_words(seed: str, target: int) -> str:
    paras = [
        seed.strip(),
        "巡检钟声第二次响起时，主角把线索重新排成一列：谁先发现异常，谁试图遮掩痕迹，谁在沉默里露出真正的动机。每一次推进都只落在当前章节承诺的场景里，不越过下一章的边界。",
        "同伴没有立刻给出答案，而是用一个具体动作回应压力。他们核对旧账、确认地点、保留证物，又把无法解释的部分暂时封存，等待后续章节用更清晰的因果回收。",
        "冲突在对话和行动之间持续加压。主角没有获得凭空而来的胜利，只是在有限信息里作出选择，并为这个选择付出可以被后文追踪的代价。",
        "章末的出口保持明确：人物关系向前移动了一步，当前任务留下可验证结果，未完成的伏笔被标记为仍需推进，而不是被仓促解释成全部真相。",
    ]
    out = "\n\n".join(p for p in paras if p)
    target = max(300, min(int(target or 800), 12000))
    i = 0
    while _effective_word_count(out) < target:
        out += "\n\n" + paras[(i % (len(paras) - 1)) + 1]
        i += 1
    return out


def _regression_bible(user: str) -> str:
    seed = "回归项目"
    m = re.search(r"故事种子[：:]\s*(.+)", user or "")
    if m:
        seed = m.group(1).strip()[:80]
    return f"""# L0 小说圣经

## 核心承诺
- 故事种子：{seed}
- 主线卖点：围绕一个可验证的异常事件推进，每一章都留下清晰选择、代价和证据。
- 读者预期：章节节奏紧凑，人物行动可追踪，伏笔只按计划埋设和回收。

## 世界铁律
- 任何关键信息都必须通过物证、目击、记录或人物选择落地。
- 主角不能凭空获得答案；每次突破都要付出时间、关系或资源代价。
- 未在 L0/L0.5/L2 承诺的大型组织、隐藏亲缘和能力体系不得临时加入。

## 人物约束
- 主角：林澈，负责调查异常并承担选择代价。
- 搭档：许岚，负责核验事实并提醒主角不要越界。
- 对手：周砚，隐藏关键线索但必须留下可追踪破绽。
"""


def _regression_characters() -> str:
    return """# L0.5 人物角色卡

## 林澈
- 身份：基层巡检员。
- 动机：查清异常记录背后的真实责任。
- 伤口：曾因一次误判牵连无辜，因此拒绝无证据的结论。
- 关系：信任许岚，但会因为急于推进而与她冲突。

## 许岚
- 身份：档案修复师。
- 动机：保护记录完整性，避免事实被情绪覆盖。
- 关系：是林澈的搭档，也是事实边界的提醒者。

## 周砚
- 身份：旧案见证人。
- 动机：掩盖自己当年的选择。
- 约束：不能被写成全知反派，所有行动都必须留下痕迹。
"""


def _regression_outline(user: str) -> str:
    count = _regression_chapter_count(user, 3)
    rows = []
    for i in range(1, count + 1):
        rows.append(f"| {i} | 林澈 | 第{i}章 回声记录 | 追查第{i}个异常证据，确认当前选择的代价，并把未解伏笔留给下一章。 | 疑惧转为决心 |")
    return f"""【L1 分部概览】

* **部数：** 1 部
* **一句话钩子：** 巡检员林澈在逐章核验证据时，发现每个答案都要求他付出新的关系代价。

【L2 章节地图】

| 章次 | 视角 | 章名 | 核心任务 | 情绪 |
| --- | --- | --- | --- | --- |
{chr(10).join(rows)}

【L2.5 坑清单】

| 坑编号 | 类型 | 埋设章 | 回收章 | 内容 |
| --- | --- | --- | --- | --- |
| F1 | 证据 | 1 | {count} | 第一章出现的异常记录在终章解释真实来源。 |
"""


def _regression_beats(user: str) -> str:
    count = _regression_chapter_count(user, 3)
    start, end = 1, count
    m = re.search(r"只生成第\s*(\d{1,4})\s*-\s*(\d{1,4})\s*章", user or "")
    if m:
        start = max(1, int(m.group(1)))
        end = min(count, int(m.group(2)))
    blocks = ["# L2.7 场景节拍"]
    for i in range(start, end + 1):
        blocks.append(f"""## 第 {i} 章《回声记录》
| Beat | POV | 地点 | 时间 | 场景目标 | 冲突 | 转折 | 情绪变化 | 伏笔动作 | 必守事实 | 禁止漂移 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 林澈 | 巡检站 | 当日清晨 | 发现异常记录 | 记录缺页 | 许岚指出缺口可追踪 | 困惑到警觉 | 埋下记录缺页 | 林澈只能按证据推进 | 不得凭空破案 |
| 2 | 林澈 | 旧档案室 | 当日午后 | 核验证物 | 周砚回避提问 | 证物编号与旧案相连 | 警觉到压迫 | 推进旧案线索 | 周砚留下破绽 | 不新增大型组织 |
| 3 | 林澈 | 夜间街口 | 当夜 | 作出选择 | 继续查会牵连同伴 | 林澈保留证物并承担代价 | 压迫到决心 | 标记下一章追踪点 | 章末出口清楚 | 不提前回收终章伏笔 |""")
    return "\n\n".join(blocks)


def _regression_quality_report(ch_num: int, final: bool = False) -> str:
    if final:
        return """裁决：通过

## 全书一致性
- 章节边界、人物身份、时间线和伏笔生命周期在回归样本中保持一致。

## 样本章抽查
- 未发现阻断成品交付的硬伤。

## 风险章清单
- 无。

## 必修项
- 无。

## 建议项
- 生产项目仍需使用真实模型进行文学质量判断。
"""
    return f"""裁决：通过

## 15维评分
| 维度 | 分数(0-10) | 问题 | 必改或建议 |
| --- | --- | --- | --- |
| 结构 | 8 | 第 {ch_num} 章完成当前任务 | 建议 |
| 人物 | 8 | 动机清晰 | 建议 |
| 节拍覆盖 | 8 | 三个 beat 均有对应场景 | 建议 |

## 全书一致性
- 当前章未发现阻断级冲突。

## 跨章整合
- 章末出口清楚，保留下一章追踪点。

## 节拍覆盖
- 无漏 beat、乱序、改 POV 或提前泄露后文。

## 必改项
- 无。

## 建议项
- 生产项目需用真实模型复审文采与类型爽点。
"""


def _regression_truth_delta(stage: str, user: str) -> str:
    ch_num = _regression_chapter_number(stage, user)
    data = {
        "facts": [
            {
                "category": "character",
                "key": "林澈",
                "value": "林澈按证据推进调查，不能凭空获得答案。",
                "chapters": [ch_num],
                "evidence": "回归 provider 生成的章节骨架",
            },
            {
                "category": "timeline",
                "key": f"第{ch_num}章出口",
                "value": "当前章完成一个证据推进点，并把未解伏笔留给后续章节。",
                "chapters": [ch_num],
            },
        ],
        "conflicts": [],
        "chapters": {
            str(ch_num): {
                "title": f"第{ch_num}章 回声记录",
                "pov": "林澈",
                "time_anchor": "回归样本时间线",
                "location": "巡检站与旧档案室",
                "exit_state": "证据被保留，下一章继续追踪",
            }
        },
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def _regression_topic_candidates() -> str:
    return json.dumps({
        "candidates": [
            {
                "title": "回声巡检员",
                "alternate_titles": ["我在旧档案里追凶", "每份记录都在说谎"],
                "audience_channel": "male",
                "primary_genre": "xuanyi",
                "genre_tags": ["mystery_case", "counterattack"],
                "tone_tags": ["悬疑", "群像"],
                "seed": "一名城市设施巡检员发现，每次修正旧档案中的一处错误，现实都会多出一件只有他记得的案件。他必须用现场证据判断哪份记录才是真实。",
                "core_hook": "改正档案会改写现实，但主角只能信现场证据。",
                "protagonist": "城市设施巡检员",
                "contrast": "最不起眼的基层工位，却是唯一能发现现实被改写的人。",
                "mechanism": "错误档案只能修正一次，且每次都会永久丢失一段个人记忆。",
                "key_relationships": ["与法医搭档互相校验证据", "与档案室管理员形成信任拉扯"],
                "opening_plan": ["第1章：巡检单上出现尚未发生的死亡记录。", "第2章：主角修正时间后，死者复活但案发现场仍在。", "第3章：现场证据指向主角丢失的一段记忆。"],
                "differentiation": "以城市基础设施和证据闭环为核心，不使用榜单作品的人物、关系或情节。",
                "evidence": ["榜单中强冲突与身份反差标题信号活跃", "悬疑机制可以在前三章快速兑现"],
                "risks": ["规则过多会压低追读，需要保持单一核心代价", "榜单快照不能证明收益"],
                "confidence": "medium",
            },
            {
                "title": "末班公交不载活人",
                "alternate_titles": ["我给异常站点当售票员", "零点后的第十三站"],
                "audience_channel": "male",
                "primary_genre": "xuanyi",
                "genre_tags": ["infinite_flow", "mystery_case"],
                "tone_tags": ["暗黑", "悬疑"],
                "seed": "失业青年成为末班公交售票员，只有他能看见乘客车票上的死亡时间。每晚他必须在终点前找出一张伪造车票，否则全车人都会被留在不存在的站点。",
                "core_hook": "一辆公交车就是每晚更新的生存谜面。",
                "protagonist": "临时售票员",
                "contrast": "对城市一无所知的外地人，却要保护熟悉每个站点的乘客。",
                "mechanism": "车票只显示一条可验证的死亡线索，判断错误会使下一站永久消失。",
                "key_relationships": ["与只说站名的老司机合作", "与每晚都在同一站上车的女孩互相试探"],
                "opening_plan": ["第1章：第一张车票写着主角自己的死亡时间。", "第2章：他用线索救下乘客，却让一座站牌从地图上消失。", "第3章：伪造车票的持有人认得主角失踪多年的兄长。"],
                "differentiation": "固定公交线构成封闭谜面，依靠可验证车票而非通用系统升级。",
                "evidence": ["题材场景与疑问钩子易于形成一句话卖点", "章末可用新站点稳定制造追读点"],
                "risks": ["单元结构可能重复，需要长线人物目标", "需避免套用常见规则怪谈桥段"],
                "confidence": "medium",
            },
            {
                "title": "我的废品站通往灾后世界",
                "alternate_titles": ["今日废铁，明日救命", "我用破烂换回一座城"],
                "audience_channel": "male",
                "primary_genre": "kehuan",
                "genre_tags": ["apocalypse", "business", "counterattack"],
                "tone_tags": ["爽文", "群像"],
                "seed": "废品回收站老板发现一台只在雨夜启动的压缩机，能把现代废品送往灾后城市换取未来材料。每次交易都会使两个世界的灾难时钟同时向前走一格。",
                "core_hook": "别人眼里的破烂，是未来城市的救命物资。",
                "protagonist": "濒临破产的废品站老板",
                "contrast": "处理最廉价物品的人，却掌握两个世界最稀缺的交易渠道。",
                "mechanism": "只能交易被原主人明确废弃的物品，且必须公开记账才能保持通道。",
                "key_relationships": ["与灾后城市物资官建立跨世界信任", "与当地拆迁队在现实中对抗"],
                "opening_plan": ["第1章：破产当夜，一箱废弃滤芯换回一枚未来电池。", "第2章：主角用电池解决断电危机，却看到灾难时钟第一次前进。", "第3章：未来买家提出一张无法完成的城市救援清单。"],
                "differentiation": "以公开记账和废弃物权属为规则，把经营爽点与道德选择绑定。",
                "evidence": ["身份反差和金手指信号可以组成清晰标题", "经营结构适合长篇持续扩展"],
                "risks": ["交易规则若失去代价会快速失压", "长篇需要在经营之外建立人物弧线"],
                "confidence": "medium",
            },
        ]
    }, ensure_ascii=False, indent=2)


def _call_regression_role(prov: dict, model: str, role: dict, user: str,
                          stage: str, max_tokens: int = 4000) -> dict:
    normalized = (stage or "").upper()
    if normalized.startswith("S-1_TOPIC"):
        return _regression_response(_regression_topic_candidates())
    if normalized.startswith("TRUTH"):
        return _regression_response(_regression_truth_delta(stage, user))
    if normalized == "L0":
        return _regression_response(_regression_bible(user))
    if normalized in ("L0.5", "L0_5", "CHARACTERS"):
        return _regression_response(_regression_characters())
    if normalized == "L2_SCAFFOLD":
        return _regression_response("""【L1 分部概览】

第一部：回声调查。林澈逐章核对证据，最终锁定记录污染源。

【L2.5 坑清单】

1. 第1章埋设旧记录缺页，第3章回收缺页来源。
""")
    if normalized.startswith("L2_CANON"):
        match = re.search(r"覆盖至第\s*(\d+)\s*章", user)
        through = int(match.group(1)) if match else 0
        canon = f"""# 结构事实摘要（覆盖至第 {through} 章）

## 人物与关系
- 林澈是巡检员，只能按证据推进；许岚负责提醒证据边界。

## 已解锁能力
- 仅使用 L0 与已完成章节明确写出的能力，禁止重复解锁。

## 组织与地点
- 巡检站和旧档案室是既有地点，禁止创建同名敌对组织。

## 资源与数字
- 未明确定义的数量保持未定义，不得擅自改成确定总数。

## 未收伏笔
- 旧记录缺页仍需在计划回收章处理，不得提前揭底。

## 分部边界
- 当前只推进证据链，不得用新组织、隐藏身份或新能力跳过调查。

## 连续性要求
- 下一章承接上一章出口，每章只完成当前任务并留下可验证入口。
- 所有物件必须有来源、持有人、用途和去向；所有数字变化必须能回到前文依据。
- 已出现的身份、机构、能力、规则与地点不可换名后重复创建。
- 后部答案只能按分部计划逐步揭示，建议项不能当作已成立事实。
- 章节任务必须包含冲突、选择和直接后果，不能只写气氛或概念。
- 回归样本中的既有证据链必须保持连续，不能用巧合跳过验证。"""
        return _regression_response(canon)
    if normalized.startswith("L1.5_ARC_PLAN") or normalized.startswith("L1.5_ARC_REPAIR"):
        match = re.search(r"第\s*(\d+)\s*[-—至]\s*(\d+)\s*章", user)
        start, end = (int(match.group(1)), int(match.group(2))) if match else (1, 3)
        rows = []
        cursor = start
        while cursor <= end:
            right = min(end, cursor + 17)
            rows.append(f"| {cursor} | {right} | 推进证据单元 | 受阻后找到新证据 | 留下下一单元入口 | 不新增能力或漂移数字 | 不提前揭底 |")
            cursor = right + 1
        return _regression_response("| 起章 | 止章 | 单元目标 | 升级链与中点转折 | 单元出口 | 资源/能力/碎片上限 | 禁止提前发生 |\n|---|---|---|---|---|---|---|\n" + "\n".join(rows))
    if normalized.startswith("L1.5_ARC_AUDIT"):
        return _regression_response(json.dumps({"verdict": "通过", "issues": []}, ensure_ascii=False))
    if normalized.startswith("L2_BATCH_AUDIT"):
        match = re.search(r"覆盖至第\s*(\d+)\s*章", user)
        markers = [int(x) for x in re.findall(r"覆盖至第\s*(\d+)\s*章", user)]
        through = max(markers) if markers else 1
        canon = (f"# 结构事实摘要（覆盖至第 {through} 章）\n\n" +
                 "- 林澈按证据推进，许岚守住证据边界。\n" * 22)
        return _regression_response(json.dumps({"verdict": "通过", "issues": [], "updated_canon": canon}, ensure_ascii=False))
    if normalized.startswith(("L2_CH", "L2_REPAIR")):
        match = re.search(r"只输出第\s*(\d+)\s*[-—至]\s*(\d+)\s*章", user)
        start, end = (int(match.group(1)), int(match.group(2))) if match else (1, 1)
        rows = [f"| {idx} | 林澈 | 回声记录{idx} | 林澈核对第{idx}份证据并保留下一章追踪入口。 | 平 |"
                for idx in range(start, end + 1)]
        return _regression_response("\n".join(rows))
    if normalized == "L2" or normalized.startswith("L2_REWRITE"):
        return _regression_response(_regression_outline(user))
    if normalized.startswith("L2.7_AUDIT"):
        return _regression_response(json.dumps({"verdict": "通过", "issues": []}, ensure_ascii=False))
    if normalized.startswith("L3_CONTRACT"):
        return _regression_response(json.dumps({"verdict": "通过", "issues": []}, ensure_ascii=False))
    if normalized.startswith("L2.7"):
        return _regression_response(_regression_beats(user))
    if normalized.startswith("GATE") or normalized.startswith("STRUCTURE"):
        return _regression_response("""裁决：通过

## 结构关卡
- L0、L0.5 与 L2 在回归样本中保持一致。

## 必改项
- 无。
""")
    ch_num = _regression_chapter_number(stage, user)
    if normalized.startswith("L5_REVIEW"):
        return _regression_response(_regression_quality_report(ch_num))
    if normalized.startswith("L6_FINAL_AUDIT"):
        return _regression_response(_regression_quality_report(ch_num, final=True))
    if normalized.startswith(("L3", "L4", "L5_FIX", "L6", "L6_FINAL_REPAIR")):
        lo, hi = _regression_word_range(stage, user)
        seed = f"第{ch_num}章 回声记录\n\n林澈站在巡检站的旧窗前，把本章必须处理的证据重新摆到桌面。许岚提醒他，任何结论都要能回到记录、证物和人物选择本身。"
        return _regression_response(_regression_repeat_to_words(seed, min(hi, lo + 180)))
    return _regression_response("OK")


def _price_of(model: str, provider_kind: str = "") -> dict:
    if provider_kind in ("mlx", "regression") or model.startswith("mlx-") or model in ("local", "local-regression"):
        return {**NORTHDIPPER_PRICING["_local"], "unknown": False}
    # NorthDipper 模型价格表
    if model in NORTHDIPPER_PRICING:
        return {**NORTHDIPPER_PRICING[model], "unknown": False}
    # 模型名模糊匹配（如 deepseek-v4-flash-20250101）
    for key in NORTHDIPPER_PRICING:
        if key != "_local" and model.startswith(key):
            return {**NORTHDIPPER_PRICING[key], "unknown": False}
    return {"input": 1.0, "output": 5.0, "unknown": True}   # 未知模型保守兜底，但事件账本显式标记


def _call_model(prov: dict, model: str, system: str, user: str, max_tokens: int = 4000):
    if prov.get("config_error"):
        raise RuntimeError(prov["config_error"])
    if prov["kind"] == "regression":
        return _regression_response("OK")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
    }
    if prov["kind"] == "mlx":
        body["chat_template_kwargs"] = {"enable_thinking": False}
        body["temperature"] = 0.8
    elif not (model.startswith("anthropic/claude-") and re.search(r"-5(?:$|-)", model)) \
            and not model.startswith("openai/gpt-5"):
        body["temperature"] = 0.8
    data = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "ADNovelFactory/1.0"
    }
    if prov.get("key"):
        headers["Authorization"] = "Bearer " + prov["key"]
    req = urllib.request.Request(prov["endpoint"], data=data, headers=headers)
    if prov["kind"] == "mlx":
        response = urllib.request.urlopen(req, timeout=int(prov.get("timeout") or 300))
    else:
        opener = urllib.request.build_opener(_SameOriginHTTPSRedirectHandler())
        response = opener.open(req, timeout=int(prov.get("timeout") or 300))
    with response as r:
        raw = r.read().decode("utf-8", "ignore")
    try:
        return json.loads(raw)
    except Exception as e:
        raise RuntimeError(f"模型接口返回非 JSON：{e}；片段：{raw[:220]}")


# ---- 通用角色执行器：按角色卡 system + 上游产物，调模型产出，统一记账 ----

def _role_model_ref(cfg: dict, role_id: str) -> str:
    settings = cfg.get("agent_models") if isinstance(cfg.get("agent_models"), dict) else {}
    setting = settings.get(role_id) if role_id else None
    if isinstance(setting, dict):
        return (setting.get("model_ref") or "").strip()
    if isinstance(setting, str):
        return setting.strip()
    return ""


def _provider_default_model_ref(cfg: dict, provider_id: str) -> str:
    providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    profile = providers.get(provider_id) if provider_id else None
    if not isinstance(profile, dict) or not profile.get("enabled", False):
        return ""
    model = (_model_list_from_profile(profile) or [""])[0]
    return f"{provider_id}::{model}"


def _role_candidate_refs(cfg: dict, primary_ref: str, card_model: str) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    seen = set()
    providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    default_provider = _clean_config_text(cfg.get("provider", ""))

    def scope_of(ref: str) -> str:
        provider_id, _ = _split_model_ref(ref)
        provider_id = provider_id or default_provider
        profile = providers.get(provider_id) if provider_id else None
        kind = _clean_config_text(profile.get("kind", "")) if isinstance(profile, dict) else ""
        if provider_id == "regression" or kind == "regression":
            return "regression"
        if provider_id == "mlx" or kind == "mlx":
            return "local"
        return "remote"

    primary_scope = scope_of(primary_ref)
    primary_provider, primary_model = _split_model_ref(primary_ref)

    def canonical_model(value: str) -> str:
        return _clean_config_text(value).lower().rsplit("/", 1)[-1]

    def add(ref: str, reason: str):
        clean = (ref or "").strip()
        if not clean or clean in seen or scope_of(clean) != primary_scope:
            return
        seen.add(clean)
        refs.append((clean, reason))

    add(primary_ref, "primary")
    if card_model not in ("", "default"):
        add(card_model, "role_card")
    if primary_model:
        wanted = canonical_model(primary_model)
        for provider_id in sorted(providers.keys()):
            if provider_id == primary_provider:
                continue
            profile = providers.get(provider_id)
            if not isinstance(profile, dict) or not profile.get("enabled", False):
                continue
            matched = next((model for model in _model_list_from_profile(profile)
                            if canonical_model(model) == wanted), "")
            if matched:
                add(f"{provider_id}::{matched}", f"fallback_same_model_{provider_id}")
    add(_provider_default_model_ref(cfg, default_provider), "default_provider")
    for provider_id in sorted(providers.keys()):
        add(_provider_default_model_ref(cfg, provider_id), f"fallback_{provider_id}")
    if not refs:
        refs.append(("", "implicit_default"))
    return refs


def _friendly_call_error(exc: Exception, prov: dict) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        detail = exc.read().decode("utf-8", "ignore")[:240]
        return f"模型接口 {exc.code}：{detail}"
    if isinstance(exc, urllib.error.URLError):
        if prov.get("kind") == "mlx":
            return f"连不上本机 MLX(:8080)。先启动：scripts/mlx_server.sh start。原始：{exc}"
        return f"连不上模型接口：{exc}"
    return f"调用模型出错：{exc}"


def _is_transient_call_error(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in {408, 409, 425, 429, 500, 502, 503, 504}
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return True
    message = str(exc).lower()
    return any(marker in message for marker in (
        "timed out", "timeout", "connection reset", "remote end closed",
        "eof occurred in violation of protocol", "temporarily unavailable",
    ))


def _fallback_attempt_summary(attempts: list[dict]) -> str:
    if not attempts:
        return ""
    parts = []
    for item in attempts[:4]:
        status = "OK" if item.get("ok") else "FAIL"
        label = item.get("ref") or item.get("provider") or "default"
        if item.get("model"):
            label += f" / {item.get('model')}"
        if item.get("error"):
            parts.append(f"{status} {label}: {item.get('error')[:120]}")
        else:
            parts.append(f"{status} {label}")
    if len(attempts) > 4:
        parts.append(f"... +{len(attempts) - 4}")
    return "；".join(parts)


def _call_role_once(role: dict, user_content: str, stage: str, provider_id: str,
                    model_hint: str, max_tokens: int) -> tuple[dict, dict, str, str]:
    prov = _provider(provider_id)
    if prov.get("config_error"):
        raise RuntimeError(prov["config_error"])
    if stage.startswith(("L2.7_AUDIT", "L3_CONTRACT")):
        prov["timeout"] = min(int(prov.get("timeout") or 60), 60)
    elif stage.startswith("L2.7"):
        prov["timeout"] = min(int(prov.get("timeout") or 60), 60)
    elif stage.startswith("L3_ch"):
        prov["timeout"] = min(int(prov.get("timeout") or 90), 90)
    elif stage.startswith(("L0.6_CHAR", "TRUTH_")):
        prov["timeout"] = min(int(prov.get("timeout") or 90), 90)
    elif stage.startswith(("L4_", "L5_", "L6_")):
        prov["timeout"] = min(int(prov.get("timeout") or 180), 180)
    model = _resolve_model(model_hint, prov)
    if prov.get("kind") == "regression":
        resp = _call_regression_role(prov, model, role, user_content, stage, max_tokens=max_tokens)
    else:
        resp = _call_model(prov, model, role["system"], user_content, max_tokens=max_tokens)
    text = resp["choices"][0]["message"]["content"]
    pollution = _artifact_pollution_issues(text, stage, report=True)
    if pollution:
        raise RuntimeError(f"{stage} 输出疑似被工具/代码助手元话语污染，已拒绝落盘：" + "；".join(pollution[:5]))
    return resp, prov, model, text


def _run_role(project_dir: str, role: dict, user_content: str, stage: str,
              model_override: str = "", max_tokens: int = 4000) -> dict:
    """任意写作/审查角色的统一执行路径。role 须已过 validate_card。"""
    cfg = _load_config()
    role_id = role.get("id", "")
    # 角色卡可指定模型；"default"/空 → 用项目默认 provider 的模型
    card_model = role.get("model", "default")
    want = model_override or _role_model_ref(cfg, role_id) or ("" if card_model in ("", "default") else card_model)
    t0 = time.time()
    attempts = []
    resp = prov = model = text = None
    for ref, reason in _role_candidate_refs(cfg, want, card_model):
        provider_id, want_model = _split_model_ref(ref)
        failed_prov = _provider(provider_id)
        failed_provider_id = str(failed_prov.get("provider_id") or "")
        remote_transport = (failed_prov.get("kind") == "openai"
                            or failed_provider_id == "northdipper"
                            or failed_provider_id.startswith("northdipper_"))
        bounded_batch_stage = stage.startswith(("L0.6_CHAR", "TRUTH_", "L2.7", "L3_", "L4_", "L5_", "L6_"))
        same_ref_limit = 1 if bounded_batch_stage else (3 if remote_transport else 1)
        for same_ref_attempt in range(1, same_ref_limit + 1):
            attempt_started = time.time()
            try:
                resp, prov, model, text = _call_role_once(
                    role, user_content, stage,
                    provider_id,
                    want_model if provider_id else ref,
                    max_tokens,
                )
                attempts.append({
                    "ref": ref or "default",
                    "reason": reason,
                    "retry": same_ref_attempt,
                    "provider": prov.get("provider_id", prov.get("kind", "")),
                    "model": model,
                    "ok": True,
                    "elapsed": round(time.time() - attempt_started, 2),
                })
                break
            except Exception as e:
                transient = _is_transient_call_error(e)
                attempts.append({
                    "ref": ref or "default",
                    "reason": reason,
                    "retry": same_ref_attempt,
                    "provider": failed_prov.get("provider_id", failed_prov.get("kind", provider_id)),
                    "model": want_model if provider_id else ref,
                    "ok": False,
                    "transient": transient,
                    "error": _friendly_call_error(e, failed_prov),
                    "elapsed": round(time.time() - attempt_started, 2),
                })
                if not transient or same_ref_attempt >= same_ref_limit:
                    break
                time.sleep(2 if same_ref_attempt == 1 else 5)
        if resp is not None:
            break

    if resp is None or prov is None or model is None or text is None:
        summary = _fallback_attempt_summary(attempts)
        return {
            "ok": False,
            "error": "模型调用失败，已尝试 provider fallback：" + summary,
            "stage": stage,
            "role": role.get("id"),
            "fallback_attempts": attempts,
            "fallback_summary": summary,
            "elapsed": round(time.time() - t0, 2),
        }

    usage = resp.get("usage", {}) or {}
    in_tok = int(usage.get("prompt_tokens", 0))
    out_tok = int(usage.get("completion_tokens", 0))
    p = _price_of(model, prov.get("kind", ""))
    cny = (in_tok * p["input"] + out_tok * p["output"]) / 1_000_000
    _log_cost(project_dir, stage, role.get("name", role.get("id", "?")), model, in_tok, out_tok, cny,
              provider=prov.get("provider_id", prov.get("kind", "")), pricing_unknown=bool(p.get("unknown")))
    fallback_used = len(attempts) > 1
    fallback_summary = _fallback_attempt_summary(attempts) if fallback_used else ""
    return {
        "ok": True, "text": text, "model": model, "stage": stage,
        "role": role.get("id"),
        "provider": prov.get("provider_id", prov.get("kind", "")),
        "provider_label": prov.get("label", ""),
        "fallback_used": fallback_used,
        "fallback_from": attempts[0].get("ref", "") if fallback_used and attempts else "",
        "fallback_attempts": attempts,
        "fallback_summary": fallback_summary,
        "pricing_unknown": bool(p.get("unknown")),
        "usage": {"input": in_tok, "output": out_tok},
        "cost": {"usd": round(cny / USD_TO_CNY, 6), "cny": round(cny, 4)},
        "elapsed": round(time.time() - t0, 2),
    }


def _artifact_pollution_issues(text: str, label: str = "产物", report: bool = False) -> list[str]:
    """Detect model wrapper/tool leakage before it reaches project artifacts."""
    raw = text or ""
    low = raw.lower()
    issues = []
    hard_patterns = [
        "plan mode", "current session", "claude code", "codex", "apply_patch",
        "tool call", "tool use", "read-only", "write plan file",
        "当前会话仍处于", "工具调用", "调用工具", "写入最小 plan 文件",
        "只读审查", "不能改文件", "无法修改文件",
    ]
    for pat in hard_patterns:
        if pat in low or pat in raw:
            issues.append(f"{label}包含元话语/工具状态：{pat}")
    if not report:
        bad_english = [
            "followed by", "muscle memory", "yesterday", "neither", "triumphant",
            "bounce",
        ]
        for pat in bad_english:
            if re.search(rf"\b{re.escape(pat)}\b", low):
                issues.append(f"{label}包含非目标语言片段：{pat}")
        words = re.findall(r"\b[A-Za-z][A-Za-z\-]{3,}\b", raw)
        allowed = {"POV", "Markdown", "JSON", "Kimi", "K2", "NovelFactory", "Reality"}
        suspicious = [w for w in words if w not in allowed]
        if len(suspicious) >= 15:
            issues.append(f"{label}英文词过多：{', '.join(suspicious[:6])}")
    return issues


def _local_result(text: str, stage: str, verdict: str = "") -> dict:
    out = {
        "ok": True,
        "text": text,
        "model": "local-rule",
        "stage": stage,
        "usage": {"input": 0, "output": 0},
        "cost": {"usd": 0.0, "cny": 0.0},
        "elapsed": 0.0,
    }
    if verdict:
        out["verdict"] = verdict
    return out


_TOPIC_PRIMARY_GENRES = {
    "xuanhuan", "xianxia", "dushi", "lishi", "kehuan", "youxi", "qihuan", "wuxia",
    "xuanyi", "guyan", "xianyan", "xuanhuan_yanqing", "xianxia_qiyuan", "qingchun", "danmei",
}
_TOPIC_GENRE_TAGS = {
    "eastern_xuanhuan", "eastern_xianxia", "cultivation", "rebirth", "transmigration", "system",
    "apocalypse", "infinite_flow", "mystery_case", "court_intrigue", "business", "farming",
    "sweet_romance", "strong_female", "no_cp", "double_male", "double_female", "revenge",
    "counterattack", "slice_of_life",
}
_TOPIC_TONE_TAGS = {"爽文", "热血", "轻松", "群像", "悬疑", "甜宠", "虐恋", "暗黑", "治愈", "权谋"}


def research_market(project_dir: str, payload: dict) -> dict:
    """S-1：只抓固定公开榜单元数据，并在本地生成可审计统计。"""
    if not project_dir:
        return {"ok": False, "error": "请先创建或选择项目，再进行选题调研。", "stage": "S-1_RESEARCH"}
    try:
        result = topic_research_mod.collect(
            project_dir,
            channel=payload.get("channel", "boy"),
            ranking=payload.get("ranking", "new"),
            period=payload.get("period", "date"),
            limit=payload.get("limit", 20),
            scope=payload.get("scope", "channel"),
            force=bool(payload.get("force", False)),
        )
    except Exception as exc:
        return {"ok": False, "error": f"公开榜单扫描失败：{exc}", "stage": "S-1_RESEARCH"}
    out = _local_result(result.get("report", ""), "S-1_RESEARCH")
    out["market_research"] = result.get("snapshot") or {}
    out["cached"] = bool(result.get("cached"))
    out["artifact"] = "S-1_market_research.json"
    return out


def topic_research_get(project_dir: str, payload: dict) -> dict:
    snapshot = topic_research_mod.load_snapshot(project_dir)
    archive = topic_research_mod.load_candidates(project_dir)
    out = _local_result(topic_research_mod.snapshot_report(snapshot) if snapshot else "", "S-1_GET")
    out["market_research"] = snapshot or None
    out["topic_candidates"] = archive.get("candidates") or []
    return out


def _topic_text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _topic_list(value, item_limit: int, count_limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        text = _topic_text(item, item_limit)
        if text and text not in out:
            out.append(text)
        if len(out) >= count_limit:
            break
    return out


def _topic_title_key(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", value or "").lower()


def _topic_title_conflict(title: str, source_titles: list[str]) -> bool:
    candidate = _topic_title_key(title)
    if len(candidate) < 4:
        return True
    for source in source_titles:
        key = _topic_title_key(source)
        if not key:
            continue
        if candidate == key or (len(key) >= 5 and (candidate in key or key in candidate)):
            return True
        if difflib.SequenceMatcher(None, candidate, key).ratio() >= 0.78:
            return True
    return False


def _topic_representative_entries(snapshot: dict, limit: int = 120) -> list[dict]:
    entries = [item for item in snapshot.get("entries", []) if isinstance(item, dict)]
    if snapshot.get("channel") != "all":
        return entries[:limit]
    selected = []
    selected_ids = set()
    per_channel = max(1, limit // 2)
    for channel in ("boy", "girl"):
        channel_entries = [
            item for item in entries
            if any(row.get("channel") == channel for row in item.get("appearances", []) if isinstance(row, dict))
        ]
        for item in channel_entries[:per_channel]:
            key = str(item.get("book_id") or item.get("title") or "")
            if key and key not in selected_ids:
                selected.append(item)
                selected_ids.add(key)
    for item in entries:
        if len(selected) >= limit:
            break
        key = str(item.get("book_id") or item.get("title") or "")
        if key and key not in selected_ids:
            selected.append(item)
            selected_ids.add(key)
    return selected[:limit]


def _sanitize_topic_candidates(raw: dict, snapshot: dict) -> tuple[list[dict], list[str]]:
    rows = raw.get("candidates") if isinstance(raw, dict) else None
    if not isinstance(rows, list):
        return [], ["根对象缺少 candidates 数组"]
    source_titles = [str(item.get("title") or "") for item in snapshot.get("entries", []) if isinstance(item, dict)]
    accepted = []
    problems = []
    seen_titles = set()
    for index, item in enumerate(rows[:5], 1):
        if not isinstance(item, dict):
            problems.append(f"候选 {index} 不是对象")
            continue
        title = _topic_text(item.get("title"), 40)
        audience = _topic_text(item.get("audience_channel"), 16)
        primary = _topic_text(item.get("primary_genre"), 32)
        genre_tags = [tag for tag in _topic_list(item.get("genre_tags"), 32, 6) if tag in _TOPIC_GENRE_TAGS]
        tone_tags = [tag for tag in _topic_list(item.get("tone_tags"), 12, 5) if tag in _TOPIC_TONE_TAGS]
        seed = _topic_text(item.get("seed"), 500)
        hook = _topic_text(item.get("core_hook"), 180)
        opening = _topic_list(item.get("opening_plan"), 220, 3)
        if title in seen_titles:
            problems.append(f"候选 {index} 与另一候选重名")
            continue
        if _topic_title_conflict(title, source_titles):
            problems.append(f"候选 {index} 的书名与榜单来源过近，已拒绝")
            continue
        if audience not in {"male", "female", "general", "experimental"}:
            problems.append(f"候选 {index} 的 audience_channel 不在 S0 白名单")
            continue
        if primary not in _TOPIC_PRIMARY_GENRES:
            problems.append(f"候选 {index} 的 primary_genre 不在 S0 白名单")
            continue
        if len(seed) < 12:
            problems.append(f"候选 {index} 的 seed 过短（至少 12 字）")
            continue
        if len(hook) < 12:
            problems.append(f"候选 {index} 的 core_hook 过短（至少 12 字）")
            continue
        if len(opening) != 3 or any(len(row) < 8 for row in opening):
            problems.append(f"候选 {index} 的 opening_plan 必须包含 3 条完整章节承诺")
            continue
        if len(seed) < 35:
            # Small local models often return a concise premise here while supplying
            # a complete hook. Reuse that accepted material instead of rejecting an
            # otherwise valid candidate or inventing new story facts.
            seed = _topic_text(f"{seed}。{hook}", 500)
        candidate = {
            "id": f"topic-{len(accepted) + 1}",
            "title": title,
            "alternate_titles": _topic_list(item.get("alternate_titles"), 40, 3),
            "audience_channel": audience,
            "primary_genre": primary,
            "genre_tags": genre_tags,
            "tone_tags": tone_tags,
            "seed": seed,
            "core_hook": hook,
            "protagonist": _topic_text(item.get("protagonist"), 100),
            "contrast": _topic_text(item.get("contrast"), 180),
            "mechanism": _topic_text(item.get("mechanism"), 240),
            "key_relationships": _topic_list(item.get("key_relationships"), 160, 4),
            "opening_plan": opening,
            "differentiation": _topic_text(item.get("differentiation"), 260),
            "evidence": _topic_list(item.get("evidence"), 180, 4),
            "risks": _topic_list(item.get("risks"), 180, 4),
            "confidence": _topic_text(item.get("confidence"), 20) or "medium",
        }
        seen_titles.add(title)
        accepted.append(candidate)
    if not 2 <= len(accepted) <= 3:
        problems.append(f"有效候选必须为 2-3 个，当前只有 {len(accepted)} 个")
    return accepted[:3], problems


def generate_topic_candidates(project_dir: str, payload: dict) -> dict:
    snapshot = topic_research_mod.load_snapshot(project_dir)
    if not snapshot or not snapshot.get("entries"):
        return {"ok": False, "error": "还没有可用的 S-1 榜单快照，请先扫描公开榜单。", "stage": "S-1_TOPIC_CANDIDATES"}
    role = roster_mod.get_role(project_dir, "market_analyst")
    if role is None:
        roster_mod.save_roster(project_dir, roster_mod.load_roster(project_dir))
        role = roster_mod.get_role(project_dir, "market_analyst")
    problems = roster_mod.validate_card(role) if role else ["选题分析师角色卡不存在"]
    if problems:
        return {"ok": False, "error": "选题分析师未通过上岗校验：" + "；".join(problems), "stage": "S-1_TOPIC_CANDIDATES"}
    representative_entries = _topic_representative_entries(snapshot)
    safe_entries = [{
        "best_rank": item.get("best_rank", item.get("rank")),
        "appearance_count": item.get("appearance_count", 1),
        "source_hits": [
            row.get("source_id") for row in item.get("appearances", [])[:8] if isinstance(row, dict)
        ],
        "title": item.get("title"), "category": item.get("category"),
        "subcategory": item.get("subcategory"), "status": item.get("status"),
        "word_count": item.get("word_count"), "heat": item.get("heat"),
        "updated_at": item.get("updated_at"),
    } for item in representative_entries]
    prompt = f"""根据以下公开榜单元数据和本地统计，提出 3 个彼此明显不同的原创小说选题。

严格边界：
1. 来源书名只用于分析标题信号，禁止复用或近似改写；禁止推测、复述来源作品的人物、关系、情节、设定或正文。
2. 榜单快照不等于市场需求、签约概率、流量或收益证明，风险项必须写明不确定性。
3. audience_channel 只能是 male/female/general/experimental。
4. primary_genre 只能从 {sorted(_TOPIC_PRIMARY_GENRES)} 中选择；genre_tags 只能从 {sorted(_TOPIC_GENRE_TAGS)} 中选择；tone_tags 只能从 {sorted(_TOPIC_TONE_TAGS)} 中选择。
5. 每个候选必须给出 3 条 opening_plan，分别对应前三章的冲突、选择与直接后果。
6. 只输出严格 JSON：{{"candidates": [{{"title":"", "alternate_titles":[], "audience_channel":"", "primary_genre":"", "genre_tags":[], "tone_tags":[], "seed":"", "core_hook":"", "protagonist":"", "contrast":"", "mechanism":"", "key_relationships":[], "opening_plan":[], "differentiation":"", "evidence":[], "risks":[], "confidence":"medium"}}]}}。

【本地统计】
{json.dumps(snapshot.get('stats') or {}, ensure_ascii=False)}

【代表性榜单元数据（{len(safe_entries)} / {len(snapshot.get('entries', []))} 本；完整样本已进入上方本地统计）】
{json.dumps(safe_entries, ensure_ascii=False)}
"""
    result = _run_role(project_dir, role, prompt, "S-1_TOPIC_CANDIDATES",
                       model_override=payload.get("model", ""), max_tokens=6000)
    if not result.get("ok"):
        return result
    parsed = _json_object_from_text(result.get("text") or "")
    candidates, validation = _sanitize_topic_candidates(parsed, snapshot)
    if validation or len(candidates) < 2:
        failed = dict(result)
        failed["ok"] = False
        failed["error"] = "选题候选未通过结构/原创性校验：" + "；".join(validation[:8])
        failed["topic_candidates"] = candidates
        return failed
    try:
        saved = topic_research_mod.save_candidates(
            project_dir, snapshot, candidates, result.get("model", ""), result.get("provider", "")
        )
    except Exception as exc:
        failed = dict(result)
        failed["ok"] = False
        failed["error"] = f"选题候选写盘失败，未进入 S0：{exc}"
        return failed
    result["text"] = saved.get("report", "")
    result["topic_candidates"] = candidates
    result["artifact"] = "S-1_topic_candidates.json"
    return result


def gen_bible(project_dir: str, payload: dict) -> dict:
    """L0 圣经：走「总编剧」角色卡（不再硬编码提示词）。"""
    seed = (payload.get("seed") or "").strip()
    if not seed:
        return {"ok": False, "error": "故事种子为空，先填一句你想写的故事。"}
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "chief_writer")
    if role is None:
        # 项目还没花名册 → 用默认花名册初始化后再取
        roster_mod.save_roster(project_dir, roster_mod.load_roster(project_dir))
        role = roster_mod.get_role(project_dir, "chief_writer")
    probs = roster_mod.validate_card(role) if role else ["总编剧角色卡不存在"]
    if probs:
        return {"ok": False, "error": "总编剧未通过上岗校验：" + "；".join(probs)}
    spec_ctx = _spec_context(project_dir, "L0圣经")
    user = f"""{spec_ctx}

故事种子：{seed}

请生成 L0 小说圣经。必须把 S0 项目规格转化为可执行的创作约束：
1. 频道、主类型和题材标签必须影响主线卖点、人物关系、节奏承诺和读者预期。
2. 全书目标字数、章节数、L3/L4厚度只作为结构尺度，不要在正文中机械提字数。
3. 给 L1/L2 后续大纲预留足够空间，避免把全部剧情压成单章梗概。
4. 如果故事种子含时间循环、预知、重生、系统、记忆交易等高风险规则，必须在 L0 内把「能做什么 / 不能做什么 / 代价 / 证据闭环」写成不自相矛盾的铁律。
5. 若种子表面存在悖论（例如只能向未来投递，却出现“未来来信”），必须在 L0 阶段给出无悖论解释（误认、伪造、延迟送达、记忆封存等），禁止把“向过去寄信”留给大纲阶段临时解决。
6. 所有关键物件、邮资、血迹、伤口、记忆副作用等物理痕迹，必须能在后续大纲中闭环；不要只写情绪概念。
7. 输出只用 Markdown，不要解释，不要代码围栏。
"""
    return _run_role(project_dir, role, user, "L0",
                     model_override=payload.get("model", ""))


def _read_stage_file(project_dir: str, fname: str) -> str:
    p = os.path.join(project_dir, fname)
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _write_stage_file(project_dir: str, fname: str, text: str) -> None:
    if not project_dir:
        raise ValueError("project_dir 为空，无法写入阶段产物")
    os.makedirs(project_dir, exist_ok=True)
    path = os.path.join(project_dir, fname)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


# ---- S0 项目规格：频道/题材/篇幅/章节数的全流程硬约束 ----

def _spec_path(project_dir: str) -> str:
    return os.path.join(project_dir, "project_spec.json")


def _load_spec(project_dir: str) -> dict:
    try:
        with open(_spec_path(project_dir), encoding="utf-8") as f:
            spec = json.load(f)
        if isinstance(spec, dict):
            return spec
    except Exception:
        pass
    return {}


def _spec_required_block_reason(project_dir: str) -> str:
    spec = _load_spec(project_dir)
    if not spec:
        return "缺少 S0 项目规格 project_spec.json：旧项目需先保存/迁移 S0 规格，禁止按默认规格继续生成。"
    required = [
        "spec_fingerprint", "audience_channel", "primary_genre", "genre_tags",
        "target_total_words", "chapter_count", "l3_words", "l4_words",
    ]
    missing = [k for k in required if spec.get(k) in (None, "", [], {})]
    if missing:
        return "S0 项目规格字段不完整：" + "、".join(missing) + "。请回 S0 页面保存后再继续。"
    if not (spec.get("chapter_count") or {}).get("value"):
        return "S0 项目规格缺少目标章节数，无法约束 L2/L3/L4。"
    return ""


def _require_spec(project_dir: str):
    reason = _spec_required_block_reason(project_dir)
    if reason:
        return {"ok": False, "error": reason, "blocked_by_spec": True}
    return None


def _spec_fingerprint(project_dir: str) -> str:
    return (_load_spec(project_dir).get("spec_fingerprint") or "").strip()


def _range_text(spec: dict, key: str, fallback_min: int, fallback_max: int) -> str:
    data = spec.get(key) or {}
    lo = int(data.get("min") or fallback_min)
    hi = int(data.get("max") or fallback_max)
    return f"{lo}-{hi}"


def _range_values(spec: dict, key: str, fallback_min: int, fallback_max: int) -> tuple[int, int]:
    data = spec.get(key) or {}
    try:
        lo = int(data.get("min") or fallback_min)
        hi = int(data.get("max") or fallback_max)
    except Exception:
        return fallback_min, fallback_max
    return max(1, lo), max(lo, hi)


def _effective_word_count(text: str) -> int:
    """Chinese web-fiction friendly count: CJK chars + latin/digit word tokens."""
    raw = text or ""
    cjk = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", raw)
    latin = re.findall(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*", raw)
    return len(cjk) + len(latin)


def _stage_word_range(spec: dict, stage: str) -> tuple[int, int, str]:
    normalized = (stage or "").upper()
    if normalized.startswith("L3"):
        lo, hi = _range_values(spec, "l3_words", 2000, 3000)
        return lo, hi, "L3"
    lo, hi = _range_values(spec, "l4_words", 8000, 10000)
    return lo, hi, "L4"


def _word_count_check(project_dir: str, text: str, stage: str) -> dict:
    spec = _load_spec(project_dir)
    if not spec:
        return {"ok": True, "count": _effective_word_count(text), "min": 0, "max": 0, "stage": stage}
    lo, hi, contract_stage = _stage_word_range(spec, stage)
    count = _effective_word_count(text)
    return {
        "ok": lo <= count <= hi,
        "count": count,
        "min": lo,
        "max": hi,
        "stage": contract_stage,
    }


def _attach_word_count(out: dict, check: dict) -> dict:
    out["word_count"] = int(check.get("count") or 0)
    out["word_range"] = {"min": int(check.get("min") or 0), "max": int(check.get("max") or 0)}
    return out


def _word_count_error(ch_num: int, stage: str, check: dict) -> str:
    return (
        f"第 {ch_num} 章 {stage} 不符合 S0 字数硬约束："
        f"当前有效字数 {int(check.get('count') or 0)}，"
        f"要求 {int(check.get('min') or 0)}-{int(check.get('max') or 0)}。"
        "已拒绝进入下游。"
    )


def _l3_generation_soft_upper_ok(check: dict) -> bool:
    """Allow a narrow L3 draft overshoot to avoid infinite retry burn.

    L3 is an intermediate coverage draft. L4/L5/L6 still use the hard S0 ranges,
    but a slightly overlong L3 can safely move downstream and be trimmed/expanded
    by later stages. This is deliberately upper-only: short or empty drafts remain
    blocked because they cannot cover the scene contract.
    """
    count = int(check.get("count") or 0)
    lo = int(check.get("min") or 0)
    hi = int(check.get("max") or 0)
    if lo <= 0 or hi <= 0 or count <= hi:
        return False
    soft_hi = hi + max(120, int((hi - lo) * 0.9), int(hi * 0.25))
    return lo <= count <= soft_hi


def _l3_tail_near_min(check: dict) -> bool:
    count = int(check.get("count") or 0)
    lo = int(check.get("min") or 0)
    if lo <= 0 or count <= 0 or count >= lo:
        return False
    return (lo - count) <= max(120, int(lo * 0.12))


def _l3_tail_repairable_issues(issues: list[str], check: dict) -> bool:
    if not issues or not _l3_tail_near_min(check):
        return False
    allowed = ("正文疑似在句中截断", "不符合 S0 字数硬约束")
    if not any("正文疑似在句中截断" in item for item in issues):
        return False
    return all(any(marker in item for marker in allowed) for item in issues)


def _l3_join_tail_suffix(candidate: str, raw_suffix: str) -> str:
    base = (candidate or "").rstrip()
    suffix = _clean_model_markdown(raw_suffix or "")
    suffix = re.sub(r"^(补尾|续写|追加|修复|尾段)\s*[:：]\s*", "", suffix).strip()
    if not base or not suffix:
        return ""
    if len(suffix) > 700 and base[:80] in suffix:
        return ""
    if len(suffix) > 420:
        clipped = suffix[:420]
        cut = max([clipped.rfind(p) for p in "。！？!?…"] or [-1])
        if cut < 80:
            return ""
        suffix = clipped[:cut + 1].strip()
    overlap_max = min(40, len(base), len(suffix))
    for size in range(overlap_max, 0, -1):
        if base.endswith(suffix[:size]):
            suffix = suffix[size:].lstrip()
            break
    if not suffix:
        return ""
    separator = "\n\n" if base[-1] in "。！？!?…」』）》】\"'”’" else ""
    return base + separator + suffix


def _local_word_count_review(project_dir: str, ch_num: int, source_name: str, check: dict) -> dict:
    report = f"""裁决：返工

## S0 字数硬约束

- 待审文件：{source_name or '未知'}
- 当前有效字数：{int(check.get('count') or 0)}
- S0 要求：{int(check.get('min') or 0)}-{int(check.get('max') or 0)}

## 必改项

- 本章未达到 S0 单章厚度下限，必须回到 L4/L5 返工扩写：补足场景动作、对话压力、内心变化、环境与配角反应，但不得新增污染全书的大型设定。

## 建议项

- 扩写时优先沿 L2.7 beat 补场，不要靠空泛说明凑字。
"""
    artifact = f"L5_ch{ch_num}_review.md"
    try:
        _write_stage_file(project_dir, artifact, report)
    except Exception as e:
        return {"ok": False, "error": f"L5 字数硬约束报告写入失败，已阻断：{e}"}
    r = _local_result(report, f"L5_REVIEW_ch{ch_num}", "返工")
    r["source"] = source_name
    r["artifact"] = artifact
    r["blocked_by_spec"] = True
    invalidated = _discard_l5_acceptance(project_dir, ch_num)
    if invalidated:
        r["invalidated_accepted_artifact"] = invalidated
    return _attach_word_count(r, check)


def _local_previous_chapter_duplicate_review(project_dir: str, ch_num: int,
                                             source_name: str, issues: list[str], check: dict) -> dict:
    report = f"""裁决：返工

## 跨章重复硬伤

- 待审文件：{source_name or '未知'}
{chr(10).join(f'- {issue}' for issue in issues)}

## 必改项

- 当前章不得复写上一章已经完成的电话、动作、心理或场景推进。删除重复段落后，按本章 L2/L2.7 节拍从上一章的实际出口继续写；保留本章独有的关键转折与结尾。

## 建议项

- 返工后重跑 L5；本地重复检查会再次核验章节边界。
"""
    artifact = f"L5_ch{ch_num}_review.md"
    try:
        _write_stage_file(project_dir, artifact, report)
    except Exception as e:
        return {"ok": False, "error": f"L5 跨章重复报告写入失败，已阻断：{e}"}
    r = _local_result(report, f"L5_REVIEW_ch{ch_num}", "返工")
    r["source"] = source_name
    r["artifact"] = artifact
    r["blocked_by_cross_chapter_duplicate"] = True
    invalidated = _discard_l5_acceptance(project_dir, ch_num)
    if invalidated:
        r["invalidated_accepted_artifact"] = invalidated
    return _attach_word_count(r, check)


def _spec_mode(spec: dict) -> str:
    mode = str(spec.get("mode") or "production").strip().lower()
    return "regression" if mode == "regression" else "production"


def _chapter_count(spec: dict) -> int:
    data = spec.get("chapter_count") or {}
    try:
        count = int(data.get("value") or 12)
    except Exception:
        return 12
    if _spec_mode(spec) == "regression":
        return max(3, min(count, 10))
    return max(1, min(count, 800))


def _spec_context(project_dir: str, stage: str = "") -> str:
    spec = _load_spec(project_dir)
    if not spec:
        return "【S0 项目规格】\n未找到 project_spec.json。按默认通用规格执行，但建议先在界面保存 S0。"
    audience = spec.get("audience_channel", "general")
    primary = spec.get("primary_genre", "")
    genre_tags = "、".join(spec.get("genre_tags") or [])
    tone_tags = "、".join(spec.get("tone_tags") or [])
    total = spec.get("target_total_words", "")
    chapters = _chapter_count(spec)
    l3 = _range_text(spec, "l3_words", 2000, 3000)
    l4 = _range_text(spec, "l4_words", 8000, 10000)
    mode = "回归小规格" if _spec_mode(spec) == "regression" else "生产规格"
    fp = (spec.get("spec_fingerprint") or "")[:12]
    return f"""【S0 项目规格{(' · ' + stage) if stage else ''}】
模式：{mode}
频道：{audience}
主类型：{primary}
题材标签：{genre_tags or '无'}
调性标签：{tone_tags or '无'}
全书目标字数：{total}
目标章节数：{chapters}
L3 草稿厚度：{l3} 字
L4 扩写厚度：{l4} 字
规格指纹：{fp}
"""


# ---- L0.5 故事人物角色卡：给大纲/审查/改写提供稳定人物约束 ----

def _characters_file_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L0_characters.md")


def _characters_live_file_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L0_characters_live.md")


def _read_characters(project_dir: str) -> str:
    return _read_stage_file(project_dir, "L0_characters.md")


def _read_live_characters(project_dir: str) -> str:
    return _read_stage_file(project_dir, "L0_characters_live.md")


def _character_context(base: str, live: str = "") -> str:
    base_txt = (base or "").strip()
    live_txt = (live or "").strip()
    if live_txt:
        return f"""【L0.5 基础人物角色卡 · 硬约束】
{base_txt}

【L0.6 运行人物账本 · 随 L3 增量更新】
{live_txt}
"""
    return base_txt


def _write_characters(project_dir: str, text: str) -> None:
    if not project_dir:
        raise ValueError("project_dir 为空，无法写 L0_characters.md")
    os.makedirs(project_dir, exist_ok=True)
    tmp = _characters_file_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    os.replace(tmp, _characters_file_path(project_dir))


def _write_live_characters(project_dir: str, text: str) -> None:
    if not project_dir:
        raise ValueError("project_dir 为空，无法写 L0_characters_live.md")
    os.makedirs(project_dir, exist_ok=True)
    tmp = _characters_live_file_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    os.replace(tmp, _characters_live_file_path(project_dir))


def _looks_like_characters(text: str) -> bool:
    txt = (text or "").strip()
    if len(txt) < 500:
        return False
    anchors = ["人物", "角色", "目标", "动机", "关系", "禁止"]
    return sum(1 for x in anchors if x in txt) >= 4


def gen_characters(project_dir: str, payload: dict) -> dict:
    """L0.5 人物角色卡：从 L0 圣经提取/固化人物约束，写入 L0_characters.md。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "chief_writer")
    if role is None:
        roster_mod.save_roster(project_dir, roster_mod.load_roster(project_dir))
        role = roster_mod.get_role(project_dir, "chief_writer")
    probs = roster_mod.validate_card(role) if role else ["总编剧角色卡不存在"]
    if probs:
        return {"ok": False, "error": "总编剧未通过上岗校验：" + "；".join(probs)}
    bible = payload.get("bible") or _read_stage_file(project_dir, "L0_bible.md")
    if not bible.strip():
        return {"ok": False, "error": "还没有 L0 圣经，无法生成人物角色卡。"}
    spec_ctx = _spec_context(project_dir, "L0.5人物卡")
    user = f"""{spec_ctx}

请基于 S0 项目规格和下面的 L0 圣经，提取并固化【L0.5 人物角色卡】。

用途：这是后续大纲生成、结构审查、大纲改写、章节写作的硬约束，防止人物身份/动机/关系在返修中漂移。

输出要求：
1. 只输出 Markdown，不要解释，不要代码围栏。
2. 必须包含标题【L0.5 人物角色卡】。
3. 必须包含一个“人物总表”，列名至少包括：角色名、定位、显性目标、隐性需求/伤口、核心秘密/信息差、与主角关系、弧线起点、弧线终点、禁止漂移。
4. 必须包含“关系与动机约束”：写清关键人物为什么会接近/帮助/阻碍主角，不能只写抽象词。
5. 必须包含“写作禁止事项”：列出后续大纲不得随意新增的隐藏身份、机构、巧合档案、未铺垫泪点等。
6. 对 L0 没有明说但必须补齐的内容，可以做低成本推定，但要标注“推定”，且不得改变 L0 的核心设定。
7. 不要新造大型机构、隐藏身世、同批实验者、黑市档案、跨城监管组织，除非 L0 已明确存在。
8. 必须符合 S0 的频道、主类型、题材标签和调性标签；关系标签只约束关系表达，不得误改成另一个题材。

【L0 圣经】
{bible}
"""
    r = _run_role(project_dir, role, user, "L0.5", model_override=payload.get("model", ""),
                  max_tokens=3500)
    if r.get("ok"):
        txt = _clean_model_markdown(r.get("text") or "")
        if not _looks_like_characters(txt):
            return {"ok": False, "error": "人物角色卡生成结果不完整，已拒绝写入 L0_characters.md。"}
        try:
            _write_characters(project_dir, txt)
        except Exception as e:
            return {"ok": False, "error": f"人物角色卡写入 L0_characters.md 失败：{e}"}
        r["text"] = txt
    return r


def _ensure_characters(project_dir: str, bible: str, payload: dict) -> tuple[str, str]:
    """返回 (characters, error)。没有 L0.5 时自动生成，保证下游有稳定人物约束。"""
    inline = (payload.get("characters") or "").strip()
    if inline:
        return inline, ""
    existing = _read_characters(project_dir).strip()
    if existing:
        return _character_context(existing, _read_live_characters(project_dir)), ""
    r = gen_characters(project_dir, {"bible": bible, "model": payload.get("model", "")})
    if not r.get("ok"):
        return "", r.get("error") or "自动生成人物角色卡失败。"
    base = (r.get("text") or "").strip()
    return _character_context(base, _read_live_characters(project_dir)), ""


def _ensure_character_context(project_dir: str, bible: str, payload: dict) -> tuple[str, str]:
    """返回分层人物上下文：L0.5 基础卡 + L0.6 运行人物账本。"""
    chars, err = _ensure_characters(project_dir, bible, payload)
    if err:
        return "", err
    live = _read_live_characters(project_dir)
    if "【L0.6 运行人物账本" in chars:
        return chars, ""
    return _character_context(chars, live), ""


def _l3_character_digest(project_dir: str) -> str:
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return "未找到 chapters.json。"
    lines = ["【L3 人物来源摘要】"]
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        title = ch.get("title") or ""
        pov = ch.get("pov") or ""
        task = _clip_text(ch.get("task") or "", 220)
        text, fname = _stage_file_text(project_dir, ch, "L3")
        if not text.strip():
            lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 任务:{task} [缺L3]")
            continue
        limit = 2200 if len(chapters) <= 30 else 1200
        lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 文件:{fname} 任务:{task} L3摘录:{_clip_text(text, limit)}")
    out = "\n".join(lines)
    if len(out) > 36000:
        return out[:18000] + "\n...\n【L3 人物来源摘要后段】\n" + out[-17000:]
    return out


def _chapter_truth_stage_order(ch: dict, include_candidates: bool = False) -> list[str]:
    """Return accepted chapter layers for truth rebuilding.

    L5 files can be transient candidates while status is 待返工/已返工. Those drafts are
    useful for the next fix pass, but should not become whole-book facts until L5 passes.
    """
    if include_candidates:
        return ["L6", "L5", "L4", "L3"]
    status = ch.get("status") or ""
    if status == "L6成品":
        return ["L6", "L5", "L4", "L3"]
    if status == "已审查":
        return ["L5", "L4", "L3"]
    if status == "L4扩容":
        return ["L4", "L3"]
    if status in ("待返工", "已返工"):
        return ["L4", "L3"]
    if status == "L3草稿":
        return ["L3"]
    return ["L6", "L5", "L4", "L3"] if not status else ["L3"]


def _best_truth_sources(project_dir: str, include_candidates: bool = False) -> list[dict]:
    """Collect accepted chapter layers for truth rebuilding."""
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return []
    out = []
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        title = ch.get("title") or ""
        pov = ch.get("pov") or ""
        task = _clip_text(ch.get("task") or "", 220)
        best_text = ""
        best_name = ""
        best_stage = ""
        for stage in _chapter_truth_stage_order(ch, include_candidates=include_candidates):
            text, fname = _stage_file_text(project_dir, ch, stage)
            if text.strip():
                best_text = text
                best_name = fname
                best_stage = stage
                break
        if not best_text.strip():
            continue
        out.append({
            "id": cid,
            "title": title,
            "pov": pov,
            "task": task,
            "stage": best_stage,
            "file": best_name,
            "text": best_text,
        })
    return out


def _truth_digest_from_sources(sources: list[dict], total_chapters: int = 0) -> str:
    lines = ["【最新章节事实来源摘要】"]
    count = total_chapters or len(sources)
    for item in sources:
        cid = int(item.get("id") or 0)
        title = item.get("title") or ""
        pov = item.get("pov") or ""
        task = item.get("task") or ""
        best_name = item.get("file") or ""
        best_stage = item.get("stage") or ""
        best_text = item.get("text") or ""
        if count <= 10:
            limit = 16000
        elif count <= 30:
            limit = 6000
        else:
            limit = 1600
        lines.append(
            f"- 第 {cid} 章《{title}》视角:{pov} 文件:{best_name} 层级:{best_stage} "
            f"任务:{task} 摘录:{_clip_text(best_text, limit)}"
        )
    out = "\n".join(lines)
    if len(out) > 40000:
        return out[:20000] + "\n...\n【最新章节事实来源摘要后段】\n" + out[-19000:]
    return out


def _best_truth_digest(project_dir: str) -> str:
    """Rebuild truth from accepted chapter layers, not stale L3 drafts or failed L5 candidates."""
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return "未找到 chapters.json。"
    sources = _best_truth_sources(project_dir, include_candidates=bool(payload.get("include_candidates", False)))
    if not sources:
        return "未找到可用章节正文。"
    return _truth_digest_from_sources(sources, total_chapters=len(chapters))


def _character_ledger_prompt(project_dir: str, base: str, live: str, source: str, mode: str) -> str:
    spec_ctx = _spec_context(project_dir, f"L0.6运行人物账本·{mode}")
    return f"""{spec_ctx}

你正在维护【L0.6 运行人物账本】。它不是替代 L0.5 基础人物卡，而是随着 L3 草稿落成，对新出现的人物、别名、关系互动、章节内事实、关系变化进行增量记录，供 L4 扩写、L5 返工、L6 润色参照。

硬规则：
1. L0.5 基础人物卡是最高约束，不得被 L0.6 改写。
2. L3 中若出现与 L0.5 冲突的姓名、身份、亲属关系、职业、性别、年龄、动机，只能写入「冲突待审」，不得当作新事实固化。
3. 允许记录 L3 新出现的低成本配角、称呼、互动证据、关系变化、承诺、伤口暴露、秘密暴露、章节出场。
4. 人物账本必须便于 L4 使用：写清“谁与谁发生了什么互动”“这会怎样约束下一次出场”。
5. 输出完整的【L0.6 运行人物账本】，不是差分说明；不要解释，不要代码围栏。

输出结构必须包含：
【L0.6 运行人物账本】
## 正名表
## 新增/活跃配角
## 关系互动账
## 章节出场索引
## 已确认人物事实
## 冲突待审
## L4 写作提醒

【L0.5 基础人物角色卡 · 不可改写】
{base}

【现有 L0.6 运行人物账本】
{live or "无"}

【本轮来源 · {mode}】
{source}
"""


def update_character_ledger(project_dir: str, payload: dict) -> dict:
    """L3 落成后增量更新 L0.6 运行人物账本，供 L4+ 使用。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "chief_writer")
    probs = roster_mod.validate_card(role) if role else ["总编剧角色卡不存在"]
    if probs:
        return {"ok": False, "error": "人物账本维护角色未通过上岗校验：" + "；".join(probs)}
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    base, err = _ensure_characters(project_dir, bible, payload)
    if err:
        return {"ok": False, "error": err}
    base = _read_characters(project_dir).strip() or base
    live = _read_live_characters(project_dir)
    chapter_text = payload.get("text") or _read_stage_file(project_dir, f"L3_ch{ch_num}.md")
    if not chapter_text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章还没有 L3 草稿，无法更新运行人物账本。"}
    ch = _chapter_by_id(project_dir, ch_num)
    source = f"""章节地图：{_chapter_map_line(ch)}

【第 {ch_num} 章 L3 草稿】
{chapter_text}
"""
    user = _character_ledger_prompt(project_dir, base, live, source, f"第{ch_num}章增量")
    # L0.6 是结构化档案维护，不应每章占用总编剧的高质量模型配额。
    # 未显式覆盖时沿用 truth_archivist 的快速模型映射；总编剧仍只负责 L0/L2 创作。
    ledger_model = payload.get("model", "") or _role_model_ref(_load_config(), "truth_archivist")
    r = _run_role(project_dir, role, user, f"L0.6_CHAR_ch{ch_num}",
                  model_override=ledger_model, max_tokens=5000)
    if r.get("ok"):
        txt = _clean_model_markdown(r.get("text") or "")
        if "L0.6" not in txt or len(txt) < 400:
            return {"ok": False, "error": "运行人物账本更新结果不完整，已拒绝写入。"}
        try:
            _write_live_characters(project_dir, txt)
        except Exception as e:
            return {"ok": False, "error": f"运行人物账本写入失败：{e}"}
        r["text"] = _character_context(base, txt)
    return r


def rebuild_character_ledger(project_dir: str, payload: dict) -> dict:
    """从现有全书 L3 重建 L0.6 运行人物账本，给旧项目补层。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "chief_writer")
    probs = roster_mod.validate_card(role) if role else ["总编剧角色卡不存在"]
    if probs:
        return {"ok": False, "error": "人物账本维护角色未通过上岗校验：" + "；".join(probs)}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    base, err = _ensure_characters(project_dir, bible, payload)
    if err:
        return {"ok": False, "error": err}
    base = _read_characters(project_dir).strip() or base
    source = _l3_character_digest(project_dir)
    if "[缺L3]" in source and "L3摘录" not in source:
        return {"ok": False, "error": "没有可用 L3 草稿，无法重建运行人物账本。"}
    user = _character_ledger_prompt(project_dir, base, "", source, "全书L3重建")
    ledger_model = payload.get("model", "") or _role_model_ref(_load_config(), "truth_archivist")
    r = _run_role(project_dir, role, user, "L0.6_CHAR_REBUILD",
                  model_override=ledger_model, max_tokens=6500)
    if r.get("ok"):
        txt = _clean_model_markdown(r.get("text") or "")
        if "L0.6" not in txt or len(txt) < 500:
            return {"ok": False, "error": "运行人物账本重建结果不完整，已拒绝写入。"}
        try:
            _write_live_characters(project_dir, txt)
        except Exception as e:
            return {"ok": False, "error": f"运行人物账本写入失败：{e}"}
        r["text"] = _character_context(base, txt)
    return r


# ---- 结构关卡裁决持久化（gate.json）----
# 与记账不同：写盘失败必须阻断 review_structure，否则审查重新失去约束力。

def _gate_path(project_dir: str) -> str:
    return os.path.join(project_dir, "gate.json")


def _stage_file_sha256(project_dir: str, fname: str) -> str:
    p = os.path.join(project_dir, fname)
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def _write_gate(project_dir: str, verdict: str, report: str,
                model: str = "", override: bool = False, note: str = "") -> None:
    """写结构关卡裁决。失败抛异常，由调用方决定如何上报（不静默吞掉）。"""
    if not project_dir:
        raise ValueError("project_dir 为空，无法写 gate.json")
    os.makedirs(project_dir, exist_ok=True)
    rec = {
        "verdict": verdict,            # 通过 / 打回 / 未知
        "report": report,             # 审查报告全文
        "model": model,
        "override": override,         # True = 人工放行
        "note": note,
        "outline_sha256": _stage_file_sha256(project_dir, "L2_outline.md"),
        "bible_sha256": _stage_file_sha256(project_dir, "L0_bible.md"),
        "characters_sha256": _stage_file_sha256(project_dir, "L0_characters.md"),
        "spec_fingerprint": _spec_fingerprint(project_dir),
        "ts": _now(),
    }
    # 先写临时文件再原子替换，避免半截文件
    tmp = _gate_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, indent=2))
    os.replace(tmp, _gate_path(project_dir))


def _read_gate(project_dir: str) -> dict:
    """读结构关卡裁决；不存在或损坏返回 {}。"""
    try:
        with open(_gate_path(project_dir), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _gate_block_reason(project_dir: str) -> str:
    """章节生成前的关卡检查。返回拦截原因（非空=拦截），空串=放行。"""
    spec_block = _spec_required_block_reason(project_dir)
    if spec_block:
        return spec_block
    outline = _read_stage_file(project_dir, "L2_outline.md")
    coverage_error = _outline_coverage_error(outline, _chapter_count(_load_spec(project_dir)))
    if coverage_error:
        return coverage_error + " 请先补齐大纲，缺章属于数据不完整，不能人工放行。"
    gate = _read_gate(project_dir)
    if not gate:
        return "结构关卡尚未审查：先跑「结构审查官」过大纲，通过后才能动笔。"
    outline_hash = gate.get("outline_sha256", "")
    current_hash = _stage_file_sha256(project_dir, "L2_outline.md")
    if not outline_hash:
        return "结构 gate.json 缺少大纲校验：请重新跑结构关卡，或对当前大纲人工放行。"
    if not current_hash:
        return "找不到 L2_outline.md：结构关卡无法确认当前大纲，已拦截章节生成。"
    if outline_hash != current_hash:
        return "L2 大纲已变更：旧结构裁决失效，请重新跑结构关卡或人工放行当前大纲。"
    bible_hash = gate.get("bible_sha256", "")
    current_bible_hash = _stage_file_sha256(project_dir, "L0_bible.md")
    if not bible_hash:
        return "结构 gate.json 缺少 L0 圣经校验：请重新跑结构关卡，或对当前大纲人工放行。"
    if not current_bible_hash:
        return "找不到 L0_bible.md：结构关卡无法确认当前圣经，已拦截章节生成。"
    if bible_hash != current_bible_hash:
        return "L0 圣经已变更：旧结构裁决失效，请按当前圣经重新跑结构关卡或人工放行。"
    characters_hash = gate.get("characters_sha256", "")
    current_characters_hash = _stage_file_sha256(project_dir, "L0_characters.md")
    if not characters_hash:
        return "结构 gate.json 缺少 L0.5 人物卡校验：请重新跑结构关卡，或对当前大纲人工放行。"
    if not current_characters_hash:
        return "找不到 L0_characters.md：结构关卡无法确认当前人物卡，已拦截章节生成。"
    if characters_hash != current_characters_hash:
        return "L0.5 人物角色卡已变更：旧结构裁决失效，请重新跑结构关卡或人工放行。"
    gate_spec = (gate.get("spec_fingerprint") or "").strip()
    current_spec = _spec_fingerprint(project_dir)
    if current_spec and gate_spec and gate_spec != current_spec:
        return "S0 项目规格已变更：旧结构裁决失效，请按新规格重新生成/重审大纲，或人工放行当前版本。"
    if current_spec and not gate_spec:
        return "结构 gate.json 缺少 S0 规格指纹：请重新跑结构关卡，或对当前大纲人工放行。"
    verdict = gate.get("verdict", "")
    if gate.get("override"):
        return ""   # 人工放行，直接通行
    if verdict == "通过":
        return ""
    if verdict == "打回":
        return "结构审查被【打回】：请按审查意见改大纲并重审，或走人工放行（gate_override）。"
    # 未知 / 其它：审查结论未能确认，保守拦截
    return f"结构裁决未确认（verdict={verdict or '空'}）：请复核审查报告后重审或人工放行。"


def _extract_verdict(text: str) -> str:
    """从审查报告前部稳健抽取裁决；模型偶尔会先写一句说明再写“裁决：打回”。"""
    head = (text or "").strip()[:300]
    compact = head.replace(" ", "")
    if "裁决：打回" in compact or "裁决:打回" in compact or head.startswith("打回"):
        return "打回"
    if "裁决：通过" in compact or "裁决:通过" in compact or head.startswith("通过"):
        return "通过"
    first_line = head.split("\n", 1)[0]
    if "打回" in first_line:
        return "打回"
    if "通过" in first_line:
        return "通过"
    return "未知"


def _structure_gate_prompt(project_dir: str, bible: str, characters: str, outline: str) -> str:
    spec_ctx = _spec_context(project_dir, "Gate1结构关卡")
    return f"""{spec_ctx}

【圣经 L0】
{bible}

【L0.5 人物角色卡】
{characters}

【大纲 L1/L2/L2.5】
{outline}

请做「动笔前」结构关卡审查并给裁决。除结构节拍外，必须检查大纲是否违背 S0 项目规格、L0.5 的人物身份、动机、关系、秘密与禁止漂移项。

裁决边界：
1. 只有会导致 L3/L4 写作阶段卡死的结构性硬伤，才列入『必改项』并裁决「打回」。
2. 结构性硬伤包括：章节数明显不符合 S0、频道/主类型/题材承诺与大纲主线冲突、章节因果链断裂、人物身份/核心动机与 L0.5 直接冲突、关键伏笔有埋无收且未标注、时间线先后不可解、反派/主角关键行动没有任何可执行前提。
3. 「细节不够丰满」「转折略显突兀」「配角还可更立体」「某场戏可更有感染力」这类问题，若不影响框架动笔，只能列为『建议项』，不得因此打回。
4. L2 大纲只需要写出核心冲突、选择、锚点和后果；对话、完整场景、内心戏和情绪铺陈留给 L3/L4。
5. 若 S0 规定的章节数、L3/L4厚度导致某些细节应留到正文，不要因“未展开正文细节”打回；只审结构能不能承载这些厚度。

输出格式：
裁决：通过 / 打回（二选一，单独一行）
然后分『剧情逻辑』『人物动机』『伏笔布局』三节，各列问题（无问题写「无」）。
再列『建议项』：可后续优化但不阻断动笔的点。
最后列『必改项』：若打回，列出动笔前必须修正的点（编号）；若通过，写「无」。
"""


def _outline_table_rows(text: str, chapter_count: int = 0) -> dict[int, str]:
    rows: dict[int, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells:
            continue
        match = re.fullmatch(r"(?:第\s*)?(\d+)(?:\s*章)?", cells[0])
        if not match:
            continue
        chapter = int(match.group(1))
        if chapter < 1 or (chapter_count and chapter > chapter_count):
            continue
        rows[chapter] = line
    return rows


def _outline_sections(text: str) -> tuple[str, str]:
    raw = (text or "").strip()
    if not raw:
        return "", ""
    l2 = raw.find("【L2 章节地图】")
    l25 = raw.find("【L2.5 坑清单】")
    prefix = raw[:l2].strip() if l2 >= 0 else raw
    suffix = raw[l25:].strip() if l25 >= 0 else "【L2.5 坑清单】\n\n待章节地图完成后由结构关卡补充。"
    return prefix, suffix


def _outline_text_from_rows(prefix: str, rows: dict[int, str], suffix: str,
                            chapter_count: int) -> str:
    body = "\n".join(rows[idx] for idx in range(1, chapter_count + 1) if idx in rows)
    return f"""{prefix.strip()}

【L2 章节地图】

| 章次 | 视角 | 章名 | 核心任务 | 情绪 |
|------|------|------|----------|------|
{body}

{suffix.strip()}
""".strip() + "\n"


def _outline_parts_dir(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.parts")


def _outline_partial_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.partial.md")


def _outline_state_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline_state.json")


def _outline_candidate_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.generated.md")


def _outline_canon_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.canon.md")


def _outline_arc_plan_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.arc_plan.md")


def _outline_arc_audit_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_outline.arc_plan.audit.json")


def _write_outline_failure(project_dir: str, label: str, text: str) -> str:
    directory = os.path.join(project_dir, "outline_generation_failures")
    os.makedirs(directory, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label).strip("_") or "failure"
    path = os.path.join(directory, f"{time.strftime('%Y%m%d_%H%M%S')}_{safe}.md")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write((text or "").rstrip() + "\n")
    os.replace(path + ".tmp", path)
    return path


def _outline_arc_rows(text: str) -> list[tuple[int, int, str]]:
    arcs = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        try:
            start = int(re.sub(r"\D+", "", cells[0]))
            end = int(re.sub(r"\D+", "", cells[1]))
        except Exception:
            continue
        if start > 0 and end >= start:
            arcs.append((start, end, line))
    return arcs


def _outline_arc_coverage_error(text: str, start: int, end: int) -> str:
    arcs = _outline_arc_rows(text)
    covered = []
    for left, right, _ in arcs:
        covered.extend(range(left, right + 1))
    expected = list(range(start, end + 1))
    if covered == expected:
        return ""
    missing = sorted(set(expected) - set(covered))
    duplicate = sorted({idx for idx in covered if covered.count(idx) > 1})
    outside = sorted(set(covered) - set(expected))
    return f"弧线表覆盖错误：缺 {missing[:12]}，重复 {duplicate[:12]}，越界 {outside[:12]}。"


def _outline_desired_arc_ranges(prefix: str, start: int, end: int) -> list[tuple[int, int]]:
    parts = []
    for left_text, right_text in re.findall(r"第\s*(\d+)\s*[-—至]\s*(\d+)\s*章", prefix or ""):
        left, right = int(left_text), int(right_text)
        if right < start or left > end:
            continue
        clipped = (max(start, left), min(end, right))
        if clipped not in parts:
            parts.append(clipped)
    if not parts:
        parts = [(start, end)]
    parts.sort()
    ranges = []
    for left, right in parts:
        span = right - left + 1
        count = max(1, (span + 17) // 18)
        base, extra = divmod(span, count)
        cursor = left
        for idx in range(count):
            size = base + (1 if idx < extra else 0)
            ranges.append((cursor, cursor + size - 1))
            cursor += size
    return ranges


def _outline_arc_ranges_error(text: str, desired: list[tuple[int, int]]) -> str:
    actual = [(left, right) for left, right, _ in _outline_arc_rows(text)]
    if actual == desired:
        return ""
    return f"弧线表区间必须精确为 {desired}，实际为 {actual}。"


def _outline_arc_local_issues(text: str) -> list[str]:
    issues = []
    assertions = re.sub(r"(?:严禁|禁止)[^|。\n]{0,60}", "", text or "")
    if re.search(r"(?:系统.{0,12}解锁|解锁(?!第?\d*片蓝图|蓝图).{0,12}(?:功能|能力|权限|网络|模块|规则))", assertions):
        issues.append("弧线表出现“解锁”新能力；第89章后只能复用既有系统机制。")
    if any(term in text for term in ("因果债权抹杀", "规则共享", "临时透支权", "规则具现化", "产权公证")):
        issues.append("弧线表发明了 L0/L2 未定义的系统技能。")
    ending_178 = next((line for left, right, line in _outline_arc_rows(text) if right == 178), "")
    if ending_178 and "万亿" not in ending_178:
        issues.append("第二部最后单元没有把资产/可调用冥币推进到万亿级，无法承接第179章拍卖。")
    if "苏清雪" in assertions and any(term in assertions for term in ("复活", "回归", "归来", "洗白")):
        issues.append("苏清雪已在第89章物理死亡，不能复活或回归。")
    system_names = re.findall(r"系统(?:的)?[‘’“\"]([^‘’”\"]{2,24})[’”\"]", text or "")
    allowed_system = ("跨城交易", "批量契约", "善人光环", "冥币印钞厂")
    invented = sorted({name for name in system_names if not any(known in name for known in allowed_system)})
    if invented:
        issues.append("弧线表出现未定义系统能力：" + "、".join(invented[:8]))
    named_forces = set(re.findall(r"[‘’“\"]([^‘’”\"]{2,16}(?:商会|集团|财阀|教派|联盟|公会))[’”\"]", text or ""))
    named_forces = {name for name in named_forces if name not in ("黄泉商会", "黎明公会", "诡异代理人财团")}
    if len(named_forces) > 1:
        issues.append("全书弧线表新造大型势力过多：" + "、".join(sorted(named_forces)[:8]) + "；第二部只保留一个贯穿代理人势力。")
    if any(term in text for term in ("阳寿抵扣阴气", "阴差追缉豁免权", "免疫精神污染", "厉鬼员工罢工")):
        issues.append("弧线表使用了 L0/L0.5 不允许的代价替换、规则豁免或员工违约机制。")
    if any(term in text for term in ("十倍杠杆", "质押系统", "质押权限", "透支未来产能", "透支商会未来")):
        issues.append("弧线表用质押系统权限、未来产能或突发杠杆跳过了真实资产积累。")
    invented_phrases = (
        "怨气成本降低", "善人光环满级", "免死护盾", "契约反噬免疫",
        "精神力上限翻倍", "系统权限临时超频", "无限产能", "规则制定权",
        "万亿级资产并购规则", "跨城产权瞬时转移",
    )
    invented_hits = [term for term in invented_phrases if term in text]
    if invented_hits:
        issues.append("弧线表发明或升级了未定义能力：" + "、".join(invented_hits))
    for left, right, line in _outline_arc_rows(text):
        if right < 162 and "阳寿" in line:
            issues.append(f"单元 {left}-{right} 提前使用阳寿代价；L1 只允许在第162-178章竞拍前哨战使用。")
    return issues


def _outline_arc_money_issues(text: str, desired: list[tuple[int, int]]) -> list[str]:
    second = [item for item in desired if item[0] >= 90 and item[1] <= 178]
    if len(second) != 5:
        return []
    targets = ["1亿", "10亿", "100亿", "1000亿", "1万亿"]
    by_range = {(left, right): line for left, right, line in _outline_arc_rows(text)}
    issues = []
    for pair, target in zip(second, targets):
        line = by_range.get(pair, "")
        if target not in line:
            issues.append(f"单元 {pair[0]}-{pair[1]} 的出口资源必须明确达到约 {target}，形成十倍台阶。")
    return issues


def _outline_batch_local_issues(text: str, start: int, end: int) -> list[str]:
    issues = []
    assertions = re.sub(r"(?:严禁|禁止)[^|。\n]{0,60}", "", text or "")
    if re.search(r"(?:系统.{0,12}解锁|解锁.{0,12}(?:功能|能力|权限|网络|模块|规则))", assertions):
        issues.append("第89章后不得重复解锁或发明系统能力。")
    system_names = re.findall(r"系统(?:的)?[‘’“\"]([^‘’”\"]{2,24})[’”\"]", text or "")
    allowed_system = ("跨城交易", "批量契约", "善人光环", "冥币印钞厂")
    invented = sorted({name for name in system_names if not any(known in name for known in allowed_system)})
    if invented:
        issues.append("候选章节出现未定义系统能力：" + "、".join(invented[:8]))
    if end < 179 and any(term in text for term in ("系统是诡异之主", "规则漏洞的镜像", "彻底诡异化", "放弃所有冥币产权")):
        issues.append("第二部提前揭晓了第三部系统真相或终局代价。")
    if end < 162 and any(term in text for term in ("老鬼记忆完全", "老鬼彻底恢复", "所有碎片拼合", "完整蓝图拼合")):
        issues.append("在第二部后段前提前完成了老鬼/蓝图长程线。")
    if start <= 90 <= end and "跨城交易" in text and not any(token in text for token in ("12500", "1.25万", "一万二千五百")):
        issues.append("跨城交易若在第90章正式启动，必须沿用第34章固定启动成本12500冥币。")
    invented_phrases = (
        "怨气成本降低", "善人光环满级", "免死护盾", "契约反噬免疫",
        "精神力上限翻倍", "系统权限临时超频", "无限产能", "规则制定权",
        "万亿级资产并购规则", "跨城产权瞬时转移",
    )
    invented_hits = [term for term in invented_phrases if term in text]
    if invented_hits:
        issues.append("候选章节发明或升级了未定义能力：" + "、".join(invented_hits))
    if end < 162 and "阳寿" in text:
        issues.append("竞拍前哨战前不得使用阳寿作为交易或战斗代价。")
    if "契约投影" in text:
        issues.append("候选章节发明了“契约投影”；跨城联系只能使用既有跨城交易模块。")
    named_forces = set(re.findall(r"[‘’“\"]([^‘’”\"]{2,16}(?:商会|集团|财阀|教派|联盟|公会))[’”\"]", text or ""))
    named_forces = {name for name in named_forces if name not in ("黄泉商会", "黎明公会", "诡异代理人财团")}
    if named_forces:
        issues.append("候选章节新造了 L0.5 禁止的大型机构：" + "、".join(sorted(named_forces)) + "；请改为既有诡异代理人财团的地方买办/据点。")
    return issues


def _normalize_outline_forbidden_forces(text: str) -> str:
    allowed = {"黄泉商会", "黎明公会", "诡异代理人财团"}
    pattern = re.compile(r"([‘’“\"])([^‘’”\"]{2,16}(?:商会|集团|财阀|教派|联盟|公会))([’”\"])")

    def replace(match):
        name = match.group(2)
        if name in allowed:
            return name
        if name.endswith("联盟"):
            return "各竞拍者临时同盟"
        return "诡异代理人财团地方买办"

    normalized = pattern.sub(replace, text or "")
    normalized = re.sub(r"(?:黄泉商会)?副会长", "诡异代理人财团地方买办代表", normalized)
    system_pattern = re.compile(r"系统(?:的)?[‘’“\"]([^‘’”\"]{2,24})[’”\"]")
    allowed_system = ("跨城交易", "批量契约", "善人光环", "冥币印钞厂")

    def replace_system(match):
        name = match.group(1)
        if any(known in name for known in allowed_system):
            return match.group(0)
        return "既有冥币契约规则"

    return system_pattern.sub(replace_system, normalized)


def _build_outline_arc_plan(project_dir: str, role: dict, model_ref: str, audit_role: dict,
                            audit_model_ref: str, bible: str, characters: str,
                            prefix: str, suffix: str, rows: dict[int, str],
                            start: int, end: int) -> tuple[str, list[dict], dict]:
    existing = _read_stage_file(project_dir, "L2_outline.arc_plan.md").strip()
    source_text = prefix + "\n" + suffix + "\n" + "\n".join(rows[idx] for idx in sorted(rows))
    source_sha = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    audit_meta = {}
    try:
        with open(_outline_arc_audit_path(project_dir), encoding="utf-8") as f:
            audit_meta = json.load(f)
    except Exception:
        pass
    desired_ranges = _outline_desired_arc_ranges(prefix, start, end)
    if (existing and not _outline_arc_coverage_error(existing, start, end)
            and not _outline_arc_ranges_error(existing, desired_ranges)
            and not (_outline_arc_local_issues(existing) + _outline_arc_money_issues(existing, desired_ranges))
            and audit_meta.get("verdict") == "通过"
            and audit_meta.get("plan_sha256") == hashlib.sha256(existing.encode("utf-8")).hexdigest()
            and audit_meta.get("source_sha256") == source_sha):
        return existing, [], None
    arc_count = len(desired_ranges)
    ranges_text = "、".join(f"{left}-{right}" for left, right in desired_ranges)
    second_ranges = [item for item in desired_ranges if item[0] >= 90 and item[1] <= 178]
    money_curve_text = ""
    if len(second_ranges) == 5:
        targets = ["1亿", "10亿", "100亿", "1000亿", "1万亿"]
        money_curve_text = "第二部五个单元的总资产/可调用冥币出口固定为：" + "、".join(
            f"{left}-{right}章约{target}" for (left, right), target in zip(second_ranges, targets)
        ) + "。只能靠产权和产能逐级积累，禁止质押系统权限、透支未来产能或突然加杠杆。"
    fixed_rows = "\n".join(rows[idx] for idx in sorted(rows))
    prompt = f"""请为长篇小说尚未展开的第 {start}-{end} 章生成 L1.5 分段弧线表。
这是章节地图的节奏合同，不是正文，也不是逐章大纲。

只输出一个 Markdown 表格，禁止前言、总结、代码围栏、加粗、HTML 换行和公式。
表头固定：
| 起章 | 止章 | 单元目标 | 升级链与中点转折 | 单元出口 | 资源/能力/碎片上限 | 禁止提前发生 |
必须正好输出 {arc_count} 行数据；起章、止章两列只能写纯阿拉伯数字，每个其它单元格不超过 90 个汉字。
这 {arc_count} 行的起止章号已经由系统固定，必须逐行使用：{ranges_text}。禁止自行改动、合并或遗漏。

硬约束：
1. 每段 12-20 章，起止连续、无重叠、无缺口，必须正好覆盖第 {start}-{end} 章。
2. 每段只推进一个主要矛盾；前半铺垫与受挫，中点转折，后半支付代价并获得有限进展。
3. 第二部结束前只能拿到拍卖入场资格与规则锚点坐标，不能揭示系统镜像真相或终局代价。
4. 第三部按拍卖规则、联盟裂痕、背叛、老鬼最终记忆、终局竞拍逐级推进；最终代价只能在最后单元兑现。
5. 每段写清资金/产能、既有系统机制、蓝图碎片能推进到什么上限，防止每 18 章重置并打穿一条新城市。
6. 不新增与“黄泉商会”同名组织，不复活已死角色；第二部最多只允许一个贯穿性的“诡异代理人财团”，不要每段新造财阀/商会/教派。
7. 严禁发明任何新系统功能或带引号的新技能。只能复用 L0 已有：印冥币、精神力/怨气成本、阴气平衡、凶宅产权交易、厉鬼员工契约、做善事/阳气物品、重生记忆限制；以及既有 L2 明确写过的批量契约、跨城交易、善人光环。
8. 财力曲线必须服务“万亿拍卖”：第90章承接日产18000左右，第二部通过跨城产权网络逐级增长，到第178章必须具备接近万亿级总储备/资产调用能力；不得一批暴涨百倍，也不得到拍卖前仍只有几十万。
9. 蓝图总片数若要定义，只能在第一段定义一次并保持到底；也可以始终写“新增一片/阶段进度”而不擅定总数。
10. 拍卖日是固定节点，第179章才正式开场；不能提前或延后。
11. {money_curve_text or '资产曲线必须逐单元递增，不能用一次性杠杆跳到终局体量。'}

【L0】
{_clip_text(bible, 7000)}

【L0.5】
{_clip_text(characters, 8000)}

【L1 与 L2.5】
{_clip_text(prefix + chr(10) + suffix, 15000)}

【已固定章节地图】
{_clip_text(fixed_rows, 36000)}
"""
    calls = []
    result = _run_role(project_dir, role, prompt, f"L1.5_ARC_PLAN_ch{start}_{end}",
                       model_override=model_ref, max_tokens=3500)
    calls.append(result)
    if not result.get("ok"):
        return "", calls, result
    raw_plan = result.get("text") or ""
    plan = _clean_model_markdown(raw_plan)
    coverage_error = _outline_arc_coverage_error(plan, start, end)
    ranges_error = _outline_arc_ranges_error(plan, desired_ranges)
    if coverage_error or ranges_error:
        format_repair_prompt = prompt + f"""

【上一版弧线表】
{plan}

【格式硬错误】
{coverage_error or ranges_error}

请严格使用固定区间 {ranges_text}，只输出修正后的完整表格。"""
        format_repair = _run_role(project_dir, role, format_repair_prompt,
                                  f"L1.5_ARC_REPAIR_ch{start}_{end}",
                                  model_override=model_ref, max_tokens=3800)
        calls.append(format_repair)
        if not format_repair.get("ok"):
            return "", calls, format_repair
        plan = _clean_model_markdown(format_repair.get("text") or "")
        coverage_error = _outline_arc_coverage_error(plan, start, end)
        ranges_error = _outline_arc_ranges_error(plan, desired_ranges)
        if coverage_error or ranges_error:
            raw_path = _write_outline_failure(project_dir, "arc_plan_format", format_repair.get("text") or plan)
            return "", calls, {"ok": False, "error": (coverage_error or ranges_error) + f" 原始输出已保存：{raw_path}", "stage": "L2"}
    local_issues = _outline_arc_local_issues(plan) + _outline_arc_money_issues(plan, desired_ranges)
    if local_issues:
        repair_prompt = prompt + f"""

【上一版弧线表】
{plan}

【本地硬校验问题】
{json.dumps(local_issues, ensure_ascii=False)}

请删除所有新能力解锁，修正万亿财力曲线，只输出修正后的完整弧线表。"""
        repair = _run_role(project_dir, role, repair_prompt, f"L1.5_ARC_REPAIR_ch{start}_{end}",
                           model_override=model_ref, max_tokens=3800)
        calls.append(repair)
        if not repair.get("ok"):
            return "", calls, repair
        plan = _clean_model_markdown(repair.get("text") or "")
        coverage_error = _outline_arc_coverage_error(plan, start, end)
        ranges_error = _outline_arc_ranges_error(plan, desired_ranges)
        local_issues = _outline_arc_local_issues(plan) + _outline_arc_money_issues(plan, desired_ranges)
        if coverage_error or ranges_error or local_issues:
            message = coverage_error or ranges_error or "；".join(local_issues)
            raw_path = _write_outline_failure(project_dir, "arc_plan_local_check", plan)
            return "", calls, {"ok": False, "error": message + f" 原始输出已保存：{raw_path}", "stage": "L2"}

    audit_prompt = f"""审查下面的 L1.5 分段弧线表。只输出 JSON：
{{"verdict":"通过或打回","issues":["问题"]}}
必须逐项检查：是否发明 L0/L2 没有的系统能力；是否新造过多大型机构；是否让单个 12-20 章单元打穿整座城市/财阀；第178章资产是否能承接万亿拍卖；是否提前揭晓系统镜像/终局代价；是否重复死亡角色、能力或组织；范围是否连续。任一命中就打回。
裁决优先级：L1 第二部原文明示“跨城交易，积累万亿冥币，再夺拍卖入场资格”，因此第178章总资产达到约1万亿是硬要求，不得把这一点误判为提前泄洪。第三部悬念是如何在规则拍卖中保住、放大并正确使用这笔资产。

【L0】
{_clip_text(bible, 7000)}

【L0.5 人物与禁止漂移】
{_clip_text(characters, 9000)}

【L1/L2.5】
{_clip_text(prefix + chr(10) + suffix, 15000)}

【既有章节地图高风险原句】
{_outline_hard_fact_rows(rows, max(rows) if rows else 0)}

【候选弧线表】
{plan}
"""
    audit = _run_role(project_dir, audit_role, audit_prompt, f"L1.5_ARC_AUDIT_ch{start}_{end}",
                      model_override=audit_model_ref, max_tokens=3000)
    calls.append(audit)
    data = _json_object_from_text(audit.get("text") or "") if audit.get("ok") else {}
    if str(data.get("verdict") or "") != "通过":
        issues = data.get("issues") or [audit.get("error") or "弧线表审查未通过"]
        repair_prompt = prompt + f"""

【上一版弧线表】
{plan}

【独立审查问题】
{json.dumps(issues, ensure_ascii=False)}

请只输出修正后的完整弧线表。"""
        repair = _run_role(project_dir, role, repair_prompt, f"L1.5_ARC_REPAIR_ch{start}_{end}",
                           model_override=model_ref, max_tokens=3800)
        calls.append(repair)
        if not repair.get("ok"):
            return "", calls, repair
        plan = _clean_model_markdown(repair.get("text") or "")
        coverage_error = _outline_arc_coverage_error(plan, start, end)
        ranges_error = _outline_arc_ranges_error(plan, desired_ranges)
        if coverage_error or ranges_error:
            return "", calls, {"ok": False, "error": coverage_error or ranges_error, "stage": "L2"}
        repaired_audit_prompt = audit_prompt.split("【候选弧线表】", 1)[0] + "【候选弧线表】\n" + plan
        audit = _run_role(project_dir, audit_role, repaired_audit_prompt,
                          f"L1.5_ARC_AUDIT_ch{start}_{end}", model_override=audit_model_ref, max_tokens=3000)
        calls.append(audit)
        data = _json_object_from_text(audit.get("text") or "") if audit.get("ok") else {}
        if str(data.get("verdict") or "") != "通过":
            raw_path = _write_outline_failure(project_dir, "arc_plan_audit", plan)
            return "", calls, {"ok": False, "error": "L1.5 弧线表独立审查仍未通过：" + "；".join(str(x) for x in (data.get("issues") or [])[:6]) + f" 原始输出已保存：{raw_path}", "stage": "L2"}
    tmp = _outline_arc_plan_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(plan.rstrip() + "\n")
    os.replace(tmp, _outline_arc_plan_path(project_dir))
    _write_json_atomic(_outline_arc_audit_path(project_dir), {
        "verdict": "通过",
        "plan_sha256": hashlib.sha256(plan.encode("utf-8")).hexdigest(),
        "source_sha256": source_sha,
        "start": start,
        "end": end,
        "updated_at": _now(),
    })
    return plan, calls, None


def _outline_hard_fact_rows(rows: dict[int, str], through: int) -> str:
    markers = re.compile(r"解锁|首次|达到|累计|总数|日产|阴气|蓝图|图纸|碎片|死亡|击杀|抹除|掌控|产权|假冥币|跨城交易|时代广场|规则")
    picked = [rows[idx] for idx in range(1, through + 1) if idx in rows and markers.search(rows[idx])]
    return _clip_text("\n".join(picked), 26000)


def _outline_arc_context(plan: str, start: int, end: int) -> str:
    selected = []
    for left, right, line in _outline_arc_rows(plan):
        if right >= start and left <= end:
            selected.append(line)
    return "\n".join(selected) or _clip_text(plan, 5000)


def _outline_part_lock(start: int, end: int) -> str:
    if end <= 89:
        return "第一部边界：只能建立凶宅帝国并解决黎明公会/苏清雪线；不得提前进入代理人战争或地球拍卖。"
    if start <= 178:
        return """第二部边界（第90-178章）：
- 主线是城市/跨城代理人战争、蓝图碎片推进、万亿冥币积累和拍卖入场资格。
- 老鬼只能逐步松动封印，不能完全恢复最终记忆；系统来源只能提出假说，不能证实。
- 可以在本部后段拼出规则锚点坐标，但不得提前完成第三部的地球拍卖、放弃全部产权或彻底诡异化。
- 已有“黄泉商会”属于林夜，禁止再造同名敌对组织。"""
    return """第三部边界（第179-267章）：
- 才能正式进入地球所有权拍卖、联盟背叛、老鬼最终记忆与系统镜像真相。
- 终局代价必须逐段升级，到最后阶段才允许林夜放弃全部冥币产权并彻底诡异化。
- 不得用新组织、新血缘或新系统能力替代前两部已铺垫的解决路径。"""


def _outline_canon_through(canon: str) -> int:
    patterns = [
        r"覆盖至第\s*(\d+)\s*章",
        r"至第\s*(\d+)\s*章",
        r"第\s*1\s*[-—至]\s*(\d+)\s*章",
        r"截至第\s*(\d+)\s*章",
    ]
    for pattern in patterns:
        match = re.search(pattern, canon or "")
        if match:
            return int(match.group(1))
    return -1


def _aggregate_role_calls(out: dict, calls: list[dict]) -> dict:
    if not calls:
        return out
    usage_in = sum(int((item.get("usage") or {}).get("input") or 0) for item in calls)
    usage_out = sum(int((item.get("usage") or {}).get("output") or 0) for item in calls)
    cost_usd = sum(float((item.get("cost") or {}).get("usd") or 0) for item in calls)
    cost_cny = sum(float((item.get("cost") or {}).get("cny") or 0) for item in calls)
    elapsed = sum(float(item.get("elapsed") or 0) for item in calls)
    models = list(dict.fromkeys(item.get("model") for item in calls if item.get("model")))
    providers = list(dict.fromkeys(item.get("provider") for item in calls if item.get("provider")))
    out["usage"] = {"input": usage_in, "output": usage_out}
    out["cost"] = {"usd": round(cost_usd, 6), "cny": round(cost_cny, 4)}
    out["elapsed"] = round(elapsed, 2)
    if models:
        out["model"] = " + ".join(models)
    if providers:
        out["provider"] = " + ".join(providers)
    return out


def _build_outline_canon(project_dir: str, role: dict, model_ref: str, bible: str,
                         characters: str, prefix: str, suffix: str,
                         rows: dict[int, str], through: int) -> tuple[str, dict]:
    rows_text = "\n".join(rows[idx] for idx in range(1, through + 1) if idx in rows)
    prompt = f"""请把当前长篇大纲压成“后续章节不可违背的结构事实摘要”。
只总结已经在 L0/L0.5/L1/L2 中明确成立的事实，不新增设定，不推测答案。

摘要必须包含：
1. 覆盖至第 {through} 章。
2. 人物身份、关系、仍未解决的动机。
3. 已解锁系统能力及首次出现章；禁止后续重复解锁。
4. 已出现组织、地点、产权归属；禁止同名重复组织。
5. 可确认的资源、阴气规则、蓝图/图纸物件数量与“数量尚未定义”的区别。
6. 已埋未收线索和绝不能提前揭晓的第三部真相。
7. 分部边界硬锁。
摘要控制在 3000 汉字以内，保留硬事实和未收伏笔，删除修辞与重复说明。

【L0】
{_clip_text(bible, 7000)}

【L0.5】
{_clip_text(characters, 9000)}

【L1/L2.5】
{_clip_text(prefix + chr(10) + suffix, 14000)}

【已完成 L2 章节地图】
{_clip_text(rows_text, 36000)}

只输出 Markdown 摘要，不要解释过程。"""
    result = _run_role(project_dir, role, prompt, f"L2_CANON_ch1_{through}",
                       model_override=model_ref, max_tokens=4200)
    if not result.get("ok"):
        return "", result
    canon = _clean_model_markdown(result.get("text") or "")
    if len(canon) < 400 or f"{through}" not in canon:
        return "", {"ok": False, "error": "结构事实摘要不完整，已阻断 L2 续跑。", "stage": "L2"}
    tmp = _outline_canon_path(project_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(canon.rstrip() + "\n")
    os.replace(tmp, _outline_canon_path(project_dir))
    return canon, result


def _audit_outline_rows(project_dir: str, role: dict, model_ref: str, canon: str,
                        global_outline: str, arc_context: str, hard_facts: str,
                        part_lock: str, previous: str,
                        candidate_rows: str, start: int, end: int) -> tuple[dict, dict]:
    prompt = f"""你是 L2 章节地图的批次硬审查器。审查第 {start}-{end} 章是否可安全写入长篇大纲。
只输出一个 JSON 对象，不要代码围栏：
{{"verdict":"通过或打回","issues":["问题"],"updated_canon":"合并本批后、覆盖至第{end}章的完整结构事实摘要"}}
updated_canon 必须是完整替换版，控制在 3000 汉字以内，不得只返回增量。

打回条件：与既有事实冲突；重复解锁能力；同名组织被当作另一势力；数字/物件数量无依据漂移；提前完成后部真相；上一章出口无法承接；本批自相矛盾；违反分部边界。
不得因为“还可更丰满”打回。

【结构事实摘要】
{canon}

【分部边界硬锁】
{part_lock}

【本批 L1.5 弧线合同】
{arc_context}

【前文高风险事实原句】
{hard_facts}

【全局 L1/L2.5】
{global_outline}

【上一批连续章节】
{previous or "无"}

【候选章节表格行】
{candidate_rows}
"""
    result = _run_role(project_dir, role, prompt, f"L2_BATCH_AUDIT_ch{start}_{end}",
                       model_override=model_ref, max_tokens=4200)
    if not result.get("ok"):
        return {}, result
    data = _json_object_from_text(result.get("text") or "")
    if not data:
        return {}, {"ok": False, "error": "L2 批次审查没有返回合法 JSON，已拒绝写入。", "stage": "L2"}
    return data, result


def _normalized_outline_audit_verdict(data: dict, end: int) -> str:
    verdict = str(data.get("verdict") or "").strip()
    if verdict == "通过":
        return verdict
    raw_issues = data.get("issues") or []
    if isinstance(raw_issues, str):
        raw_issues = [raw_issues]
    empty_markers = {"", "无", "无问题", "未发现", "none", "null", "[]"}
    substantive = [str(item).strip() for item in raw_issues
                   if str(item).strip().lower() not in empty_markers]
    updated_canon = str(data.get("updated_canon") or "").strip()
    if not substantive and len(updated_canon) >= 400 and _outline_canon_through(updated_canon) == end:
        return "通过"
    return verdict


def _outline_audit_has_substantive_issues(data: dict) -> bool:
    raw_issues = data.get("issues") or []
    if isinstance(raw_issues, str):
        raw_issues = [raw_issues]
    empty_markers = {"", "无", "无问题", "未发现", "none", "null", "[]"}
    return any(str(item).strip().lower() not in empty_markers for item in raw_issues)


def _fallback_outline_canon(canon: str, candidate_rows: str, start: int, end: int) -> str:
    return f"""# L2 结构事实摘要

覆盖至第 {end} 章。

【此前事实摘要】
{_clip_text(canon, 9000)}

【第 {start}-{end} 章新增章节合同】
{_clip_text(candidate_rows, 7000)}
""".strip()


def _load_outline_part_rows(project_dir: str, chapter_count: int) -> dict[int, str]:
    rows: dict[int, str] = {}
    try:
        names = sorted(name for name in os.listdir(_outline_parts_dir(project_dir)) if name.endswith(".md"))
    except Exception:
        names = []
    for name in names:
        try:
            with open(os.path.join(_outline_parts_dir(project_dir), name), encoding="utf-8") as f:
                rows.update(_outline_table_rows(f.read(), chapter_count))
        except Exception:
            pass
    return rows


def _write_outline_part(project_dir: str, start: int, end: int, rows: dict[int, str]) -> None:
    directory = _outline_parts_dir(project_dir)
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"ch{start:06d}-{end:06d}.md")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(rows[idx] for idx in range(start, end + 1) if idx in rows).rstrip() + "\n")
    os.replace(tmp, path)


def _outline_coverage_error(outline: str, chapter_count: int) -> str:
    rows = _outline_table_rows(outline, chapter_count)
    missing = [idx for idx in range(1, chapter_count + 1) if idx not in rows]
    if not missing and len(rows) == chapter_count:
        return ""
    shown = "、".join(str(idx) for idx in missing[:18])
    suffix = "…" if len(missing) > 18 else ""
    return f"L2 章节地图不完整：应有 {chapter_count} 章，当前有效 {len(rows)} 章，缺第 {shown}{suffix} 章。"


def gen_outline(project_dir: str, payload: dict) -> dict:
    """L1/L2/L2.5 大纲：长篇按章节表批次续跑，完成前不覆盖正式大纲。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "architect")
    probs = roster_mod.validate_card(role) if role else ["架构师角色卡不存在"]
    if probs:
        return {"ok": False, "error": "架构师未通过上岗校验：" + "；".join(probs)}
    bible = payload.get("bible") or _read_stage_file(project_dir, "L0_bible.md")
    if not bible.strip():
        return {"ok": False, "error": "还没有 L0 圣经，先生成圣经再搭大纲。"}
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    ctx = truth_mod.as_context(project_dir)
    spec = _load_spec(project_dir)
    chapter_count = _chapter_count(spec)
    l3_range = _range_text(spec, "l3_words", 2000, 3000)
    l4_range = _range_text(spec, "l4_words", 8000, 10000)
    spec_ctx = _spec_context(project_dir, "L1/L2/L2.5大纲")
    role_calls: list[dict] = []
    config = _load_config()
    model_ref = payload.get("model", "") or _role_model_ref(config, "architect")
    audit_model_ref = (payload.get("audit_model", "")
                       or _role_model_ref(config, "truth_archivist")
                       or model_ref)
    plan_model_ref = payload.get("plan_model", "") or _role_model_ref(config, "chief_writer") or model_ref
    base_user = (ctx + "\n\n" if ctx else "") + f"""{spec_ctx}

据此《圣经》和【L0.5 人物角色卡】产出 L1/L2/L2.5 三层蓝图。

硬约束：
1. 大纲不得让角色身份、动机、关系、秘密与 L0.5 人物角色卡冲突。
2. 若需要补洞，优先使用 L0.5 中已有动机/伤口/关系，不要临时新增隐藏身份或大型机构。
3. 每章核心任务必须能看出人物选择和因果推进，不要只写概念。
4. 【L2 章节地图】必须正好 {chapter_count} 章，章次从 1 到 {chapter_count} 连续，不得多章或少章。
5. 每章任务颗粒度要能承载 L3 {l3_range} 字草稿、L4 {l4_range} 字扩写；不要把多章内容塞成一章，也不要把单场景拆得过碎。
6. 时间/预知/记忆交易类规则必须严格服从 L0 铁律；禁止为了闭环临时写“向过去寄信”“无代价触发”“物件无中生有”这类违背规则的解法。
7. 关键物件、邮资、血迹、伤口、记忆副作用、证据来源必须在 L2 章节任务或 L2.5 坑清单中写出闭环路径：何处出现、谁取得、何时支付/失去、如何回收。
8. 输出必须包含固定三节标题：【L1 分部概览】、【L2 章节地图】、【L2.5 坑清单】。
9. 【L2 章节地图】必须使用 Markdown 表格，表头至少包含：章次、视角、章名、核心任务、情绪。

【L0.5 人物角色卡】
{characters}

【L0 圣经】
{bible}
"""

    current = _read_stage_file(project_dir, "L2_outline.md")
    candidate = _read_stage_file(project_dir, "L2_outline.generated.md")
    if candidate and not _outline_coverage_error(candidate, chapter_count):
        return {
            "ok": True, "text": candidate, "stage": "L2", "partial": False,
            "progress": 1.0, "completed_chapters": chapter_count,
            "total_chapters": chapter_count, "remaining_chapters": 0,
            "msg": "完整大纲候选已存在，等待 App 保存为正式版本。",
        }

    if payload.get("force_regenerate"):
        shutil.rmtree(_outline_parts_dir(project_dir), ignore_errors=True)
        for path in (_outline_partial_path(project_dir), _outline_state_path(project_dir),
                     _outline_candidate_path(project_dir), _outline_canon_path(project_dir),
                     _outline_arc_plan_path(project_dir), _outline_arc_audit_path(project_dir)):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
        current = ""

    prefix, suffix = _outline_sections(current)
    existing_rows = _outline_table_rows(current, chapter_count)
    if not prefix or "【L1 分部概览】" not in prefix:
        scaffold_prompt = base_user + f"""

本次只生成长篇大纲的全局脚手架，不要输出逐章表格。
只输出两节：
1. 【L1 分部概览】：按 30-90 章为一部，明确每部起点、升级链、高潮、代价与出口。
2. 【L2.5 坑清单】：列短程、长程、跨部伏笔，写清埋设章范围和回收章范围。

总章数固定为 {chapter_count} 章。不要输出【L2 章节地图】，系统会在后续批次补齐。
"""
        scaffold = _run_role(project_dir, role, scaffold_prompt, "L2_SCAFFOLD",
                             model_override=model_ref, max_tokens=5000)
        role_calls.append(scaffold)
        if not scaffold.get("ok"):
            return _aggregate_role_calls(scaffold, role_calls)
        scaffold_text = _clean_model_markdown(scaffold.get("text") or "")
        if "【L1 分部概览】" not in scaffold_text or "【L2.5 坑清单】" not in scaffold_text:
            return {"ok": False, "error": "大纲脚手架缺少 L1 或 L2.5，已拒绝续跑。", "stage": "L2"}
        prefix, suffix = _outline_sections(scaffold_text)
        scaffold_path = os.path.join(project_dir, "L2_outline.scaffold.md")
        with open(scaffold_path + ".tmp", "w", encoding="utf-8") as f:
            f.write(scaffold_text.rstrip() + "\n")
        os.replace(scaffold_path + ".tmp", scaffold_path)
        existing_rows = {}
    else:
        scaffold_path = os.path.join(project_dir, "L2_outline.scaffold.md")
        scaffold = _read_stage_file(project_dir, "L2_outline.scaffold.md")
        if scaffold:
            prefix, suffix = _outline_sections(scaffold)
        elif current:
            with open(scaffold_path + ".tmp", "w", encoding="utf-8") as f:
                f.write((prefix + "\n\n" + suffix).rstrip() + "\n")
            os.replace(scaffold_path + ".tmp", scaffold_path)

    rows = dict(existing_rows)
    rows.update(_load_outline_part_rows(project_dir, chapter_count))
    missing = [idx for idx in range(1, chapter_count + 1) if idx not in rows]
    if not missing:
        final_text = _outline_text_from_rows(prefix, rows, suffix, chapter_count)
        with open(_outline_candidate_path(project_dir) + ".tmp", "w", encoding="utf-8") as f:
            f.write(final_text)
        os.replace(_outline_candidate_path(project_dir) + ".tmp", _outline_candidate_path(project_dir))
        _write_json_atomic(_outline_state_path(project_dir), {
            "complete": True, "chapter_count": chapter_count, "completed_chapters": chapter_count,
            "remaining_chapters": 0, "next_chapter": None, "progress": 1.0, "updated_at": _now(),
        })
        return {
            "ok": True, "text": final_text, "stage": "L2", "partial": False,
            "progress": 1.0, "completed_chapters": chapter_count,
            "total_chapters": chapter_count, "remaining_chapters": 0,
        }

    audit_role = roster_mod.get_role(project_dir, "structure_auditor")
    audit_probs = roster_mod.validate_card(audit_role) if audit_role else ["结构审查官角色卡不存在"]
    if audit_probs:
        return {"ok": False, "error": "L2 批次审查角色不可用：" + "；".join(audit_probs), "stage": "L2"}
    official_missing = [idx for idx in range(1, chapter_count + 1) if idx not in existing_rows]
    plan_start = official_missing[0] if official_missing else missing[0]
    arc_plan, arc_calls, arc_error = _build_outline_arc_plan(
        project_dir, role, plan_model_ref, audit_role, audit_model_ref,
        bible, characters, prefix, suffix, existing_rows, plan_start, chapter_count
    )
    role_calls.extend(arc_calls)
    if arc_error or not arc_plan:
        return _aggregate_role_calls(arc_error or {"ok": False, "error": "L1.5 弧线表为空。", "stage": "L2"}, role_calls)

    batch_size = max(4, min(int(payload.get("batch_size") or 18), 24))
    start = missing[0]
    end = start
    while end + 1 in missing and end - start + 1 < batch_size:
        end += 1
    for arc_start, arc_end, _ in _outline_arc_rows(arc_plan):
        if arc_start <= start <= arc_end:
            end = min(end, arc_end)
            break
    previous = "\n".join(rows[idx] for idx in range(max(1, start - 8), start) if idx in rows)
    global_outline = _clip_text((prefix + "\n\n" + suffix).strip(), 14000)
    through = 0
    while through + 1 in rows:
        through += 1
    canon = _read_stage_file(project_dir, "L2_outline.canon.md").strip()
    if not canon or _outline_canon_through(canon) != through:
        canon, canon_result = _build_outline_canon(
            project_dir, role, model_ref, bible, characters, prefix, suffix, rows, through
        )
        role_calls.append(canon_result)
        if not canon:
            return _aggregate_role_calls(canon_result, role_calls)
    part_lock = _outline_part_lock(start, end)
    arc_context = _outline_arc_context(arc_plan, start, end)
    hard_facts = _outline_hard_fact_rows(rows, through)
    batch_prompt = base_user + f"""

【全局分部与伏笔脚手架】
{global_outline}

【上一批连续章节】
{previous or "这是第一批，没有上一批章节。"}

【截至第 {through} 章的结构事实摘要 · 硬约束】
{canon}

【分部边界硬锁】
{part_lock}

【本批 L1.5 弧线合同 · 只能完成该单元分配给本批的进度】
{arc_context}

【前文高风险事实原句 · 数字/能力/死亡/产权/碎片不得改写】
{hard_facts}

【本批任务】
只输出第 {start}-{end} 章的 L2 章节地图表格行，共 {end - start + 1} 行。
每行必须严格使用：| 章次 | 视角 | 章名 | 核心任务 | 情绪 |
要求：
1. 章次必须使用实际阿拉伯数字 {start} 到 {end}，不得缺失、重复或输出范围外章节。
2. 核心任务写清冲突、主角选择和直接后果；每章必须承接上一章，并为下一章留下具体入口。
3. 严格遵守 L1 的部位边界和 L2.5 埋收章范围，不得临时改变碎片总数、人物身份、组织规模、系统能力或既定代价。
4. 单元格内不要使用竖线，不要输出表头、分隔线、标题、说明或代码围栏。
5. 林夜对黄泉商会保持 100% 控股与资产最终控制权；禁止凭空新增副会长、高管、股东或亲信冻结/转移资金。背叛只能来自已存在的外部代理人或临时竞拍者。
6. 所有精确资金余额必须连续满足“上章余额 + 明确回款 - 明确支出”；没有写清回款渠道时余额只能下降。若无法可靠计算，就写“储备下降/回升”而不写新的精确余额。
"""
    result = _run_role(project_dir, role, batch_prompt, f"L2_ch{start}_{end}",
                       model_override=model_ref,
                       max_tokens=max(4000, (end - start + 1) * 360))
    role_calls.append(result)
    if not result.get("ok"):
        return _aggregate_role_calls(result, role_calls)
    incoming = _outline_table_rows(_clean_model_markdown(result.get("text") or ""), chapter_count)
    missing_batch = [idx for idx in range(start, end + 1) if idx not in incoming]
    outside = [idx for idx in incoming if idx < start or idx > end]
    if missing_batch and len(missing_batch) <= 3 and not outside:
        fill_prompt = batch_prompt + f"""

【已生成并保留的表格行】
{chr(10).join(incoming[idx] for idx in sorted(incoming) if start <= idx <= end)}

【定点补行】
上一轮只缺第 {'、'.join(str(idx) for idx in missing_batch)} 章。
只输出这些缺失章的 Markdown 表格行，每章一行；不要重写已有行，不要输出表头、标题或说明。
"""
        fill = _run_role(project_dir, role, fill_prompt, f"L2_FILL_ch{start}_{end}",
                         model_override=model_ref, max_tokens=max(1800, len(missing_batch) * 500))
        role_calls.append(fill)
        if fill.get("ok"):
            incoming.update(_outline_table_rows(_clean_model_markdown(fill.get("text") or ""), chapter_count))
            missing_batch = [idx for idx in range(start, end + 1) if idx not in incoming]
            outside = [idx for idx in incoming if idx < start or idx > end]
    if missing_batch or outside:
        return _aggregate_role_calls({
            "ok": False,
            "error": f"L2 第 {start}-{end} 章批次格式不完整：缺 {missing_batch or '无'}，越界 {outside or '无'}，已拒绝写入。",
            "stage": "L2",
        }, role_calls)

    incoming = {idx: _normalize_outline_forbidden_forces(line) for idx, line in incoming.items()}
    candidate_rows = "\n".join(incoming[idx] for idx in range(start, end + 1))
    local_batch_issues = _outline_batch_local_issues(candidate_rows, start, end)
    if local_batch_issues:
        local_repair_prompt = batch_prompt + f"""

【上一版候选】
{candidate_rows}

【本地硬校验问题】
{json.dumps(local_batch_issues, ensure_ascii=False)}

请删除新能力、恢复固定数字并遵守分部边界。仍只输出第 {start}-{end} 章的完整 Markdown 表格行，不要说明。"""
        local_repair = _run_role(project_dir, role, local_repair_prompt, f"L2_REPAIR_ch{start}_{end}",
                                 model_override=model_ref,
                                 max_tokens=max(4000, (end - start + 1) * 380))
        role_calls.append(local_repair)
        if not local_repair.get("ok"):
            return _aggregate_role_calls(local_repair, role_calls)
        incoming = _outline_table_rows(_clean_model_markdown(local_repair.get("text") or ""), chapter_count)
        missing_batch = [idx for idx in range(start, end + 1) if idx not in incoming]
        if missing_batch:
            return _aggregate_role_calls({"ok": False, "error": f"L2 本地修补后仍缺 {missing_batch}，已拒绝写入。", "stage": "L2"}, role_calls)
        incoming = {idx: _normalize_outline_forbidden_forces(line) for idx, line in incoming.items()}
        candidate_rows = "\n".join(incoming[idx] for idx in range(start, end + 1))
        local_batch_issues = _outline_batch_local_issues(candidate_rows, start, end)
        if local_batch_issues:
            return _aggregate_role_calls({"ok": False, "error": "L2 本地硬校验修补失败：" + "；".join(local_batch_issues), "stage": "L2"}, role_calls)

    audit_data, audit_result = _audit_outline_rows(
        project_dir, audit_role, audit_model_ref, canon, global_outline, arc_context,
        hard_facts, part_lock,
        previous, candidate_rows, start, end
    )
    role_calls.append(audit_result)
    verdict = _normalized_outline_audit_verdict(audit_data, end)
    if verdict != "通过" and not _outline_audit_has_substantive_issues(audit_data):
        audit_data["updated_canon"] = _fallback_outline_canon(canon, candidate_rows, start, end)
        verdict = _normalized_outline_audit_verdict(audit_data, end)
    if verdict != "通过":
        issues = audit_data.get("issues") or [audit_result.get("error") or "批次审查未通过"]
        repair_prompt = batch_prompt + f"""

【上一版候选】
{candidate_rows}

【硬审查问题】
{json.dumps(issues, ensure_ascii=False)}

请定点重写第 {start}-{end} 章，逐条消灭硬审查问题。仍只输出 {end - start + 1} 行 Markdown 表格行，不要说明。
"""
        repair = _run_role(project_dir, role, repair_prompt, f"L2_REPAIR_ch{start}_{end}",
                           model_override=model_ref,
                           max_tokens=max(4000, (end - start + 1) * 380))
        role_calls.append(repair)
        if not repair.get("ok"):
            return _aggregate_role_calls(repair, role_calls)
        incoming = _outline_table_rows(_clean_model_markdown(repair.get("text") or ""), chapter_count)
        missing_batch = [idx for idx in range(start, end + 1) if idx not in incoming]
        if missing_batch:
            return _aggregate_role_calls({
                "ok": False, "error": f"L2 第 {start}-{end} 章修补仍缺 {missing_batch}，已拒绝写入。", "stage": "L2"
            }, role_calls)
        incoming = {idx: _normalize_outline_forbidden_forces(line) for idx, line in incoming.items()}
        candidate_rows = "\n".join(incoming[idx] for idx in range(start, end + 1))
        local_batch_issues = _outline_batch_local_issues(candidate_rows, start, end)
        if local_batch_issues:
            return _aggregate_role_calls({"ok": False, "error": "L2 独立审查修补后仍违反本地硬锁：" + "；".join(local_batch_issues), "stage": "L2"}, role_calls)
        audit_data, audit_result = _audit_outline_rows(
            project_dir, audit_role, audit_model_ref, canon, global_outline, arc_context,
            hard_facts, part_lock,
            previous, candidate_rows, start, end
        )
        role_calls.append(audit_result)
        verdict = _normalized_outline_audit_verdict(audit_data, end)
        if verdict != "通过" and not _outline_audit_has_substantive_issues(audit_data):
            audit_data["updated_canon"] = _fallback_outline_canon(canon, candidate_rows, start, end)
            verdict = _normalized_outline_audit_verdict(audit_data, end)
    updated_canon = str(audit_data.get("updated_canon") or "").strip()
    if verdict != "通过" or len(updated_canon) < 400 or _outline_canon_through(updated_canon) != end:
        issues = audit_data.get("issues") or [audit_result.get("error") or "批次审查未通过"]
        return _aggregate_role_calls({
            "ok": False,
            "error": f"L2 第 {start}-{end} 章批次硬审查未通过，已拒绝写入：" + "；".join(str(x) for x in issues[:6]),
            "stage": "L2",
        }, role_calls)
    _write_outline_part(project_dir, start, end, incoming)
    canon_tmp = _outline_canon_path(project_dir) + ".tmp"
    with open(canon_tmp, "w", encoding="utf-8") as f:
        f.write(updated_canon.rstrip() + "\n")
    os.replace(canon_tmp, _outline_canon_path(project_dir))
    rows.update(incoming)
    partial_text = _outline_text_from_rows(prefix, rows, suffix, chapter_count)
    with open(_outline_partial_path(project_dir) + ".tmp", "w", encoding="utf-8") as f:
        f.write(partial_text)
    os.replace(_outline_partial_path(project_dir) + ".tmp", _outline_partial_path(project_dir))
    completed = len(rows)
    remaining = chapter_count - completed
    next_chapter = next((idx for idx in range(1, chapter_count + 1) if idx not in rows), None)
    if remaining == 0:
        with open(_outline_candidate_path(project_dir) + ".tmp", "w", encoding="utf-8") as f:
            f.write(partial_text)
        os.replace(_outline_candidate_path(project_dir) + ".tmp", _outline_candidate_path(project_dir))
        _write_json_atomic(_outline_state_path(project_dir), {
            "complete": True, "chapter_count": chapter_count, "completed_chapters": completed,
            "remaining_chapters": 0, "next_chapter": None, "progress": 1.0, "updated_at": _now(),
        })
        result.update({
            "text": partial_text, "stage": "L2", "partial": False, "progress": 1.0,
            "completed_chapters": completed, "total_chapters": chapter_count,
            "remaining_chapters": 0, "msg": f"L2 章节地图已完整生成 {completed} 章。",
        })
        return _aggregate_role_calls(result, role_calls)
    _write_json_atomic(_outline_state_path(project_dir), {
        "complete": False, "chapter_count": chapter_count, "completed_chapters": completed,
        "remaining_chapters": remaining, "next_chapter": next_chapter,
        "progress": round(completed / chapter_count, 6), "updated_at": _now(),
    })
    result.update({
        "text": "\n".join(incoming[idx] for idx in range(start, end + 1)),
        "stage": "L2", "partial": True, "progress": round(completed / chapter_count, 6),
        "completed_chapters": completed, "total_chapters": chapter_count,
        "remaining_chapters": remaining,
        "msg": f"L2 章节地图已完成 {completed}/{chapter_count} 章，下次从第 {next_chapter} 章续跑。",
    })
    return _aggregate_role_calls(result, role_calls)


# ---- L2.7 场景节拍：把章节地图细化成 L3/L4 可执行的场景骨架 ----

def _beats_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_7_beats.md")


def _beats_partial_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_7_beats.partial.md")


def _beats_state_path(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_7_beats_state.json")


def _beats_parts_dir(project_dir: str) -> str:
    return os.path.join(project_dir, "L2_7_beats.parts")


def _read_beats(project_dir: str) -> str:
    return _read_stage_file(project_dir, "L2_7_beats.md")


def _beats_block_reason(project_dir: str) -> str:
    if not _read_beats(project_dir).strip():
        return "缺少 L2.7 场景节拍：请在结构关卡通过后生成「场景节拍」，再进入 L3/L4。"
    return ""


def _beats_chapter_block(beats: str, ch_num: int) -> str:
    if not beats.strip():
        return ""
    pattern = re.compile(
        rf"^#+\s*第\s*{ch_num}\s*章.*?(?=^#+\s*第\s*\d+\s*章|\Z)",
        flags=re.M | re.S,
    )
    m = pattern.search(beats)
    if m:
        return m.group(0).strip()
    return ""


def _missing_beat_chapters_from_text(beats: str, chapter_count: int) -> list[int]:
    blocks = _extract_beats_blocks(beats, chapter_count)
    return [idx for idx in range(1, chapter_count + 1) if idx not in blocks]


def _chunk_missing_chapters(missing: list[int], batch_size: int) -> list[tuple[int, int]]:
    chunks: list[tuple[int, int]] = []
    if not missing:
        return chunks
    current: list[int] = []
    for ch in sorted(set(int(x) for x in missing if int(x) > 0)):
        if not current:
            current = [ch]
            continue
        if ch == current[-1] + 1 and len(current) < batch_size:
            current.append(ch)
            continue
        chunks.append((current[0], current[-1]))
        current = [ch]
    if current:
        chunks.append((current[0], current[-1]))
    return chunks


def _extract_beats_blocks(text: str, chapter_count: int) -> dict[int, str]:
    normalized = _normalize_chapter_headings(_strip_l27_heading(text or ""))
    heading = re.compile(r"(?m)^#+\s*第\s*(\d+)\s*章.*$")
    matches = list(heading.finditer(normalized))
    blocks: dict[int, str] = {}
    for pos, match in enumerate(matches):
        idx = int(match.group(1))
        if idx < 1 or idx > chapter_count:
            continue
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(normalized)
        block = normalized[match.start():end].strip()
        if block:
            blocks[idx] = block
    return blocks


def _beats_text_from_blocks(blocks: dict[int, str], chapter_count: int) -> str:
    body = "\n\n".join(blocks[idx] for idx in range(1, chapter_count + 1) if idx in blocks)
    return "# L2.7 场景节拍\n\n" + body.strip() + ("\n" if body.strip() else "")


def _beat_row_count(block: str) -> int:
    count = 0
    for line in (block or "").splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and re.fullmatch(r"\d+", cells[0]):
            count += 1
    return count


def _validate_beat_batch(text: str, start: int, end: int) -> list[str]:
    issues: list[str] = []
    expected_header = [
        "Beat", "POV", "地点", "时间", "场景目标", "冲突", "转折",
        "情绪变化", "伏笔动作", "必守事实", "禁止漂移",
    ]
    for idx in range(start, end + 1):
        block = _beats_chapter_block(text, idx)
        if not block:
            issues.append(f"缺第 {idx} 章")
            continue
        headers = []
        for line in block.splitlines():
            if line.lstrip().startswith("|"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if cells and cells[0].lower() == "beat":
                    headers = cells
                    break
        if headers != expected_header:
            issues.append(f"第 {idx} 章表头必须严格保持 11 列固定字段")
        row_count = _beat_row_count(block)
        if not 3 <= row_count <= 8:
            issues.append(f"第 {idx} 章应有 3-8 个 beat，实际 {row_count} 个")
    return issues


def _beat_batch_local_issues(text: str, source_context: str, future_context: str = "") -> list[str]:
    issues: list[str] = []
    source = source_context or ""
    candidate = text or ""
    forbidden = (
        "系统空间", "阴气感知", "系统扫描", "契约节点", "远程沟通",
        "远程召唤", "员工空间", "临时契约", "格式化契约", "功德金身",
        "善人光环", "天道反噬", "权限不足", "抵扣额度",
        "一次性怨气值奖励", "唯一神级天赋", "唯一神级天职", "灵魂契约度", "契约度",
        "印钞厂等级", "当前厂房等级", "厂房等级", "虚幻建筑", "升级印钞厂设施",
        "绑定进度", "新手福利", "诡异源力复苏", "消耗怨气值", "无限制印刷",
    )
    invented_terms = [term for term in forbidden if term in candidate and term not in source]
    if invented_terms:
        issues.append("出现来源未定义的系统功能/状态：" + "、".join(invented_terms))

    omen_patterns = (
        r"与前世[^|。；，\n]{0,24}(?:征兆|前兆|标志)(?:一致|相同|吻合)?",
        r"(?:征兆|前兆|标志)之一",
    )
    invented_omens = []
    for pattern in omen_patterns:
        for match in re.finditer(pattern, candidate):
            fact = match.group(0).strip()
            if fact and fact not in source:
                invented_omens.append(fact)
    if invented_omens:
        issues.append("出现来源未定义的末日征兆/标志：" + "、".join(sorted(set(invented_omens))[:8]))

    named_patterns = (
        r"系统(?:的)?[‘’“\"「『【]([^‘’”\"」』】]{2,24})[’”\"」』】]",
        r"(?:功能|模块|权限)[‘’“\"「『【]([^‘’”\"」』】]{2,24})[’”\"」』】]",
    )
    invented_names = []
    for pattern in named_patterns:
        for match in re.finditer(pattern, candidate):
            name = match.group(1).strip()
            if name and name not in source:
                invented_names.append(name)
    if invented_names:
        issues.append("出现来源未定义的命名能力：" + "、".join(sorted(set(invented_names))[:8]))

    system_panels = re.findall(r"【[^】\n]{2,120}】", candidate)
    invented_panels = [panel for panel in system_panels if panel not in source]
    if invented_panels:
        issues.append("出现来源未定义的系统提示面板：" + "、".join(sorted(set(invented_panels))[:6]))

    generic_cities = {"本市", "城市", "市区", "市中心", "市郊", "全市"}
    city_mentions = set(re.findall(r"[\u4e00-\u9fff]{2,8}市(?!中心|区|郊|内|外|里|场)", candidate))
    invented_cities = sorted({name for name in city_mentions
                              if name not in generic_cities
                              and not any(name[-width:] in source for width in range(2, min(5, len(name)) + 1))})
    if invented_cities:
        issues.append("出现本批来源未定义的城市专名：" + "、".join(invented_cities[:8]))

    sensitive_concepts = r"冥币|怨气值|怨气|阴气值|阴气|日产能|余额|抵扣额度"
    amount_pattern = re.compile(r"\d+(?:\.\d+)?\s*(?:万|亿)?")
    concept_pattern = re.compile(sensitive_concepts)

    def numeric_facts(value: str) -> list[tuple[str, str, str]]:
        facts: list[tuple[str, str, str]] = []
        for line_no, line in enumerate((value or "").splitlines()):
            stripped_line = line.strip()
            # A model may emit a plain-text chapter heading instead of Markdown.
            # The chapter ordinal is metadata, not a resource quantity (e.g.
            # “第 5 章《首笔交易：冥币换阳物》” must not become “5 冥币”).
            if (line.lstrip().startswith("#") or
                    re.match(r"^(?:第\s*)?[0-9零一二两三四五六七八九十百千万亿]+\s*章(?:[《：:、 ]|$)", stripped_line)):
                continue
            concepts = list(concept_pattern.finditer(line))
            for number_match in amount_pattern.finditer(line):
                nearby: list[tuple[int, re.Match[str]]] = []
                for concept_match in concepts:
                    if concept_match.end() <= number_match.start():
                        gap_start, gap_end = concept_match.end(), number_match.start()
                    elif number_match.end() <= concept_match.start():
                        gap_start, gap_end = number_match.end(), concept_match.start()
                    else:
                        gap_start = gap_end = number_match.start()
                    bridge = line[gap_start:gap_end]
                    if len(bridge) <= 10 and not any(mark in bridge for mark in "|。；，\n"):
                        nearby.append((len(bridge), concept_match))
                if not nearby:
                    continue
                _, closest = min(nearby, key=lambda item: item[0])
                number = re.sub(r"\s+", "", number_match.group(0))
                concept = closest.group(0).removesuffix("值")
                start = min(number_match.start(), closest.start())
                end = max(number_match.end(), closest.end())
                facts.append((number, concept, line[start:end].strip()))
        return facts

    source_facts = {(number, concept) for number, concept, _ in numeric_facts(source)}
    invented_numbers = [snippet for number, concept, snippet in numeric_facts(candidate)
                        if (number, concept) not in source_facts]
    zero_state_pattern = re.compile(r"(?:怨气值?|阴气值?|余额)[^|。；，\n]{0,8}(?:为|是|：)?零")
    for match in zero_state_pattern.finditer(candidate):
        fact = match.group(0).strip()
        if fact and fact not in source:
            invented_numbers.append(fact)
    if invented_numbers:
        issues.append("出现来源没有给出的精确数值/换算：" + "、".join(sorted(set(invented_numbers))[:10]))

    def compact(value: str) -> str:
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", value or "")

    current_compact = compact(source)
    candidate_compact = compact(candidate)
    future_compact = compact(future_context)
    action_markers = (
        "决定", "拒绝", "前往", "赶往", "到达", "进入", "离开", "激活", "绑定",
        "获得", "收服", "交易", "攻击", "发现", "使用", "接受", "开始", "成为",
        "解锁", "收购", "雇佣", "死亡", "复活", "击杀", "逃离",
    )
    leaked_phrases: list[str] = []
    if future_compact:
        for size in range(12, 5, -1):
            for offset in range(0, max(0, len(future_compact) - size + 1)):
                phrase = future_compact[offset:offset + size]
                if (phrase in candidate_compact and phrase not in current_compact
                        and any(marker in phrase for marker in action_markers)):
                    if not any(phrase in existing or existing in phrase for existing in leaked_phrases):
                        leaked_phrases.append(phrase)
                if len(leaked_phrases) >= 6:
                    break
            if len(leaked_phrases) >= 6:
                break
    if leaked_phrases:
        issues.append("疑似提前写入后续章节动作：" + "、".join(leaked_phrases))
    return issues


def _sanitize_beat_candidate(text: str, source_context: str) -> str:
    sanitized = text or ""
    source = source_context or ""
    safe_downgrades = {
        "系统空间": "随身行囊",
        "权限不足": "条件尚未满足",
    }
    for term, replacement in safe_downgrades.items():
        if term not in source:
            sanitized = sanitized.replace(term, replacement)
    return sanitized


def _beat_batch_audit_prompt(source_context: str, outline_excerpt: str, future_excerpt: str,
                             prior_beats: str, candidate: str, start: int, end: int) -> str:
    return f"""你是 L2.7 场景节拍的事实污染审查器。不要复述任务、不要解释推理、不要代码围栏，只输出一个 JSON 对象。
通过时固定输出：{{"verdict":"通过","issues":[]}}
打回时输出：{{"verdict":"打回","issues":["候选中的具体原句，以及它违反的来源事实"]}}

只按以下硬标准打回：
1. 候选新增来源中没有的系统功能、模块、权限、技能、兑换比例、消耗、奖励、余额或属性数值。
2. 候选新增会约束后文的角色身份、组织、物件数量、隐藏历史、能力保留、产权机制、死亡/复活事实。
3. 候选与本批 L2 核心任务、前序节拍的时间/地点/持有物/人物状态冲突，或提前完成后续章任务。
4. 普通环境、动作、无名路人和不改变事实的小对话可以补充，不要因文风或细节不够丰满打回。
5. 本批每一行 L2 的核心任务、明确数字和直接结果，都必须在对应章节拍中保留；不得删弱、改名、换城市或用另一个机制替代。
6. 逐项检查候选的「必守事实」和「禁止漂移」列：其中出现的专名、机制、因果、角色状态和世界规则必须能从来源直接推出；“禁止发生某事”同样是在声明世界规则，不能借此偷偷新增天道反噬、货币失效、系统空间等设定。
7. 时间锚、普通房间/街道、环境气氛和无名道具可合理补桥；但不得把“赶来/联系/观察”擅自升级成远程召唤、系统扫描、员工空间等新能力。
8. 对照「后续两章禁区」逐项检查：当前候选不得提前发生后续章的系统觉醒、人物会面、地点迁移、交易、战斗、取得物品或明确结果；只允许为下一章留下不改变当前状态的悬念。
9. 对照本批 L2 行内分句顺序检查时间线；若候选把后置动作提前（例如先赶到目的地再觉醒，而 L2 明确先觉醒再赶往），必须打回。候选补出的安全区、旧照片、前世发现日期、隐藏路线等会约束后文的历史，也必须打回。

【完整硬来源：L0、人物档案、本批 L2、前序节拍】
{source_context}

【本批 L2 来源】
{outline_excerpt}

【后续两章禁区（只用于防提前，不是本批可用素材）】
{future_excerpt or '（已到全书末尾）'}

【前序节拍】
{prior_beats}

【候选第 {start}-{end} 章节拍】
{candidate}
"""


def _prior_beats_context(blocks: dict[int, str], start: int, window: int = 4) -> str:
    prior = [idx for idx in sorted(blocks) if idx < start][-max(1, window):]
    if not prior:
        return "（这是首批，无前序节拍）"
    return "\n\n".join(blocks[idx] for idx in prior)


def _outline_row_fields(row: str) -> tuple[int, str, str, str, str]:
    cells = [cell.strip() for cell in (row or "").strip().strip("|").split("|")]
    if len(cells) < 5 or not cells[0].isdigit():
        raise ValueError("L2 章节地图行格式无效")
    return int(cells[0]), cells[1], cells[2], cells[3], cells[4]


def _beat_cell(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("|", "／")).strip()


def _outline_clauses(summary: str) -> list[str]:
    clean = _beat_cell(summary)
    clauses = [item.strip(" ，,；;。！？!?") for item in re.split(r"[；;。！？!?]+", clean)
               if item.strip(" ，,；;。！？!?")]
    if len(clauses) < 3:
        clauses = [item.strip(" ，,") for item in re.split(r"[，,]+", clean) if item.strip(" ，,")]
    if len(clauses) > 5:
        clauses = clauses[:4] + ["；".join(clauses[4:])]
    if not clauses:
        clauses = [clean or "落实本章 L2 任务"]
    while len(clauses) < 3:
        clauses.append(clauses[-1])
    return clauses


def _compile_beat_batch(outline_rows: dict[int, str], start: int, end: int) -> str:
    blocks = ["# L2.7 场景节拍"]
    time_labels = ("承接上一章", "本章前段", "本章中段", "本章后段", "本章末")
    goal_labels = ("建立本章任务", "推进既定任务", "落实关键转折", "推进既定结果", "收束本章状态")
    emotion_map = {
        "爽": "受压→掌控", "惊": "平稳→警觉", "混": "迟疑→决断", "平": "警觉→稳定",
    }
    for chapter in range(start, end + 1):
        row = outline_rows.get(chapter, "")
        row_chapter, pov, title, summary, rhythm = _outline_row_fields(row)
        if row_chapter != chapter:
            raise ValueError(f"L2 章节地图章号错位：期望 {chapter}，实际 {row_chapter}")
        blocks.extend([
            f"\n## 第 {chapter} 章《{_beat_cell(title)}》",
            "| Beat | POV | 地点 | 时间 | 场景目标 | 冲突 | 转折 | 情绪变化 | 伏笔动作 | 必守事实 | 禁止漂移 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ])
        clauses = _outline_clauses(summary)
        for index, clause in enumerate(clauses, start=1):
            position = min(index - 1, len(time_labels) - 1)
            safe_clause = _beat_cell(clause)
            cells = (
                str(index), _beat_cell(pov), "本章 L2 已定场景", time_labels[position],
                f"{goal_labels[position]}：{safe_clause}",
                f"围绕本节既定事实推进阻力，不引入来源外机制：{safe_clause}",
                safe_clause,
                emotion_map.get(_beat_cell(rhythm), "警觉→决断"),
                "保留本节既有信息供后续承接，不新增来源外伏笔",
                safe_clause,
                "严格保持本章 L2 分句顺序；不得新增系统功能、精确数值、专名或隐藏历史；不得提前后续章任务",
            )
            blocks.append("| " + " | ".join(cells) + " |")
    return "\n".join(blocks).rstrip() + "\n"


def _merge_beats_text(existing: str, incoming: str, chapter_count: int) -> str:
    blocks = _extract_beats_blocks(existing, chapter_count)
    blocks.update(_extract_beats_blocks(incoming, chapter_count))
    return _beats_text_from_blocks(blocks, chapter_count)


def _load_beats_blocks(project_dir: str, chapter_count: int) -> dict[int, str]:
    blocks: dict[int, str] = {}
    for path in (_beats_partial_path(project_dir), _beats_path(project_dir)):
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    blocks.update(_extract_beats_blocks(f.read(), chapter_count))
        except Exception:
            pass
    parts_dir = _beats_parts_dir(project_dir)
    try:
        names = sorted(name for name in os.listdir(parts_dir) if name.endswith(".md"))
    except Exception:
        names = []
    for name in names:
        try:
            with open(os.path.join(parts_dir, name), "r", encoding="utf-8") as f:
                blocks.update(_extract_beats_blocks(f.read(), chapter_count))
        except Exception:
            pass
    return blocks


def _write_beats_part(project_dir: str, start: int, end: int, text: str) -> str:
    parts_dir = _beats_parts_dir(project_dir)
    os.makedirs(parts_dir, exist_ok=True)
    path = os.path.join(parts_dir, f"ch{start:06d}-{end:06d}.md")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")
    os.replace(tmp, path)
    return path


def _write_json_atomic(path: str, data: dict):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _write_beats_progress(project_dir: str, blocks: dict[int, str], chapter_count: int,
                          attempts: list[dict], complete: bool) -> None:
    if complete:
        target = _beats_path(project_dir)
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(_beats_text_from_blocks(blocks, chapter_count))
        os.replace(tmp, target)
    missing = [idx for idx in range(1, chapter_count + 1) if idx not in blocks]
    state = {
        "complete": bool(complete),
        "chapter_count": chapter_count,
        "completed_chapters": chapter_count - len(missing),
        "remaining_chapters": len(missing),
        "next_chapter": missing[0] if missing else None,
        "progress": round((chapter_count - len(missing)) / max(1, chapter_count), 6),
        "missing_chapters": missing[:24],
        "updated_at": _now(),
        "attempts": attempts[-20:],
    }
    _write_json_atomic(_beats_state_path(project_dir), state)
    if complete:
        for path in (_beats_partial_path(project_dir), _beats_state_path(project_dir)):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass
        try:
            shutil.rmtree(_beats_parts_dir(project_dir))
        except FileNotFoundError:
            pass


_ZH_NUM_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}


def _parse_zh_int(text: str) -> int:
    raw = (text or "").strip()
    if not raw:
        return 0
    if raw.isdigit():
        return int(raw)
    total = 0
    section = 0
    number = 0
    units = {"十": 10, "百": 100}
    for ch in raw:
        if ch in _ZH_NUM_DIGITS:
            number = _ZH_NUM_DIGITS[ch]
        elif ch in units:
            unit = units[ch]
            section += (number or 1) * unit
            number = 0
        else:
            return 0
    return total + section + number


def _normalize_chapter_headings(text: str) -> str:
    """Normalize model headings like 第十八章 to 第 18 章 so Swift/Python checks agree."""
    def repl(m):
        prefix = m.group(1)
        num = _parse_zh_int(m.group(2))
        suffix = m.group(3)
        return f"{prefix}第 {num} 章{suffix}" if num > 0 else m.group(0)

    return re.sub(
        r"(?m)^(#+\s*)第\s*([零〇一二两三四五六七八九十百\d]+)\s*章(.*)$",
        repl,
        text or "",
    )


def _strip_l27_heading(text: str) -> str:
    lines = []
    for line in (text or "").splitlines():
        if re.match(r"^\s*#\s*L2\.7\s*场景节拍\s*$", line.strip()):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _outline_excerpt_for_chapters(outline: str, start: int, end: int) -> str:
    """Return global outline context plus only the L2 rows needed by this beat batch."""
    raw = outline or ""
    if not raw.strip():
        return ""
    lines = raw.splitlines()
    l1_lines: list[str] = []
    l2_lines: list[str] = []
    l25_lines: list[str] = []
    in_l2 = False
    in_l25 = False

    def clipped_append(bucket: list[str], line: str, limit: int):
        current = sum(len(x) + 1 for x in bucket)
        if current < limit:
            bucket.append(line)

    for line in lines:
        stripped = line.strip()
        if re.match(r"^#+\s*【?L2\s+章节地图", stripped):
            in_l2 = True
            in_l25 = False
            l2_lines.append(line)
            continue
        if re.match(r"^#+\s*【?L2\.5\s+", stripped):
            in_l2 = False
            in_l25 = True
            l25_lines.append(line)
            continue
        if re.match(r"^##\s+", stripped) and "L2" not in stripped and in_l2:
            in_l2 = False

        if in_l2:
            if stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                first = cells[0] if cells else ""
                is_header = first in ("章次", "---", "------") or set(first) <= {"-"} if first else False
                try:
                    chapter_no = int(re.sub(r"\D+", "", first))
                except Exception:
                    chapter_no = -1
                if is_header or start <= chapter_no <= end:
                    l2_lines.append(line)
            elif stripped:
                clipped_append(l2_lines, line, 1200)
            continue

        if in_l25:
            clipped_append(l25_lines, line, 5000)
            continue

        clipped_append(l1_lines, line, 2500)

    if not l2_lines:
        return _clip_text(raw, 8000)
    parts = [
        "【L1/全局摘要】\n" + "\n".join(x for x in l1_lines if x).strip(),
        f"【L2 章节地图 · 本批第 {start}-{end} 章】\n" + "\n".join(l2_lines).strip(),
    ]
    if l25_lines:
        parts.append("【L2.5 坑清单摘要】\n" + "\n".join(l25_lines).strip())
    return "\n\n".join(p for p in parts if p.strip())


def _beats_for_chapter(project_dir: str, ch_num: int, strict: bool = False) -> str:
    beats = _read_beats(project_dir)
    block = _beats_chapter_block(beats, ch_num)
    if block:
        return block
    if strict:
        return ""
    # 只读诊断场景允许兜底压缩版；生成 L3/L4 前会走 strict 检查，不能裸奔。
    return _clip_text(beats, 6000)


def _chapter_beats_block_reason(project_dir: str, ch_num: int) -> str:
    base = _beats_block_reason(project_dir)
    if base:
        return base
    if not _beats_for_chapter(project_dir, ch_num, strict=True):
        return f"缺少第 {ch_num} 章 L2.7 场景节拍：请重新生成完整场景节拍，再进入本章 L3/L4。"
    return ""


def gen_beats(project_dir: str, payload: dict) -> dict:
    """L2.7 场景节拍：结构过关后，把 L2 章节地图细化成每章 3-8 个 beat。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "architect")
    probs = roster_mod.validate_card(role) if role else ["架构师角色卡不存在"]
    if probs:
        return {"ok": False, "error": "架构师未通过上岗校验：" + "；".join(probs)}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    outline = _read_stage_file(project_dir, "L2_outline.md")
    if not bible.strip() or not outline.strip():
        return {"ok": False, "error": "需要 L0 圣经 + L2 大纲才能生成 L2.7 场景节拍。"}
    spec = _load_spec(project_dir)
    chapter_count = _chapter_count(spec)
    coverage_error = _outline_coverage_error(outline, chapter_count)
    if coverage_error:
        return {"ok": False, "error": coverage_error + " 场景节拍已阻断，请先补齐 L2。", "stage": "L2.7"}
    characters, char_error = _ensure_character_context(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    l3_range = _range_text(spec, "l3_words", 2000, 3000)
    l4_range = _range_text(spec, "l4_words", 8000, 10000)
    compact_response = bool(payload.get("compact_response"))
    if payload.get("force"):
        for path in (_beats_path(project_dir), _beats_partial_path(project_dir), _beats_state_path(project_dir)):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass
        try:
            shutil.rmtree(_beats_parts_dir(project_dir))
        except FileNotFoundError:
            pass
    else:
        final_text = _read_beats(project_dir)
        if final_text.strip() and not _missing_beat_chapters_from_text(final_text, chapter_count):
            return {
                "ok": True,
                "text": None if compact_response else final_text,
                "model": "",
                "stage": "L2.7",
                "role": role.get("id"),
                "provider": "",
                "usage": {"input": 0, "output": 0},
                "cost": {"usd": 0.0, "cny": 0.0},
                "elapsed": 0.0,
                "artifact": "L2_7_beats.md",
                "partial": False,
                "progress": 1.0,
                "completed_chapters": chapter_count,
                "total_chapters": chapter_count,
                "remaining_chapters": 0,
                "msg": "L2.7 场景节拍已存在且完整。",
            }

    accumulated_blocks = _load_beats_blocks(project_dir, chapter_count)
    missing_before = [idx for idx in range(1, chapter_count + 1) if idx not in accumulated_blocks]
    if not missing_before:
        try:
            _write_beats_progress(project_dir, accumulated_blocks, chapter_count, [], complete=True)
        except Exception as e:
            return {"ok": False, "error": f"L2.7 场景节拍写入失败，已阻断流程：{e}", "stage": "L2.7"}
        return {
            "ok": True,
            "text": None if compact_response else _beats_text_from_blocks(accumulated_blocks, chapter_count),
            "model": "",
            "stage": "L2.7",
            "role": role.get("id"),
            "provider": "",
            "usage": {"input": 0, "output": 0},
            "cost": {"usd": 0.0, "cny": 0.0},
            "elapsed": 0.0,
            "artifact": "L2_7_beats.md",
            "partial": False,
            "progress": 1.0,
            "completed_chapters": chapter_count,
            "total_chapters": chapter_count,
            "remaining_chapters": 0,
            "msg": "L2.7 场景节拍已从续跑缓存合并完成。",
        }

    spec_ctx = _spec_context(project_dir, "L2.7场景节拍")
    ctx = truth_mod.as_context(project_dir)
    base_prompt = (ctx + "\n\n" if ctx else "") + f"""{spec_ctx}

请基于 L0 圣经、L0.5 人物角色卡和 L2 大纲，生成【L2.7 场景节拍】。

用途：L2.7 是 L3 草稿和 L4 扩容的硬骨架，目标是减少自由发挥、人物漂移和返工循环。

硬约束：
1. 整书最终必须正好覆盖 {chapter_count} 章，章次连续；本次只输出系统指定批次。
2. 每章 3-8 个 beat；短章可 3-4 个，关键章可 6-8 个。
3. 每个 beat 必须写清：POV、地点、时间锚、场景目标、冲突、转折、情绪变化、伏笔动作、必守事实、禁止漂移。
4. 每章 beat 加起来要能承载 L3 {l3_range} 字草稿和 L4 {l4_range} 字扩容。
5. 不新增 L0/L0.5/L2 未承诺的大型机构、隐藏身世、能力体系或关键亲缘；必要补桥只能用小物证/小动作/小对话。
6. 只输出 Markdown，不要解释，不要代码围栏。
7. 所有专名、角色身份、系统功能、规则、物件数量、资金/怨气/阴气数值、兑换比例、消耗与奖励，必须逐字有来源；来源没写就不得补数字、不得命名，只能写成泛化动作。
8. 禁止发明系统空间、扫描/感知、远程召唤、临时契约、属性面板、技能升级、数值奖励、余额结算等方便剧情的能力；不得把普通叙事动作包装成新系统功能。
9. beat 只把 L2 核心任务拆成可写场景，不得新增会约束后文的历史真相、组织关系、角色能力、产权机制或物件来源。可自由补充的范围仅限环境、表情、走位和不产生新事实的小对话。
10. 不做来源没有明确给出的算术。若本章只写“交易/消耗/增长”，beat 也只写相同程度，不得自行计算剩余余额或换算率。
11. 「必守事实」只能直接复述 L0/L0.5/本章 L2 已给事实；不得把为了写场景临时补的动作、地点或猜测升级为后续硬设定。
12. 「禁止漂移」只能约束不得偏离本章 L2 任务、不得提前后续任务、不得改变已知人物状态；禁止在这一列发明新的世界规则、反噬理由、系统能力或历史事实。
13. 默认把本章 L2 行内各分句视为时间顺序，beat 必须严格按原顺序拆解；不得把“觉醒后前往”“交易后获得”“发现后决定”等后置动作搬到前面，也不得为赶路、等待或准备补写来源没有的安全区、旧物、前世发现史。

输出格式必须稳定：
# L2.7 场景节拍
## 第 1 章《章名》
| Beat | POV | 地点 | 时间 | 场景目标 | 冲突 | 转折 | 情绪变化 | 伏笔动作 | 必守事实 | 禁止漂移 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | ... |

【L0.5/L0.6 人物档案】
{characters}

【L0 圣经】
{bible}
"""

    batch_size = max(1, min(int(payload.get("batch_size") or 3), 8))
    all_batches = _chunk_missing_chapters(missing_before, batch_size)
    if "max_batches" in payload:
        max_batches = max(1, min(int(payload.get("max_batches") or 1), 12))
    elif _spec_mode(spec) == "regression" or chapter_count <= 12:
        max_batches = len(all_batches)
    else:
        max_batches = 1
    batches = all_batches[:max_batches]
    attempts = []
    total_input = 0
    total_output = 0
    total_cny = 0.0
    total_usd = 0.0
    total_elapsed = 0.0
    models = []
    providers = []

    retry_limit = max(0, min(int(payload.get("retry_missing") or 2), 3))
    parallel_batches = max(1, min(int(payload.get("parallel_batches") or 1), 3, len(batches)))
    beat_config = _load_config()
    beat_model_ref = (payload.get("model", "")
                      or _role_model_ref(beat_config, "draft_writer")
                      or _role_model_ref(beat_config, "batch_auditor")
                      or _role_model_ref(beat_config, "structure_auditor")
                      or _role_model_ref(beat_config, "architect"))
    audit_role = roster_mod.get_role(project_dir, "structure_auditor") or role
    audit_model_ref = (payload.get("audit_model", "")
                       or _role_model_ref(beat_config, "draft_writer")
                       or _role_model_ref(beat_config, "structure_auditor")
                       or _role_model_ref(beat_config, "truth_archivist")
                       or _role_model_ref(beat_config, "architect"))
    outline_rows = _outline_table_rows(outline, chapter_count)

    def run_beat_batch(batch: tuple[int, int]) -> dict:
        start, end = batch
        local_attempts = []
        metrics = {"input": 0, "output": 0, "cny": 0.0, "usd": 0.0, "elapsed": 0.0}
        outline_excerpt = "\n".join(outline_rows[idx] for idx in range(start, end + 1) if idx in outline_rows)
        future_excerpt = "\n".join(
            outline_rows[idx]
            for idx in range(end + 1, min(chapter_count, end + 2) + 1)
            if idx in outline_rows
        )
        prior_beats = _prior_beats_context(accumulated_blocks, start)
        if payload.get("compile_from_outline"):
            try:
                compiled = _compile_beat_batch(outline_rows, start, end)
                source_context = "\n\n".join((bible, characters, outline_excerpt, prior_beats))
                validation_issues = _validate_beat_batch(compiled, start, end)
                validation_issues.extend(_beat_batch_local_issues(compiled, source_context, future_excerpt))
                attempt = {
                    "range": [start, end], "attempt": 1, "ok": not validation_issues,
                    "model": "outline-compiler", "provider": "local",
                    "error": "；".join(validation_issues[:8]), "missing": [],
                    "validation_issues": validation_issues,
                }
                if validation_issues:
                    return {
                        "ok": False,
                        "error": f"L2.7 第 {start}-{end} 章确定性编译失败：" + "；".join(validation_issues[:8]),
                        "range": [start, end], "attempts": [attempt], "metrics": metrics,
                    }
                return {
                    "ok": True, "range": [start, end], "text": compiled,
                    "attempts": [attempt], "metrics": metrics,
                }
            except Exception as exc:
                return {
                    "ok": False, "error": f"L2.7 第 {start}-{end} 章确定性编译失败：{exc}",
                    "range": [start, end], "attempts": [], "metrics": metrics,
                }
        batch_user = base_prompt + f"""

【本批输出范围】
只生成第 {start}-{end} 章的 L2.7 场景节拍。不要输出范围外章节。
每个章节标题必须写成 `## 第 N 章《章名》`，N 必须使用阿拉伯数字实际章号，禁止写“一/二/十八”等中文数字。
本批为单章时默认只写 3-5 个 beat；只有 L2 本章明确包含 6 个以上独立事件时才允许更多，禁止用等待、赶路、翻物资、看旧照片等无来源桥段凑 beat。

【L2 本批章节地图硬来源（只允许使用这些章节行，不得借用后部专名）】
{outline_excerpt}

【前序 4 章节拍（必须自然承接，不得重置时间、地点、持有物或人物状态）】
{prior_beats}
"""
        max_tokens = min(12000, max(2600, (end - start + 1) * 1700))
        txt = ""
        missing_in_batch = []
        validation_issues = []

        def add_metrics(result: dict) -> None:
            if not result.get("ok"):
                return
            usage = result.get("usage") or {}
            cost = result.get("cost") or {}
            metrics["input"] += int(usage.get("input") or 0)
            metrics["output"] += int(usage.get("output") or 0)
            metrics["cny"] += float(cost.get("cny") or 0)
            metrics["usd"] += float(cost.get("usd") or 0)
            metrics["elapsed"] += float(result.get("elapsed") or 0)

        for attempt_no in range(retry_limit + 1):
            prompt = batch_user
            if attempt_no > 0:
                issue_text = "；".join(validation_issues[:8]) if validation_issues else "格式不完整"
                prompt += f"""

【重试要求】
上一轮本批输出存在以下问题，已被系统拒绝：{issue_text}。
请重新完整输出第 {start}-{end} 章，不要解释，不要省略任何章。章节标题必须使用阿拉伯数字。
"""
            r = _run_role(project_dir, role, prompt, f"L2.7_ch{start}_{end}",
                          model_override=beat_model_ref, max_tokens=max_tokens)
            attempt = {
                "range": [start, end],
                "attempt": attempt_no + 1,
                "ok": bool(r.get("ok")),
                "model": r.get("model", ""),
                "provider": r.get("provider", ""),
                "error": r.get("error", ""),
            }
            local_attempts.append(attempt)
            add_metrics(r)
            if not r.get("ok"):
                return {
                    "ok": False,
                    "error": f"L2.7 第 {start}-{end} 章批次生成失败：" + (r.get("error") or "未知错误"),
                    "range": [start, end], "attempts": local_attempts, "metrics": metrics,
                }
            txt = _normalize_chapter_headings(_clean_model_markdown(r.get("text") or ""))
            source_context = "\n\n".join((bible, characters, outline_excerpt, prior_beats))
            txt = _sanitize_beat_candidate(txt, source_context)
            validation_issues = _validate_beat_batch(txt, start, end)
            validation_issues.extend(_beat_batch_local_issues(txt, source_context, future_excerpt))
            missing_in_batch = [idx for idx in range(start, end + 1) if not _beats_chapter_block(txt, idx)]
            local_attempts[-1]["missing"] = missing_in_batch
            if not validation_issues:
                audit = {}
                audit_data = {}
                audit_issues: list[str] = []
                audit_protocol_error = ""
                for audit_attempt in range(1, 2):
                    audit_prompt = _beat_batch_audit_prompt(
                        source_context, outline_excerpt, future_excerpt, prior_beats, txt, start, end)
                    if audit_attempt > 1:
                        audit_prompt += "\n上一轮没有返回有效裁决。现在只输出单行 JSON，不得输出占位词或推理过程。"
                    audit = _run_role(
                        project_dir, audit_role, audit_prompt,
                        f"L2.7_AUDIT_ch{start}_{end}", model_override=audit_model_ref,
                        max_tokens=min(1800, max(900, (end - start + 1) * 450)),
                    )
                    add_metrics(audit)
                    audit_data = _json_object_from_text(audit.get("text") or "") if audit.get("ok") else {}
                    raw_issues = audit_data.get("issues") or []
                    if isinstance(raw_issues, str):
                        raw_issues = [raw_issues]
                    audit_issues = [str(item).strip() for item in raw_issues if str(item).strip()]
                    verdict = str(audit_data.get("verdict") or "").strip()
                    placeholder = any(item in {"具体问题", "请具体说明", "问题"} for item in audit_issues)
                    valid_protocol = (verdict == "通过" and not audit_issues) or (verdict == "打回" and bool(audit_issues))
                    if audit.get("ok") and valid_protocol and not placeholder:
                        audit_protocol_error = ""
                        break
                    audit_protocol_error = ("独立节拍审查调用失败：" + (audit.get("error") or "未知错误")
                                            if not audit.get("ok")
                                            else "独立节拍审查返回了无效或截断的 JSON 裁决")
                if audit_protocol_error:
                    validation_issues.append(audit_protocol_error)
                elif str(audit_data.get("verdict") or "") == "打回":
                    validation_issues.extend(audit_issues[:8])
                local_attempts[-1]["audit_verdict"] = audit_data.get("verdict") or "检查失败"
                local_attempts[-1]["audit_issues"] = audit_issues
            local_attempts[-1]["validation_issues"] = validation_issues
            if not validation_issues:
                return {
                    "ok": True, "range": [start, end], "text": txt,
                    "attempts": local_attempts, "metrics": metrics,
                    "model": r.get("model", ""), "provider": r.get("provider", ""),
                }
        if validation_issues:
            shown = "；".join(validation_issues[:8])
            return {
                "ok": False,
                "error": f"L2.7 第 {start}-{end} 章批次格式不完整：{shown}，已拒绝写入。",
                "range": [start, end], "attempts": local_attempts, "metrics": metrics,
            }
        return {"ok": False, "error": f"L2.7 第 {start}-{end} 章批次未知失败。",
                "range": [start, end], "attempts": local_attempts, "metrics": metrics}

    failed_batches = []
    succeeded_batches = 0
    outcomes = []
    write_error = ""

    def commit_outcome(outcome: dict) -> None:
        nonlocal total_input, total_output, total_cny, total_usd, total_elapsed, succeeded_batches, write_error
        outcomes.append(outcome)
        attempts.extend(outcome.get("attempts") or [])
        metrics = outcome.get("metrics") or {}
        total_input += int(metrics.get("input") or 0)
        total_output += int(metrics.get("output") or 0)
        total_cny += float(metrics.get("cny") or 0)
        total_usd += float(metrics.get("usd") or 0)
        total_elapsed += float(metrics.get("elapsed") or 0)
        if not outcome.get("ok"):
            failed_batches.append(outcome.get("error") or "未知批次失败")
            return
        start, end = outcome.get("range")
        incoming_blocks = _extract_beats_blocks(outcome.get("text") or "", chapter_count)
        try:
            _write_beats_part(project_dir, start, end,
                              _beats_text_from_blocks(incoming_blocks, chapter_count))
            accumulated_blocks.update(incoming_blocks)
            _write_beats_progress(project_dir, accumulated_blocks, chapter_count, attempts, complete=False)
        except Exception as e:
            write_error = f"L2.7 场景节拍续跑缓存写入失败，已阻断流程：{e}"
            return
        succeeded_batches += 1
        if outcome.get("model") and outcome.get("model") not in models:
            models.append(outcome.get("model"))
        if outcome.get("provider") and outcome.get("provider") not in providers:
            providers.append(outcome.get("provider"))

    if parallel_batches > 1:
        with ThreadPoolExecutor(max_workers=parallel_batches) as pool:
            futures = [pool.submit(run_beat_batch, batch) for batch in batches]
            for future in as_completed(futures):
                commit_outcome(future.result())
    else:
        for batch in batches:
            commit_outcome(run_beat_batch(batch))

    if write_error:
        return {"ok": False, "error": write_error, "stage": "L2.7"}

    if failed_batches and succeeded_batches == 0:
        return {
            "ok": False, "error": "；".join(failed_batches[:3]), "stage": "L2.7",
            "usage": {"input": total_input, "output": total_output},
            "cost": {"usd": round(total_usd, 6), "cny": round(total_cny, 4)},
            "elapsed": round(total_elapsed, 2), "beat_batches": attempts, "partial": True,
        }

    missing = [idx for idx in range(1, chapter_count + 1) if idx not in accumulated_blocks]
    if missing:
        completed = chapter_count - len(missing)
        progress = round(completed / max(1, chapter_count), 4)
        return {
            "ok": True,
            "text": None if compact_response else _beats_text_from_blocks(accumulated_blocks, chapter_count),
            "msg": f"L2.7 场景节拍已完成 {completed}/{chapter_count} 章，下次将从缺口续跑。",
            "partial": True,
            "progress": progress,
            "completed_chapters": completed,
            "total_chapters": chapter_count,
            "remaining_chapters": len(missing),
            "stage": "L2.7",
            "model": ",".join(models),
            "role": role.get("id"),
            "provider": ",".join(providers),
            "usage": {"input": total_input, "output": total_output},
            "cost": {"usd": round(total_usd, 6), "cny": round(total_cny, 4)},
            "elapsed": round(total_elapsed, 2),
            "artifact": "L2_7_beats.parts",
            "beat_batches": attempts,
        }
    try:
        _write_beats_progress(project_dir, accumulated_blocks, chapter_count, attempts, complete=True)
    except Exception as e:
        return {"ok": False, "error": f"L2.7 场景节拍写入失败，已阻断流程：{e}", "stage": "L2.7"}
    return {
        "ok": True,
        "text": None if compact_response else _beats_text_from_blocks(accumulated_blocks, chapter_count),
        "model": ",".join(models),
        "stage": "L2.7",
        "role": role.get("id"),
        "provider": ",".join(providers),
        "usage": {"input": total_input, "output": total_output},
        "cost": {"usd": round(total_usd, 6), "cny": round(total_cny, 4)},
        "elapsed": round(total_elapsed, 2),
        "artifact": "L2_7_beats.md",
        "partial": False,
        "progress": 1.0,
        "completed_chapters": chapter_count,
        "total_chapters": chapter_count,
        "remaining_chapters": 0,
        "beat_batches": attempts,
    }


def review_structure(project_dir: str, payload: dict) -> dict:
    """第一道结构关卡：走「结构审查官」，吃圣经+人物卡+大纲，出裁决（通过/打回）。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "structure_auditor")
    probs = roster_mod.validate_card(role) if role else ["结构审查官角色卡不存在"]
    if probs:
        return {"ok": False, "error": "结构审查官未通过上岗校验：" + "；".join(probs)}
    has_inline_input = bool(payload.get("bible") or payload.get("outline") or payload.get("characters"))
    bible = payload.get("bible") or _read_stage_file(project_dir, "L0_bible.md")
    outline = payload.get("outline") or _read_stage_file(project_dir, "L2_outline.md")
    if not bible.strip() or not outline.strip():
        return {"ok": False, "error": "需要 L0 圣经 + 大纲都就位才能过结构关卡。"}
    coverage_error = _outline_coverage_error(outline, _chapter_count(_load_spec(project_dir)))
    if coverage_error:
        report = "裁决：打回\n\n## 剧情逻辑\n- " + coverage_error + \
            "\n\n## 人物动机\n无\n\n## 伏笔布局\n- 缺失章节无法承载对应伏笔。\n\n## 建议项\n无\n\n## 必改项\n1. 补齐连续 L2 章节地图后再审。"
        if not has_inline_input:
            try:
                _write_gate(project_dir, "打回", report, model="local-outline-coverage")
            except Exception as e:
                return {"ok": False, "error": f"结构裁决写入 gate.json 失败，已阻断流程：{e}"}
        return {"ok": True, "text": report, "stage": "GATE1", "verdict": "打回", "provider": "local"}
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    user = _structure_gate_prompt(project_dir, bible, characters, outline)
    r = _run_role(project_dir, role, user, "GATE1", model_override=payload.get("model", ""))
    if r.get("ok"):
        # 从裁决文本里抽 通过/打回，给 Swift 一个结构化结论
        txt = r.get("text", "")
        verdict = _extract_verdict(txt)
        r["verdict"] = verdict
        if not has_inline_input:
            try:
                _write_gate(project_dir, verdict, txt, model=r.get("model", ""))
            except Exception as e:
                return {"ok": False, "error": f"结构裁决写入 gate.json 失败，已阻断流程：{e}"}
    return r


def gate_override(project_dir: str, payload: dict) -> dict:
    """人工放行当前大纲：保留原审查报告，把 gate 标记为 override=True。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    if not project_dir:
        return {"ok": False, "error": "project_dir 为空，无法人工放行。"}
    outline = _read_stage_file(project_dir, "L2_outline.md")
    if not outline.strip():
        return {"ok": False, "error": "找不到 L2_outline.md，无法对当前大纲人工放行。"}
    coverage_error = _outline_coverage_error(outline, _chapter_count(_load_spec(project_dir)))
    if coverage_error:
        return {"ok": False, "error": coverage_error + " 缺章属于数据不完整，人工放行不能绕过。"}
    gate = _read_gate(project_dir)
    verdict = gate.get("verdict") or payload.get("verdict") or "人工放行"
    report = payload.get("report") or gate.get("report") or "人工放行：无既有结构审查报告。"
    note = payload.get("note") or "人工放行"
    try:
        _write_gate(project_dir, verdict, report, model=gate.get("model", ""), override=True, note=note)
    except Exception as e:
        return {"ok": False, "error": f"人工放行写入 gate.json 失败：{e}"}
    return {"ok": True, "text": report, "stage": "GATE1", "verdict": verdict}


def rewrite_outline_block(project_dir: str, payload: dict) -> dict:
    """按结构审查意见改写单个大纲段落/表格行。只返回替换文本，不直接写盘。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "architect")
    probs = roster_mod.validate_card(role) if role else ["架构师角色卡不存在"]
    if probs:
        return {"ok": False, "error": "架构师未通过上岗校验：" + "；".join(probs)}
    block = (payload.get("block") or "").strip("\n")
    issue = (payload.get("issue") or "").strip()
    outline = payload.get("outline") or _read_stage_file(project_dir, "L2_outline.md")
    review = payload.get("review") or _read_stage_file(project_dir, "structure_review.md")
    bible = payload.get("bible") or _read_stage_file(project_dir, "L0_bible.md")
    if not block.strip():
        return {"ok": False, "error": "待改写段落为空。"}
    if not issue:
        return {"ok": False, "error": "缺少对应审查意见，无法定向改写。"}
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec_ctx = _spec_context(project_dir, "大纲单段改写")
    user = f"""{spec_ctx}

请按结构审查意见，只改写下面这一段大纲文本。

要求：
1. 只输出改写后的替换文本，不要解释，不要 Markdown 代码围栏。
2. 保持原段落的格式类型：如果原文是表格行，仍输出一行 Markdown 表格；如果是标题/列表/正文，也保持同类格式。
3. 不要改写整份大纲，不要新增无关章节。
4. 必须回应审查意见指出的问题，并与全局大纲一致。
5. 必须遵守 L0.5 人物角色卡；不得改变角色身份、核心动机、关系、秘密或禁止漂移项，除非人物卡已经明确允许。
6. 必须保持 S0 的频道、类型、章节数和 L3/L4 厚度约束。

【结构审查意见】
{issue}

【L0.5 人物角色卡】
{characters}

【待改写段落】
{block}

【完整大纲上下文】
{outline}

【完整审查报告】
{review}
"""
    r = _run_role(project_dir, role, user, "L2_REWRITE", model_override=payload.get("model", ""),
                  max_tokens=1600)
    if r.get("ok"):
        txt = (r.get("text") or "").strip()
        if txt.startswith("```"):
            lines = txt.splitlines()
            if len(lines) >= 3:
                txt = "\n".join(lines[1:-1]).strip()
        r["text"] = txt
    return r


def _clean_model_markdown(text: str) -> str:
    txt = (text or "").strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if len(lines) >= 3:
            txt = "\n".join(lines[1:-1]).strip()
    return txt


def _looks_like_full_outline(text: str, chapter_count: int = 0) -> bool:
    txt = (text or "").strip()
    if len(txt) < 1200:
        return False
    required = ["【L1 分部概览】", "【L2 章节地图】", "【L2.5 坑清单】"]
    if not all(x in txt for x in required):
        return False
    if "章次" not in txt or "核心任务" not in txt:
        return False
    if txt.count("|") < 20:
        return False
    if chapter_count and _outline_coverage_error(txt, chapter_count):
        return False
    return True


def _chapter_by_id(project_dir: str, ch_num: int) -> dict:
    for ch in _load_chapter_queue(project_dir):
        try:
            if int(ch.get("id") or 0) == int(ch_num):
                return ch
        except Exception:
            continue
    return {}


def _chapter_map_line(ch: dict) -> str:
    if not ch:
        return "无"
    cid = ch.get("id", "?")
    title = ch.get("title") or ""
    pov = ch.get("pov") or "未标注"
    task = _clip_text(ch.get("task") or "", 260)
    emotion = ch.get("emotion") or "未标注"
    return f"第 {cid} 章《{title}》｜视角:{pov}｜情绪:{emotion}｜任务:{task}"


def _stage_tail(project_dir: str, ch_num: int, limit: int = 1200) -> str:
    if ch_num <= 0:
        return ""
    text, fname = _read_accepted_chapter(project_dir, ch_num)
    if not text.strip():
        return ""
    return f"{fname} 末段：{_clip_text(text[-max(limit * 2, limit):], limit)}"


def _stage_head(project_dir: str, ch_num: int, limit: int = 900) -> str:
    if ch_num <= 0:
        return ""
    text, fname = _read_accepted_chapter(project_dir, ch_num)
    if not text.strip():
        return ""
    return f"{fname} 开头：{_clip_text(text[:max(limit * 2, limit)], limit)}"


def _character_lock_digest(characters: str) -> str:
    keys = [
        "禁止", "不得", "不可", "不能", "身份", "姓名", "名字", "性别", "年龄", "职业",
        "关系", "动机", "目标", "欲望", "伤口", "秘密", "父", "母", "妹", "弟", "导师",
        "反派", "主角", "师", "学徒", "搭档", "伙伴", "恋", "仇"
    ]
    lines = []
    for raw in (characters or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if any(k in line for k in keys):
            lines.append(line)
        if len(lines) >= 80:
            break
    digest = "\n".join(lines).strip()
    if not digest:
        digest = _clip_text(characters or "", 5000)
    if len(digest) > 9000:
        digest = digest[:8800] + "\n……"
    return digest or "未找到人物锁摘要；仍必须严格遵守完整 L0.5 人物角色卡。"


def _chapter_fact_lock(project_dir: str, ch_num: int, characters: str, stage: str) -> str:
    """动笔前章节合同：把章节地图、相邻边界、人物禁漂移项压成硬约束。"""
    try:
        num = int(ch_num)
    except Exception:
        num = 0
    current = _chapter_by_id(project_dir, num)
    prev_ch = _chapter_by_id(project_dir, num - 1)
    next_ch = _chapter_by_id(project_dir, num + 1)
    prev_tail = _stage_tail(project_dir, num - 1)
    next_head = _stage_head(project_dir, num + 1)
    beats = _beats_for_chapter(project_dir, num)
    char_digest = _character_lock_digest(characters)
    return f"""【章节事实锁 · {stage}】
本章合同：
- 当前章：{_chapter_map_line(current)}
- 上一章地图：{_chapter_map_line(prev_ch)}
- 下一章地图：{_chapter_map_line(next_ch)}
- 上一章既有出口：{prev_tail or '暂无上一章成稿；只能按章节地图承接。'}
- 下一章既有入口：{next_head or '暂无下一章成稿；只能按章节地图预留入口，不得提前完成下一章任务。'}

【本章 L2.7 场景节拍】
{beats or '缺少本章 L2.7 场景节拍；必须按章节地图与审查报告执行。'}

【人物/身份/关系锁摘要】
{char_digest}

硬性禁令：
1. 禁止改名、换性别、换亲属关系、换职业身份、换年龄段、换导师/搭档/反派功能；人物别名/小名必须已在 L0.5 或上文出现，否则不用。
2. 本章 POV 必须服从章节地图的「视角」字段；如需交代他人行动，只能用当前 POV 可见、可听、书信、传闻、后果痕迹或短小场景切片，不能整章换主视角。
3. 本章只完成「当前章核心任务」；不得提前解决下一章任务，不得把后续专有名词、身份揭示、牺牲、结局提前公开。
4. 必须承接上一章出口，并给下一章入口留下合理钩子；如果上/下章既有成稿与地图冲突，以 L0.5 + L2 章节地图 + 真相档案为准。
5. 禁止临时新增大型机构、隐藏血统、亲属死亡真相、恋爱线、神器规则或反派幕后身份来补洞；需要过渡时，只能增加小动作、小物证、小对话。
6. 禁止夹杂英文词、现代互联网口吻或与 S0 题材不符的说法。
7. 若输入草稿中已有明显违反事实锁之处，后续阶段必须悄悄纠正，不要放大错误。
8. 若 L2.7 场景节拍与待处理正文冲突，以 L2.7 场景节拍为准；必须修正 POV、地点、时间锚、scene_goal、turn、required_facts、forbidden_drift。
9. 不要输出本锁或自检说明，只输出目标正文。
"""


def rewrite_outline_global(project_dir: str, payload: dict) -> dict:
    """按结构审查意见改写整份大纲。只返回新大纲，不直接写盘。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    role = roster_mod.get_role(project_dir, "architect")
    probs = roster_mod.validate_card(role) if role else ["架构师角色卡不存在"]
    if probs:
        return {"ok": False, "error": "架构师未通过上岗校验：" + "；".join(probs)}
    outline = (payload.get("outline") or _read_stage_file(project_dir, "L2_outline.md")).strip()
    review = (payload.get("review") or _read_stage_file(project_dir, "structure_review.md")).strip()
    bible = payload.get("bible") or _read_stage_file(project_dir, "L0_bible.md")
    if not outline:
        return {"ok": False, "error": "缺少当前大纲，无法全局改写。"}
    if not review:
        return {"ok": False, "error": "缺少结构审查意见，无法定向改写。"}
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec_ctx = _spec_context(project_dir, "大纲全局改写")
    user = f"""{spec_ctx}

请按结构审查意见，做一次“保守补丁式返修版”L1/L2/L2.5 大纲改写。

要求：
1. 只输出改写后的完整大纲，不要解释，不要 Markdown 代码围栏。
2. 必须保留原有层级、章节表格、字段结构，能让下游章节队列继续解析。
3. 必须逐条消灭『必改项』，不是“提到问题”，而是把具体解决方案写进 L1、L2 章节任务、L2.5 坑清单。
4. 审查意见给出多个备选解释时，你必须选择一个并固定为事实；禁止继续写“或”“某种原因”“做出明确抉择”这类悬置说法。
5. 每个关键因果都要落成可执行章节动作：谁因为什么线索做什么选择，失败代价是什么，后果是什么。
6. 若审查意见要求“明确最终选择/代价/封印/牺牲/倒台/合作路径”，必须写出具体结果和可感知形态，不能只写抽象词。
7. 若审查意见要求“补全路径/理由/技术分工/权力链条/时间线”，必须给出具体路径、具体理由、具体机制，并在相关章节任务中落点。
8. 输出前在内部自检：逐条必改项都能在新大纲中找到明确答案；若找不到，继续改到能找到为止。
9. L0.5 人物角色卡是硬约束：不得改变角色身份、核心动机、关系、秘密、禁止漂移项；修补漏洞只能使用人物卡已有信息、当前大纲已有设定，或低成本推定。
10. 采用最小补丁原则：优先修改已有章节任务和坑清单，不要为补一个洞新增更大的未铺垫组织、血缘、身世、魔法/技术规则、全能证据、临时救星或新反派。
11. 保持 S0 指定的频道、主类型、题材、调性、章节总数和 L3/L4 厚度结构；不要套用其他故事类型的模板，不要引入当前 L0/L0.5/大纲中不存在的专名、职业、机构或设定。
12. 结尾闭环必须来自主角和已铺垫角色的选择、代价、证据、权力变化或情感决断；如果审查要求制度性崩塌/反派倒台，必须补足政治、商业、军队、联盟、舆论等当前故事已有权力因素中的因果链。
13. 若必改项涉及时间线、物件、邮资、血迹、伤口、证据或空间动作，必须写出物理闭环：物件从哪里来、谁拿到、如何使用/支付、血迹/伤口如何产生、角色在什么距离/地点看见或听见，不得只写“触发”“唤醒”“完成闭环”。

特别禁止：
- “某种原因”“可能”“似乎”“暗示”“试图”“做出明确抉择”但不写选择结果。
- “A 或 B”“承担真相或拥抱虚假”等二选一悬置。
- 只把审查意见改写成概念性介绍，却没有写入章节任务。
- 为修一个洞新造三个洞：隐藏身份巧合、反派降智、临时权威机构、未铺垫情感爆点、万能证据、突然亲缘。

大纲边界：
- L2 章节任务只写“核心冲突 + 选择 + 后果”，不写正文级对话、完整场景和内心戏。
- 人物动机只需补足可执行锚点，例如“谁因哪段关系/债务/恐惧而行动”，不需要展开整条情感支线。
- 如果审查意见要求正文细节，请在大纲中补“锚点”和“章节落点”，不要把 L2 改成正文梗概。
- 保留足够空间给 L3/L4 写作，但所有『必改项』必须能在大纲层看到明确前提和方向。

【L0 圣经】
{bible}

【L0.5 人物角色卡】
{characters}

【结构审查意见】
{review}

【当前大纲】
{outline}
"""
    r = _run_role(project_dir, role, user, "L2_REWRITE_GLOBAL",
                  model_override=payload.get("model", ""), max_tokens=8000)
    if not r.get("ok"):
        return r

    txt = _clean_model_markdown(r.get("text") or "")
    if not _looks_like_full_outline(txt, _chapter_count(_load_spec(project_dir))):
        return {"ok": False, "error": "AI 全局改写没有返回完整 L1/L2/L2.5 大纲，已拒绝写入草稿。"}
    r["text"] = txt

    audit_role = roster_mod.get_role(project_dir, "structure_auditor")
    audit_probs = roster_mod.validate_card(audit_role) if audit_role else ["结构审查官角色卡不存在"]
    if audit_probs or not payload.get("self_audit", True):
        return r

    max_repairs = int(payload.get("max_repair_rounds", 2))
    max_repairs = max(1, min(max_repairs, 3))
    audit_text = ""

    for round_no in range(max_repairs + 1):
        audit_user = _structure_gate_prompt(project_dir, bible, characters, txt)
        audit = _run_role(project_dir, audit_role, audit_user, f"L2_REWRITE_AUDIT_{round_no}",
                          model_override=payload.get("model", ""), max_tokens=4000)
        audit_text = audit.get("text", "") if audit.get("ok") else ""
        audit_verdict = _extract_verdict(audit_text)

        if audit_verdict == "通过":
            r["self_audit_verdict"] = "通过"
            r["self_audit_report"] = audit_text
            return r

        if round_no >= max_repairs:
            r["self_audit_verdict"] = "打回"
            r["self_audit_report"] = audit_text or "内部复审未通过，但审查报告为空。"
            return r

        repair_user = user + f"""

【当前改写稿】
{txt}

【内部复审报告】
{audit_text}

第 {round_no + 1} 轮内部复审仍未通过。请在当前改写稿基础上继续做“定点外科修补”，只输出最终完整大纲。
要求：
1. 不重写题材和世界观，不扩展无关设定，只修复复审报告列出的硬伤。
2. 每条编号问题必须落到具体章节任务或 L2.5 坑清单里，不要只改 L1 概览。
3. 时间线必须写出明确先后顺序；关键证据、权力、契约、动机、代价必须给出可执行解释。
4. 如果复审报告指出人物动机问题，只能使用 L0.5 已有伤口/目标/关系补强，不得改写人物卡。
5. 不要删除章节，不要改变章节总数，不要破坏 Markdown 表格结构。
"""
        fix = _run_role(project_dir, role, repair_user, f"L2_REWRITE_GLOBAL_FIX_{round_no + 1}",
                        model_override=payload.get("model", ""), max_tokens=8000)
        if not fix.get("ok") or not (fix.get("text") or "").strip():
            r["self_audit_verdict"] = "打回"
            r["self_audit_report"] = audit_text or fix.get("error") or "内部修补失败。"
            return r

        next_txt = _clean_model_markdown(fix.get("text") or "")
        if not _looks_like_full_outline(next_txt, _chapter_count(_load_spec(project_dir))):
            r["self_audit_verdict"] = "打回"
            r["self_audit_report"] = "内部修补没有返回完整 L1/L2/L2.5 大纲，已保留上一轮完整稿。\n\n" + audit_text
            return r
        r.update(fix)
        txt = next_txt
        r["text"] = txt
        if project_dir:
            try:
                preview_dir = os.path.join(project_dir, "outline_rewrite_previews")
                os.makedirs(preview_dir, exist_ok=True)
                fname = f"rewrite_round{round_no + 1}_{time.strftime('%Y%m%d_%H%M%S')}.md"
                with open(os.path.join(preview_dir, fname), "w", encoding="utf-8") as f:
                    f.write(txt)
            except Exception:
                pass

    return r


def _l3_contract_audit_prompt(project_dir: str, ch_num: int, ch_task: str, bible: str,
                              characters: str, beats: str, candidate: str) -> str:
    outline = _read_stage_file(project_dir, "L2_outline.md")
    rows = _outline_table_rows(outline, _chapter_count(_load_spec(project_dir)))
    current_and_future = "\n".join(
        rows[idx] for idx in range(ch_num, min(_chapter_count(_load_spec(project_dir)), ch_num + 2) + 1)
        if idx in rows
    )
    return f"""你是 L3 草稿合同审查器。不要解释推理、不要代码围栏，只输出一个 JSON 对象。
通过时固定输出：{{"verdict":"通过","issues":[]}}
打回时输出：{{"verdict":"打回","issues":["候选正文中的具体原句与它冲突的硬来源"]}}
禁止照抄上面的 JSON 示例、字段说明或占位文字；issues 中必须是候选正文里真实存在的原句。

只审硬合同：
1. 当前章必须完整覆盖 L2.7，顺序、POV、关键动作、数字和直接结果不能改变。
2. 不得把后两章任务提前，不得重置上一章出口。
3. 不得新增或改写人物死亡方式、伤痕位置、前世年份、背叛经过、亲缘、身份、能力、系统功能、资源余额、兑换/消耗数值、组织和命名地点。
4. 来源写“推给厉鬼”就不能改成持刀刺杀；来源没有“末世第三年、拿走全部冥币”等历史，就不能补成既成事实。
5. 普通无名家具、天气、走位、表情和不产生后续约束的小对话允许，不要因文风或细节不够好打回。
6. 正文不能出现“L2、beat、事实锁、禁止漂移、模型、提示词”等制作元话语。
7. L0 与人物档案只用于识别既有世界背景，不能单独授权本章新增具体人物履历、能力、关系或行动；这些必须在“当前章任务”或“当前章 L2.7”中出现。若来源只说“有一名后来的盟友”，正文只能保留匿名盟友这一层，不得补姓名、能力、前世协助、背叛经过、封锁路线或崛起史。

【L0 摘要】
{_clip_text(bible, 6000)}

【人物档案】
{_clip_text(characters, 7000)}

【当前章及后两章 L2】
{current_and_future}

【当前章任务】
{ch_task}

【当前章 L2.7】
{beats}

【候选 L3】
{candidate}
"""


def _l3_positive_beat_source(beats: str) -> str:
    """Return only affirmative beat cells; prohibitions are not permissions."""
    positive_beat_cells: list[str] = []
    for line in (beats or "").splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and re.fullmatch(r"\d+", cells[0]) and len(cells) >= 10:
            # Exclude the final forbidden_drift cell: a prohibition is not a source permission.
            positive_beat_cells.extend(cells[1:10])
    return "\n".join(positive_beat_cells) if positive_beat_cells else (beats or "")


def _l3_contract_source(ch_task: str, beats: str, extra_source: str = "") -> str:
    return "\n".join(part for part in (
        extra_source or "",
        ch_task or "",
        _l3_positive_beat_source(beats),
    ) if part)


def _merge_l4_supplement(base: str, supplement: str) -> str:
    """Insert an L4 supplement before the final paragraph so the original ending stays intact."""
    extra = _clean_model_markdown(supplement or "")
    extra_lines = []
    for line in extra.splitlines():
        stripped = line.strip()
        if not stripped:
            extra_lines.append("")
            continue
        if stripped in ("【补写段落】", "补写段落", "新增补写段落"):
            continue
        extra_lines.append(line)
    extra = "\n".join(extra_lines).strip()
    if not extra:
        return base or ""
    paras = [p.strip() for p in re.split(r"\n\s*\n", (base or "").strip()) if p.strip()]
    if len(paras) >= 2:
        return "\n\n".join(paras[:-1] + [extra] + [paras[-1]]).strip()
    if (base or "").strip():
        return (base or "").strip() + "\n\n" + extra
    return extra


def _l3_safe_dequantize_time(source: str, candidate: str) -> tuple[str, list[str]]:
    """Remove unsupported calendar precision without inventing a replacement fact.

    Models commonly add phrases such as “1日后” or “某年” while expanding a scene
    that has no calendar anchor. Those phrases do not change the scene when made
    approximate, but they do trip the hard contract. Ages are intentionally left
    untouched because replacing an age can hide a real character contradiction.
    """
    number_pattern = re.compile(
        r"(?<![0-9A-Za-z])([0-9]+|[零一二两三四五六七八九十百千万亿]+)"
        r"\s*(个月|个?小时|分钟|年|月|日|天|点|岁)"
    )

    def parse_number(raw: str) -> int:
        try:
            return int(raw) if raw.isdigit() else _parse_zh_int(raw)
        except Exception:
            return -1

    allowed: set[tuple[int, str]] = set()
    for match in number_pattern.finditer(source or ""):
        number = parse_number(match.group(1))
        unit = match.group(2).removeprefix("个")
        if number > 0:
            allowed.add((number, unit))

    changed: list[str] = []
    spans: list[tuple[int, int, str]] = []
    for match in number_pattern.finditer(candidate or ""):
        number = parse_number(match.group(1))
        unit = match.group(2).removeprefix("个")
        raw = match.group(0)
        if number <= 0 or (number, unit) in allowed or unit == "岁":
            continue
        before = (candidate or "")[max(0, match.start() - 2):match.start()]
        after = (candidate or "")[match.end():match.end() + 2]
        if unit in ("分钟", "小时"):
            replacement = "片刻"
        elif unit in ("点",):
            replacement = "那一刻"
        elif after.startswith(("后", "内", "前")):
            replacement = "不久"
        elif unit in ("日", "天"):
            replacement = "当日" if before.endswith("第") else "那天"
        elif unit == "月":
            replacement = "一段时间"
        else:  # 年
            replacement = "多年"
        spans.append((match.start(), match.end(), replacement))
        changed.append(f"{raw}→{replacement}")

    if not spans:
        return candidate, []
    rewritten = candidate or ""
    for start, end, replacement in reversed(spans):
        rewritten = rewritten[:start] + replacement + rewritten[end:]
    return rewritten, changed


def _l3_local_contract_issues(project_dir: str, ch_num: int, ch_task: str,
                              fact_lock: str, beats: str, candidate: str) -> list[str]:
    """Catch deterministic canon leaks before spending a model call on L3 review."""
    del fact_lock  # The full lock includes next-chapter and character background, not current permissions.
    outline = _read_stage_file(project_dir, "L2_outline.md")
    rows = _outline_table_rows(outline, _chapter_count(_load_spec(project_dir)))
    current_row = rows.get(ch_num, "")
    source = _l3_contract_source(ch_task, beats, current_row)
    future = "\n".join(rows[idx] for idx in range(ch_num + 1, ch_num + 3) if idx in rows)
    issues = [item for item in _beat_batch_local_issues(candidate, source, future)
              if not item.startswith("出现本批来源未定义的城市专名")]

    number_pattern = re.compile(
        r"(?<![0-9A-Za-z])([0-9]+|[零一二两三四五六七八九十百千万亿]+)"
        r"\s*(个月|个?小时|分钟|年|月|日|天|点|岁)"
    )
    percent_pattern = re.compile(r"百分之([0-9]+|[零一二两三四五六七八九十百]+)")

    def number_unit_facts(value: str) -> set[tuple[int, str]]:
        facts: set[tuple[int, str]] = set()
        for match in number_pattern.finditer(value or ""):
            raw_number, raw_unit = match.groups()
            qualifier = (value or "")[match.start() - 1:match.start()]
            # “数十年 / 近十年 / 几十年” are deliberately approximate atmosphere,
            # not a newly asserted calendar or biography fact.
            if qualifier in ("数", "近", "约", "几", "逾"):
                continue
            if raw_unit == "点":
                before = (value or "")[max(0, match.start() - 4):match.start()]
                after = (value or "")[match.end():match.end() + 2]
                explicit_clock = any(label in before for label in ("凌晨", "早上", "上午", "中午", "下午", "晚上"))
                explicit_clock = explicit_clock or after.startswith(("钟", "整", "半"))
                if not explicit_clock:
                    continue
            if raw_unit == "日":
                before = (value or "")[max(0, match.start() - 4):match.start()]
                after = (value or "")[match.end():match.end() + 2]
                explicit_day = before.endswith("第") or "月" in before or after.startswith(("后", "内", "前"))
                if not explicit_day:
                    continue
            try:
                number = int(raw_number) if raw_number.isdigit() else _parse_zh_int(raw_number)
            except Exception:
                continue
            if number <= 0:
                continue
            unit = raw_unit.removeprefix("个")
            facts.add((number, unit))
        for match in percent_pattern.finditer(value or ""):
            raw_number = match.group(1)
            number = int(raw_number) if raw_number.isdigit() else _parse_zh_int(raw_number)
            facts.add((number, "百分比"))
        return facts

    allowed_numbers = number_unit_facts(source)
    leaked_numbers = sorted(number_unit_facts(candidate) - allowed_numbers)
    if leaked_numbers:
        rendered = "、".join(f"{number}{unit}" for number, unit in leaked_numbers[:10])
        issues.append("出现当前章合同未定义的精确时间/年龄：" + rendered)

    if "系统" in candidate and "系统" not in source:
        system_probe = candidate
        if "契约" in source:
            system_probe = re.sub(r"系统契约(?:印记|纹路|痕迹)?", "契约印记", system_probe)
        if "系统" in system_probe:
            issues.append("当前章合同没有系统，正文不得提前感知、调用或确认系统")
    if "前世" in candidate and "前世" not in source:
        issues.append("当前章合同没有给出前世回忆，正文不得补写前世协助、背叛或遭遇")
    if "激活" in future or "系统" in future:
        latent_markers = ("尚未苏醒", "等待苏醒", "力量复苏", "彻底复苏", "奇特感应", "隐藏着某种", "等待临界点")
        leaked_latent = [marker for marker in latent_markers if marker in candidate and marker not in source]
        if leaked_latent:
            issues.append("提前暗示下一章觉醒/激活：" + "、".join(leaked_latent))

    guarded_groups = ("官方", "猎杀者", "公会", "联盟", "宗门", "财团", "组织", "异能者", "异能")
    leaked_groups = [term for term in guarded_groups if term in candidate and term not in source]
    if leaked_groups:
        issues.append("出现当前章来源未定义的势力/人群：" + "、".join(leaked_groups))

    introduced_people = []
    for match in re.finditer(r"(?:那个人|这个人|对方|其中一人)?(?:名叫|叫做|叫)([一-鿿]{2,4})(?=[，。！!？?\s])", candidate):
        name = match.group(1).strip()
        # “叫一声/叫起来/叫好” are ordinary prose, not introductions.
        # Without this guard the deterministic checker can reject a valid scene
        # before the model auditor ever sees it.
        if (name in ("一声", "起来", "一喊", "一叫", "好", "道", "喊", "着", "我", "你", "他", "她", "什么", "谁", "哪位")
                or any(marker in name for marker in ("了", "着", "回去", "起来", "一声", "大喊", "说道"))):
            continue
        if name and name not in source:
            introduced_people.append(name)
    if introduced_people:
        issues.append("出现当前章来源未命名的新角色：" + "、".join(sorted(set(introduced_people))[:8]))

    named_abilities = []
    ability_patterns = (
        r"(?:某种|一种)?((?:(?!的)[一-鿿]){1,6})类的异能",
        r"(?:某种|一种)((?:(?!的)[一-鿿]){1,6})的异能",
        r"(?:拥有|具备|获得|施展|掌握|激活|觉醒)[^。！？\n]{0,8}?((?:(?!的|异能)[一-鿿]){2,6})异能",
    )
    for pattern in ability_patterns:
        for match in re.finditer(pattern, candidate):
            ability = match.group(1).strip()
            if ability in ("人类", "某种", "一种"):
                continue
            if ability.endswith("人") and "人类异能者" in source:
                continue
            if ability and ability not in source:
                named_abilities.append(ability)
    if named_abilities:
        issues.append("出现当前章来源未定义的具体异能：" + "、".join(sorted(set(named_abilities))[:8]))

    memory_targets = list(dict.fromkeys(target.strip() for target in re.findall(
        r"前世(?:的)?记忆中的([^，。；\n]{2,16})", source) if target.strip()))
    if memory_targets:
        leaked_memories = []
        for sentence in re.split(r"(?<=[。！？!?])", candidate):
            if "前世" in sentence and not any(target in sentence for target in memory_targets):
                leaked_memories.append(sentence.strip())
        if leaked_memories:
            quoted = "；".join(leaked_memories[:2])[:320]
            issues.append("当前章前世记忆只能落在既定锚点“" + "、".join(memory_targets[:4])
                          + "”，不得补写其他前世经历。违规句：" + quoted)

    if "后来的盟友" in source:
        anonymous_history_terms = ("协助", "封锁", "退却路线", "崛起", "手段狠辣", "背叛经过")
        leaked_history = [term for term in anonymous_history_terms
                          if term in candidate and term not in source]
        if leaked_history:
            issues.append("匿名盟友不得补写来源外前世履历：" + "、".join(leaked_history[:8]))

    if "生前账目不清" in source:
        unsupported_biography = [term for term in ("账房先生", "东家", "吊死", "活活", "冤枉")
                                 if term in candidate and term not in source]
        biography_assertion = re.search(
            r"(?:老鬼|他|生前|曾是|原是|当过|作为)[^。！？\n]{0,24}(?:账房先生|东家|吊死|活活|冤枉)",
            candidate,
        )
        if unsupported_biography and biography_assertion:
            quoted = "；".join(sentence.strip() for sentence in re.split(r"(?<=[。！？!?])", candidate)
                              if any(term in sentence for term in unsupported_biography))[:320]
            issues.append("生前账目不清不授权补写完整身世：" + "、".join(unsupported_biography[:8])
                          + ("。违规句：" + quoted if quoted else ""))

    named_places = []
    generic_places = {"医院", "学校", "商场", "印刷厂", "公会", "财团", "大厦"}
    false_place_fragments = (
        "第一场", "一场", "几场", "这场", "那场", "数十名", "五十名", "五十多名",
        "残存的", "可以保留", "利用", "通过", "换取", "植入", "接入", "依附",
        "跟着", "围着", "后面的", "里面", "里", "上", "下", "中", "的",
    )

    def sourced_variant(place_name: str) -> bool:
        if place_name in source:
            return True
        if any(place_name[offset:] in source for offset in range(1, max(1, len(place_name) - 2))):
            return True
        for suffix in ("公会", "财团", "医院", "商场", "大厦", "学校", "印刷厂"):
            if place_name.endswith(suffix):
                prefix = place_name[:-len(suffix)]
                if prefix and re.search(re.escape(prefix) + r"[一-鿿]{0,8}" + re.escape(suffix), source):
                    return True
        return False

    for match in re.finditer(r"[一-鿿]{2,8}(?:印刷厂|医院|公会|财团|大厦|学校|商场)", candidate):
        place = match.group(0)
        place = re.sub(r"^(?:后头也不回地|不回头地|径直|转身|这座|那座|这家|那家|从|在|到|往|去|向|朝着|朝|前往|来到|走进|走向|[他她它我你])+", "", place)
        if place in generic_places:
            continue
        if place.endswith(("公会", "财团")) and any(fragment in place for fragment in false_place_fragments):
            continue
        # A prose connector can be greedily absorbed by the leading Han run, e.g.
        # “那便是城市边缘的废弃医院”.  Keep the actual sourced name authoritative.
        if not sourced_variant(place):
            named_places.append(place)
    if named_places:
        issues.append("出现当前章未定义的命名地点：" + "、".join(sorted(set(named_places))[:8]))

    canon = "\n".join((_read_stage_file(project_dir, "L0_bible.md"),
                         _read_stage_file(project_dir, "L0_5_characters.md")))
    death_details = ("刺穿", "刺进", "利刃", "撕碎", "鬼潮", "凶宅门", "捅入")
    death_context = any(marker in candidate for marker in ("前世", "上一世", "临死", "死亡", "死前", "尸体"))
    if "推给厉鬼" in canon and death_context and any(detail in candidate for detail in death_details):
        if not ("推" in candidate and "厉鬼" in candidate):
            issues.append("前世死亡方式与 L0 冲突：只能写苏清雪将林夜推给厉鬼，不得改成刀刺、鬼潮或关入凶宅")

    if "决定不去见苏清雪" in future:
        refusal_markers = ("不去见", "今晚不行", "不会再去", "让她等", "拒绝苏清雪", "再说吧")
        implicit_refusal = re.search(
            r"(?:绝不|绝对不|不可能|不会|不打算)[^。！？\n]{0,32}(?:苏清雪|这个女人|见她|赴约|过去|浪费)",
            candidate,
        )
        if any(marker in candidate for marker in refusal_markers) or implicit_refusal:
            issues.append("提前执行下一章“决定不去见苏清雪”；本章只能停在来电约见的悬念上")

    # When the current map requires a refusal, a polite delay is not an equivalent
    # outcome: it leaves a future appointment alive and breaks the next chapter's premise.
    if "决定不去见苏清雪" in source:
        refusal_markers = ("不去见", "不再见", "不去赴约", "不再赴约", "不会去", "不打算去", "拒绝赴约")
        delayed_visit = re.search(
            r"(?:晚一点|稍后|等会儿|一会儿)[^。！？\\n]{0,24}(?:过去|赴约|去见)",
            candidate,
        )
        if delayed_visit:
            issues.append("本章要求决定不去见苏清雪，不能把拒约改写成“晚一点/稍后再去”")
        if not any(marker in candidate for marker in refusal_markers):
            issues.append("本章要求明确决定不去见苏清雪，正文未落实拒约结果")
    if "赶往城市边缘的废弃医院" in source:
        hospital_markers = ("赶往城市边缘的废弃医院", "赶往废弃医院", "朝废弃医院", "去废弃医院")
        if not any(marker in candidate for marker in hospital_markers):
            issues.append("本章要求赶往城市边缘的废弃医院，正文未落实该出口")

    if "用阳气规避老鬼一杀规则" in source:
        outcome_markers = ("规避老鬼", "避开老鬼", "躲过老鬼", "一杀规则", "抹杀规则")
        if "阳气" not in candidate or not any(marker in candidate for marker in outcome_markers):
            issues.append("本章必须明确写出：黑狗血提供的阳气已经规避老鬼一杀规则；不能只写物品发热或拿在手里")

    if "打电话" in source:
        phone_actions = ("打电话", "来电", "铃声", "接通", "拨打", "电话响")
        if not any(action in candidate for action in phone_actions):
            issues.append("未落实当前章必须动作“打电话/来电约见”，不能只改成文字消息")
    # A token-limited response can meet the word range while ending mid-sentence.
    # It is never safe to send such a draft into L4, even if the contract audit
    # model focuses only on facts and returns “通过”.
    tail = (candidate or "").rstrip()
    if tail and tail[-1] not in "。！？!?…」』）》】\"'”’":
        issues.append(f"正文疑似在句中截断，末尾为“{tail[-18:]}”；必须补成完整句子，不得新增事实")
    return issues


def gen_chapter_draft(project_dir: str, payload: dict) -> dict:
    """L3 草稿：走「草稿写手」角色卡，吃章节任务 + 人物卡 + 真相档案，按 S0 厚度出草稿。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "draft_writer")
    probs = roster_mod.validate_card(role) if role else ["草稿写手角色卡不存在"]
    if probs:
        return {"ok": False, "error": "草稿写手未通过上岗校验：" + "；".join(probs)}
    ch_num = payload.get("chapter", 0)
    ch_title = payload.get("title", "")
    ch_task = payload.get("task", "")
    if not ch_num or not ch_task:
        return {"ok": False, "error": "缺章节编号或核心任务"}
    chapter_meta = _chapter_by_id(project_dir, int(ch_num))
    ch_pov = (payload.get("pov") or chapter_meta.get("pov") or "").strip()
    beats_block = _chapter_beats_block_reason(project_dir, int(ch_num))
    if beats_block:
        return {"ok": False, "error": beats_block, "blocked_by_beats": True}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec = _load_spec(project_dir)
    l3_min, l3_max = _range_values(spec, "l3_words", 2000, 3000)
    # Leave headroom below the hard ceiling so normal prose does not repeatedly
    # overshoot 1400 and spend another full candidate attempt on compression.
    l3_target = max(l3_min, min(l3_max, l3_min + int((l3_max - l3_min) * 0.65)))
    l3_soft_min = min(l3_target, l3_min + max(50, (l3_max - l3_min) // 4))
    spec_ctx = _spec_context(project_dir, f"L3第{ch_num}章")
    ctx = truth_mod.as_context(project_dir)
    fact_lock = _chapter_fact_lock(project_dir, int(ch_num), characters, "L3草稿")
    beats_ctx = _beats_for_chapter(project_dir, int(ch_num))
    user = (ctx + "\n\n" if ctx else "") + \
           f"""{spec_ctx}

【L0.5 人物角色卡】
{characters}

【L2.7 本章场景节拍 · 硬骨架】
{beats_ctx}

{fact_lock}

第 {ch_num} 章「{ch_title}」
本章 POV：{ch_pov or "按 L2/L2.7"}
核心任务：{ch_task}

请写 {l3_min}-{l3_max} 字 L3 草稿，目标约 {l3_target} 字，不要早于 {l3_soft_min} 字收尾，硬上限 {l3_max} 字，落场景与节拍。
要求：
1. 必须按 L2.7 本章场景节拍顺序写，不得漏 beat、乱序、改 POV 或提前写后续章任务。
2. 必须严格执行「章节事实锁」，尤其是人物姓名/身份/关系、POV、上一章出口、下一章入口。
3. 草稿可以朴素，但事件因果必须清楚，不能为了凑字新增会污染后文的设定。
4. 若需要补桥，只补一两处可被后文承接的小物证/小动作/小对话。
5. 频道、题材和调性不得偏离 S0。
6. 只输出完整正文，不要解释，不要代码围栏。
7. 当前章 L2/L2.7 没有给出的精确日期、时刻、年龄、经历时长、组织/势力和系统状态一律不得自补。
8. 必须真实执行本章的关键动作；“打电话/来电约见”不能改成未读消息，其他动作也不能用相似事件替代。
9. 如果下一章地图负责“决定/选择/前往”，本章只能停在悬念上，不得在行动、对话或内心独白中提前做出该决定。
10. 每个 L2/L2.7 关键结果都要在正文中明确落句。若本章要求“用阳气规避老鬼一杀规则”，必须写清黑狗血的阳气已经产生了规避/避开该规则的结果，不能只写刀发热、物品在手或准备行动。
11. 若核心任务描述了非 POV 人物的行动，不能切到该人物独处现场或内心视角；必须通过 POV 人物可掌握的情报、账册、回报、推断或可观察痕迹来完成同一事实。
"""
    cfg = _load_config()
    audit_role = roster_mod.get_role(project_dir, "structure_auditor") or role
    audit_model_ref = (_role_model_ref(cfg, "structure_auditor")
                       or _role_model_ref(cfg, "draft_writer"))
    calls: list[dict] = []
    retry_issues: list[str] = []
    last_check = {"ok": False, "count": 0, "min": l3_min, "max": l3_max, "stage": "L3"}
    # Chinese prose often consumes close to one token per effective character.
    # A 1200-token cap can therefore cut a 1000-1400-character draft mid-sentence
    # even when the local word counter reports it inside the range. Leave room for
    # a complete ending; the hard word-range check still rejects overlong drafts.
    candidate_max_tokens = max(1800, int(l3_target * 1.45))
    min_candidate_tokens = max(800, int(l3_min * 0.6))
    max_candidate_tokens = max(1800, int(l3_max * 1.1))
    last_candidate = ""
    retry_candidate = ""
    retry_word_mode = ""
    max_candidate_attempts = 4
    configured_draft_ref = payload.get("model", "") or _role_model_ref(cfg, "draft_writer")
    deepseek_flash_primary = "deepseek-v4-flash" in configured_draft_ref.lower()

    if payload.get("reuse_rejected", True):
        rejected_dir = os.path.join(project_dir, "ops", "rejected_l3")
        prefix = f"ch{int(ch_num):04d}_"
        try:
            rejected_paths = [os.path.join(rejected_dir, name) for name in os.listdir(rejected_dir)
                              if name.startswith(prefix) and name.endswith(".md")]
            rejected_path = max(rejected_paths, key=os.path.getmtime) if rejected_paths else ""
            source_paths = [os.path.join(project_dir, name) for name in (
                "L0_bible.md", "L0_5_characters.md", "L2_outline.md", "L2_7_beats.md", "gate.json")]
            source_mtime = max((os.path.getmtime(path) for path in source_paths if os.path.exists(path)), default=0)
            if rejected_path and os.path.getmtime(rejected_path) >= source_mtime:
                with open(rejected_path, "r", encoding="utf-8") as handle:
                    recovered_text = handle.read()
                recovered_text, _ = _l3_safe_dequantize_time(
                    _l3_contract_source(ch_task, beats_ctx), recovered_text
                )
                recovered_check = _word_count_check(project_dir, recovered_text, "L3")
                recovered_issues = _artifact_pollution_issues(
                    recovered_text, f"第 {ch_num} 章 L3 恢复候选", report=False)
                recovered_issues.extend(_l3_local_contract_issues(
                    project_dir, int(ch_num), ch_task, fact_lock, beats_ctx, recovered_text))
                recovered_word_ok = bool(recovered_check.get("ok")) or _l3_generation_soft_upper_ok(recovered_check)
                if recovered_word_ok and not recovered_issues:
                    recovery_audit = _run_role(
                        project_dir, audit_role,
                        _l3_contract_audit_prompt(
                            project_dir, int(ch_num), ch_task, bible, characters, beats_ctx, recovered_text),
                        f"L3_CONTRACT_ch{ch_num}", model_override=audit_model_ref, max_tokens=900,
                    )
                    calls.append(recovery_audit)
                    audit_data = _json_object_from_text(recovery_audit.get("text") or "") if recovery_audit.get("ok") else {}
                    audit_issues = audit_data.get("issues") or []
                    if isinstance(audit_issues, str):
                        audit_issues = [audit_issues]
                    audit_issues = [str(item).strip() for item in audit_issues if str(item).strip()]
                    if audit_data.get("verdict") == "通过" and not audit_issues:
                        recovered = dict(recovery_audit)
                        recovered.update({
                            "ok": True,
                            "text": recovered_text,
                            "stage": f"L3_ch{ch_num}",
                            "role": "draft_writer",
                            "recovered_rejected_candidate": os.path.relpath(rejected_path, project_dir),
                            "contract_audit_verdict": "通过",
                            "contract_audit_issues": [],
                        })
                        if not recovered_check.get("ok"):
                            recovered["word_count_soft_override"] = True
                        _attach_word_count(recovered, recovered_check)
                        return recovered
                    if audit_data.get("verdict") == "打回" and audit_issues:
                        retry_issues = audit_issues[:8]
                        retry_candidate = recovered_text
                        retry_word_mode = "定点修复"
                        last_check = recovered_check
                elif recovered_issues:
                    # A saved candidate can fail a newly added deterministic rule.
                    # Preserve its valid scene work and repair only the flagged lines.
                    retry_issues = recovered_issues[:8]
                    retry_candidate = recovered_text
                    last_check = recovered_check
                    if _l3_tail_repairable_issues(recovered_issues, recovered_check):
                        retry_word_mode = "尾段补全"
                    else:
                        retry_word_mode = (
                            "压缩" if int(recovered_check.get("count") or 0) > int(recovered_check.get("max") or 0)
                            else "定点修复"
                        )
        except (FileNotFoundError, OSError, UnicodeError):
            pass

    for attempt in range(max_candidate_attempts):
        prompt = user
        if retry_candidate and retry_word_mode == "尾段补全":
            tail_count = int(last_check.get("count") or _effective_word_count(retry_candidate))
            tail_low = max(80, min(180, l3_min - tail_count + 40))
            tail_high = max(tail_low + 40, min(220, tail_low + 120))
            prompt += f"""

【上一候选稿尾段补全】
上一候选稿只有尾句截断/略低于字数下限的问题。禁止整章推倒重写，保留前文所有正确场景和顺序。
只从最后一句继续补完，补 {tail_low}-{tail_high} 有效字即可。
不得新增日期、时刻、年龄、前世时长、地点、组织、系统/异能状态、死亡方式或下一章决定。
补完后必须在完整句号、问号或感叹号处收束，完整正文必须在 {l3_min}-{l3_max} 字。

【候选正文】
{retry_candidate}

只输出补全后的完整正文。
"""
        elif retry_candidate and retry_word_mode == "定点修复":
            prompt += f"""

【上一候选稿定点修复】
禁止整章推倒重写。保留原文中正确的场景、动作、气氛和先后顺序，只删除或改写下列违约句。
每修一项就回到 L2/L2.7 已给事实，不得用另一个新日期、新地点、新能力、新前世历史或新决定替换。
若“必须修复”中给出“违规句”，必须删除或重写整句，且不得用同义改写保留该句的未授权事实。
若“必须修复”只有一条正文原句、没有解释原因，优先按 POV/来源越界处理：删除该直接镜头，改成“{ch_pov or "本章 POV"}”可掌握的情报、账册、回报、推断或痕迹。
修订后完整正文必须在 {l3_min}-{l3_max} 有效字，目标 {l3_target} 字。

【必须修复】
{chr(10).join(f'- {item}' for item in retry_issues[:8])}

【待修候选正文】
{retry_candidate}

只输出定点修复后的完整正文。
"""
        elif retry_candidate and retry_word_mode:
            prompt += f"""

【已通过事实合同的短稿，只做{retry_word_mode}】
下面正文的事实、先后顺序和结尾悬念都必须保留。请输出修订后的完整正文，有效字数目标 {l3_target} 字，必须在 {l3_min}-{l3_max} 字。
只能在已有场景中补感官、走位、当下情绪、检查身体的小动作和电话当下反应。
不得新增日期、时刻、年龄、前世时长、地点、组织、系统/异能状态、死亡方式或下一章决定。
若本次任务是“压缩”，只删除重复描写和不改变事实的环境句；不要补写新事件。
必须在完整的句号、问号或感叹号处收束，绝对不能在半句话、引号或冒号后停止。

【短稿】
{retry_candidate}
"""
        elif retry_issues:
            prompt += "\n\n【上一候选已拒绝，必须从头重写】\n" + "\n".join(
                f"- {item}" for item in retry_issues[:8])
            prompt += "\n只输出修正后的完整正文，不要解释。"
        candidate_model_ref = payload.get("model", "")
        if not candidate_model_ref and deepseek_flash_primary and attempt >= 2:
            candidate_model_ref = audit_model_ref
        result = _run_role(
            project_dir, role, prompt, f"L3_ch{ch_num}",
            model_override=candidate_model_ref, max_tokens=candidate_max_tokens,
        )
        calls.append(result)
        if not result.get("ok"):
            return _aggregate_role_calls(result, calls)

        candidate = result.get("text", "") or ""
        candidate, softened_time_facts = _l3_safe_dequantize_time(
            _l3_contract_source(ch_task, beats_ctx), candidate
        )
        if softened_time_facts:
            result["contract_safe_rewrites"] = softened_time_facts
            result["text"] = candidate
        last_candidate = candidate
        issues = _artifact_pollution_issues(candidate, f"第 {ch_num} 章 L3 正文", report=False)
        issues.extend(_l3_local_contract_issues(
            project_dir, int(ch_num), ch_task, fact_lock, beats_ctx, candidate))
        last_check = _word_count_check(project_dir, candidate, "L3")
        word_issue = ""
        if not last_check.get("ok") and not _l3_generation_soft_upper_ok(last_check):
            word_issue = _word_count_error(int(ch_num), "L3 草稿", last_check)
            issues.append(word_issue)
            current_count = max(1, int(last_check.get("count") or 0))
            adjusted = int(candidate_max_tokens * l3_target / current_count)
            candidate_max_tokens = max(min_candidate_tokens, min(max_candidate_tokens, adjusted))
            if int(last_check.get("count") or 0) > l3_max:
                # Compression retries need a hard token ceiling; otherwise the
                # provider can keep returning a polished but still overlong draft.
                candidate_max_tokens = min(candidate_max_tokens, max(1500, int(l3_target * 1.2)))

        if _l3_tail_repairable_issues(issues, last_check):
            tail_result = _run_role(
                project_dir, role,
                f"""{spec_ctx}

第 {ch_num} 章「{ch_title}」尾段修复。
下面候选正文已经基本合格，但最后一句被截断且略低于 S0 下限。
你只能输出需要追加到正文末尾的续写片段，不得重复候选正文，不得解释。

续写要求：
1. 从候选正文最后一个字之后直接接上，补完最后一句。
2. 追加 80-180 有效字，把本章已授权事实收束完整。
3. 不得新增日期、时刻、年龄、前世时长、地点、组织、系统/异能状态、死亡方式或下一章决定。
4. 必须以完整句号、问号或感叹号结束。

【本章硬来源】
核心任务：{ch_task}

【L2.7】
{beats_ctx}

【候选正文尾部】
{candidate[-900:]}

只输出追加片段。""",
                f"L3_TAIL_REPAIR_ch{ch_num}",
                model_override=candidate_model_ref or configured_draft_ref,
                max_tokens=700,
            )
            calls.append(tail_result)
            if tail_result.get("ok"):
                repaired = _l3_join_tail_suffix(candidate, tail_result.get("text") or "")
                if repaired:
                    repaired, softened_time_facts = _l3_safe_dequantize_time(
                        _l3_contract_source(ch_task, beats_ctx), repaired
                    )
                    repaired_check = _word_count_check(project_dir, repaired, "L3")
                    repaired_issues = _artifact_pollution_issues(
                        repaired, f"第 {ch_num} 章 L3 尾段修复正文", report=False)
                    repaired_issues.extend(_l3_local_contract_issues(
                        project_dir, int(ch_num), ch_task, fact_lock, beats_ctx, repaired))
                    if not repaired_check.get("ok") and not _l3_generation_soft_upper_ok(repaired_check):
                        repaired_issues.append(_word_count_error(int(ch_num), "L3 草稿", repaired_check))
                    if not repaired_issues:
                        candidate = repaired
                        last_candidate = repaired
                        result["text"] = repaired
                        result["tail_repair_used"] = True
                        if softened_time_facts:
                            result["contract_safe_rewrites"] = (
                                (result.get("contract_safe_rewrites") or []) + softened_time_facts
                            )
                        issues = []
                        last_check = repaired_check

        if not issues:
            audit_failure = "L3 合同审查未返回有效 JSON 裁决"
            for audit_attempt in range(2):
                audit_prompt = _l3_contract_audit_prompt(
                    project_dir, int(ch_num), ch_task, bible, characters, beats_ctx, candidate)
                if audit_attempt:
                    audit_prompt += (
                        "\n\n上一次审查输出无法解析。这次只输出单行 JSON；"
                        "不得复述任务，不得照抄示例占位文字。")
                audit = _run_role(
                    project_dir, audit_role, audit_prompt,
                    f"L3_CONTRACT_ch{ch_num}", model_override=audit_model_ref, max_tokens=900,
                )
                calls.append(audit)
                if not audit.get("ok"):
                    audit_failure = "L3 合同审查调用失败：" + (audit.get("error") or "未知错误")
                    continue

                audit_data = _json_object_from_text(audit.get("text") or "")
                raw_issues = audit_data.get("issues") or []
                if isinstance(raw_issues, str):
                    raw_issues = [raw_issues]
                audit_issues = [str(item).strip() for item in raw_issues if str(item).strip()]
                verdict = str(audit_data.get("verdict") or "").strip()
                placeholder = any(
                    ("候选" in item and "硬来源" in item and "原句" in item)
                    for item in audit_issues
                )
                if verdict == "通过" and not audit_issues:
                    result["contract_audit_verdict"] = "通过"
                    result["contract_audit_issues"] = []
                    if not last_check.get("ok") and _l3_generation_soft_upper_ok(last_check):
                        result["word_count_soft_override"] = True
                    _attach_word_count(result, last_check)
                    return _aggregate_role_calls(result, calls)
                if verdict == "打回" and audit_issues and not placeholder:
                    issues.extend(audit_issues[:8])
                    break
            if not issues:
                issues.append(audit_failure)

        retry_issues = issues or ["L3 候选未通过合同闸"]
        if issues:
            retry_candidate = candidate
            if _l3_tail_repairable_issues(issues, last_check):
                retry_word_mode = "尾段补全"
            elif word_issue and len(issues) == 1:
                retry_word_mode = "扩写" if int(last_check.get("count") or 0) < l3_min else "压缩"
            else:
                retry_word_mode = "定点修复"
        else:
            retry_candidate = ""
            retry_word_mode = ""
        if attempt < max_candidate_attempts - 1:
            continue

    failed = {
        "ok": False,
        "error": f"第 {ch_num} 章 L3 连续 {max_candidate_attempts} 次未通过合同闸：" + "；".join(retry_issues[:8]),
        "stage": f"L3_ch{ch_num}",
        "blocked_by_contract": True,
        "contract_audit_verdict": "打回",
        "contract_audit_issues": retry_issues[:8],
    }
    if last_candidate:
        try:
            rejected_dir = os.path.join(project_dir, "ops", "rejected_l3")
            os.makedirs(rejected_dir, exist_ok=True)
            rejected_name = f"ch{int(ch_num):04d}_{time.strftime('%Y%m%d_%H%M%S')}.md"
            with open(os.path.join(rejected_dir, rejected_name), "w", encoding="utf-8") as handle:
                handle.write(last_candidate)
            failed["rejected_candidate"] = os.path.join("ops", "rejected_l3", rejected_name)
        except Exception:
            pass
    _attach_word_count(failed, last_check)
    return _aggregate_role_calls(failed, calls)


def gen_chapter_expanded(project_dir: str, payload: dict) -> dict:
    """L4 扩容：走「扩容写手」角色卡，吃 L3 草稿 + 人物卡 + 真相档案，按 S0 厚度扩写。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "expand_writer")
    probs = roster_mod.validate_card(role) if role else ["扩容写手角色卡不存在"]
    if probs:
        return {"ok": False, "error": "扩容写手未通过上岗校验：" + "；".join(probs)}
    ch_num = payload.get("chapter", 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    beats_block = _chapter_beats_block_reason(project_dir, int(ch_num))
    if beats_block:
        return {"ok": False, "error": beats_block, "blocked_by_beats": True}
    draft = payload.get("draft") or _read_stage_file(project_dir, f"L3_ch{ch_num}.md")
    if not draft.strip():
        return {"ok": False, "error": f"第 {ch_num} 章还没有 L3 草稿"}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec = _load_spec(project_dir)
    l4_min, l4_max = _range_values(spec, "l4_words", 8000, 10000)
    spec_ctx = _spec_context(project_dir, f"L4第{ch_num}章")
    ctx = truth_mod.as_context(project_dir)
    fact_lock = _chapter_fact_lock(project_dir, int(ch_num), characters, "L4扩容")
    beats_ctx = _beats_for_chapter(project_dir, int(ch_num))
    user = (ctx + "\n\n" if ctx else "") + \
           f"""{spec_ctx}

【L0.5 人物角色卡】
{characters}

【L2.7 本章场景节拍 · 扩容骨架】
{beats_ctx}

{fact_lock}

【L3 草稿】
{draft}

请按五个维度（对话/感官/内心/节奏/配角）扩容到 {l4_min}-{l4_max} 字。
要求：
1. 必须覆盖 L2.7 本章每个 beat；可以扩写细节，但不能漏 beat、乱序或改变 beat 的因果功能。
2. 必须严格执行「章节事实锁」，不能在扩容时改名、换身份、换 POV、挪动章节任务或提前写后续高潮。
3. 如果 L3 草稿已有姓名/身份/时间线/POV/英文词等明显错误，扩容时直接按事实锁纠正，不要保留错误。
4. 扩容只能加深当前章任务：增加场景细节、动作因果、对话压力、心理变化、环境和配角反应。
5. 不新增大型设定、隐藏亲缘、血统、神器规则或机构线；必要过渡只用小物证/小动作/小对话。
6. 输出完整章节正文，不要解释，不要代码围栏。
"""
    stage = f"L4_ch{ch_num}"
    target_words = min(l4_max, max(l4_min, int(l4_min + (l4_max - l4_min) * 0.35)))
    calls: list[dict] = []
    last_candidate = ""
    last_check: dict = {}
    repair_note = ""
    repair_mode = ""
    max_candidate_attempts = 3
    for attempt in range(max_candidate_attempts):
        attempt_user = repair_note if repair_mode == "supplement" else (user + repair_note)
        r = _run_role(project_dir, role, attempt_user, stage, model_override=payload.get("model", ""),
                      max_tokens=max(12000, int(l4_max * 1.45)))
        calls.append(r)
        if not r.get("ok"):
            return _aggregate_role_calls(r, calls)
        candidate = r.get("text", "")
        if repair_mode == "supplement":
            candidate = _merge_l4_supplement(last_candidate, candidate)
            r["text"] = candidate
            r["l4_supplement_repair"] = True
        pollution = _artifact_pollution_issues(candidate, f"第 {ch_num} 章 L4 正文", report=False)
        if pollution:
            failed = {
                "ok": False,
                "error": "L4 扩容稿疑似污染，已拒绝落盘：" + "；".join(pollution[:5]),
                "stage": stage,
                "blocked_by_artifact_pollution": True,
            }
            return _aggregate_role_calls(failed, calls)
        wc = _word_count_check(project_dir, candidate, "L4")
        _attach_word_count(r, wc)
        if wc.get("ok"):
            if attempt:
                r["word_count_repair_attempts"] = attempt
            return _aggregate_role_calls(r, calls)

        last_candidate = candidate
        last_check = wc
        current_count = int(wc.get("count") or 0)
        if attempt >= max_candidate_attempts - 1:
            break
        if current_count < l4_min:
            gap = max(0, l4_min - current_count)
            supplement_min = min(1600, max(700, gap + 300))
            supplement_max = min(2200, max(supplement_min + 250, gap + 900))
            repair_mode = "supplement"
            repair_note = f"""

【L4 字数返修】
上一版已有 {current_count} 字，低于 S0 规定的 {l4_min}-{l4_max} 字。你只输出新增补写段落，不要重写全文，不要输出解释，不要代码围栏。
补写目标：{supplement_min}-{supplement_max} 字。补写段落会被程序插入到上一版结尾段之前，所以不要另写新结局，也不要重复上一版已有句子。
补足方向：从 L2.7 beat 中挑还显得薄的环节，补动作因果、场景阻力、对话交锋、感官压力、主角内心转折、配角反应和段落过渡。不得新增大型设定、隐藏亲缘、神器规则、机构线或后续章高潮。

【L2.7 本章场景节拍】
{beats_ctx}

【上一版短稿】
{last_candidate}
"""
        else:
            repair_mode = "rewrite"
            repair_note = f"""

【L4 字数返修】
上一版 {current_count} 字，超过 S0 规定的 {l4_min}-{l4_max} 字。请压缩为完整 L4 正文，目标约 {target_words} 字。
保留所有 L2.7 beat、关键动作、对话结果和事实锁；删去重复心理、重复环境描写和不改变因果的铺陈。不要改变章节结局。

【上一版长稿】
{last_candidate}
"""

    failed = {
        "ok": False,
        "error": _word_count_error(ch_num, "L4 扩容稿", last_check),
        "stage": stage,
        "blocked_by_spec": True,
        "word_count": last_check.get("count"),
        "word_range": {"min": last_check.get("min"), "max": last_check.get("max")},
        "word_count_repair_attempts": max(0, len(calls) - 1),
    }
    if last_candidate:
        try:
            rejected_dir = os.path.join(project_dir, "ops", "rejected_l4")
            os.makedirs(rejected_dir, exist_ok=True)
            rejected_name = f"ch{int(ch_num):04d}_{time.strftime('%Y%m%d_%H%M%S')}.md"
            with open(os.path.join(rejected_dir, rejected_name), "w", encoding="utf-8") as handle:
                handle.write(last_candidate)
            failed["rejected_candidate"] = os.path.join("ops", "rejected_l4", rejected_name)
        except Exception:
            pass
    _attach_word_count(failed, last_check)
    return _aggregate_role_calls(failed, calls)


def _chapter_file_candidates(ch_num: int) -> list[str]:
    return [f"L5_ch{ch_num}.md", f"L4_ch{ch_num}.md", f"L3_ch{ch_num}.md"]


def _read_best_chapter(project_dir: str, ch_num: int) -> tuple[str, str]:
    for fname in _chapter_file_candidates(ch_num):
        text = _read_stage_file(project_dir, fname)
        if text.strip():
            return text, fname
    return "", ""


def _previous_chapter_duplicate_issues(project_dir: str, ch_num: int, chapter_text: str) -> list[str]:
    """Catch copied prose at a chapter boundary before an LLM can overlook it.

    L5's neighboring context is deliberately clipped for long books. A copied block can
    fall between its head/tail excerpts, so compare the complete current chapter against
    the complete preceding accepted chapter locally. A 160-character contiguous match is
    far beyond a recurring catchphrase and is treated as a production-blocking duplicate.
    """
    if ch_num <= 1 or not (chapter_text or "").strip():
        return []
    previous_text, previous_name = _read_best_chapter(project_dir, ch_num - 1)
    if not previous_text.strip():
        return []
    previous = re.sub(r"\s+", "", previous_text)
    current = re.sub(r"\s+", "", chapter_text)
    if len(previous) < 160 or len(current) < 160:
        return []
    matches = difflib.SequenceMatcher(None, previous, current, autojunk=False).get_matching_blocks()
    best = max(matches, key=lambda item: item.size, default=None)
    if not best or best.size < 160:
        return []
    excerpt = current[best.b:best.b + min(best.size, 72)].strip()
    suffix = "…" if best.size > len(excerpt) else ""
    return [
        f"与上一章 {previous_name or f'第{ch_num - 1}章'} 存在连续重复正文约{best.size}字：{excerpt}{suffix}"
    ]


def _remove_previous_chapter_duplicate_blocks(project_dir: str, ch_num: int,
                                              chapter_text: str) -> tuple[str, int]:
    """Remove copied neighboring prose while preserving the chapter's unique body.

    Models occasionally reproduce several preceding-chapter paragraphs even after a
    targeted L5 report. Remove only deterministic contiguous matches, expand the cut to
    paragraph boundaries, and include a short preceding dialogue cue when it would
    otherwise be left dangling. Large/ambiguous removals are left for manual review.
    """
    if ch_num <= 1 or not (chapter_text or "").strip():
        return chapter_text, 0
    previous_text, _ = _read_best_chapter(project_dir, ch_num - 1)
    if not previous_text.strip():
        return chapter_text, 0

    def compact_with_positions(text: str) -> tuple[str, list[int]]:
        chars: list[str] = []
        positions: list[int] = []
        for idx, char in enumerate(text):
            if not char.isspace():
                chars.append(char)
                positions.append(idx)
        return "".join(chars), positions

    previous = re.sub(r"\s+", "", previous_text)
    current = chapter_text
    original_size = max(1, len(current))
    removed_total = 0
    for _ in range(3):
        compact, positions = compact_with_positions(current)
        if len(previous) < 160 or len(compact) < 160:
            break
        matches = difflib.SequenceMatcher(None, previous, compact, autojunk=False).get_matching_blocks()
        best = max(matches, key=lambda item: item.size, default=None)
        if not best or best.size < 160:
            break

        start = positions[best.b]
        end = positions[best.b + best.size - 1] + 1
        paragraph_start = current.rfind("\n\n", 0, start)
        start = 0 if paragraph_start < 0 else paragraph_start + 2
        paragraph_end = current.find("\n\n", end)
        end = len(current) if paragraph_end < 0 else paragraph_end + 2

        # Do not leave a short dialogue prompt orphaned immediately before the cut.
        previous_end = max(0, start - 2)
        previous_start_marker = current.rfind("\n\n", 0, previous_end)
        previous_start = 0 if previous_start_marker < 0 else previous_start_marker + 2
        previous_paragraph = current[previous_start:previous_end].strip()
        if (previous_paragraph and len(previous_paragraph) <= 120
                and any(mark in previous_paragraph for mark in ("“", "”", "\"", "："))):
            start = previous_start

        cut_size = end - start
        if cut_size <= 0 or removed_total + cut_size > int(original_size * 0.4):
            break
        current = (current[:start].rstrip() + "\n\n" + current[end:].lstrip()).strip()
        current = re.sub(r"\n{3,}", "\n\n", current)
        removed_total += cut_size
    return current, removed_total


def _discard_l5_acceptance(project_dir: str, ch_num: int) -> str:
    """A failed re-review must not leave a stale accepted L5 file for downstream reads."""
    artifact = f"L5_ch{ch_num}.md"
    try:
        path = os.path.join(project_dir, artifact)
        if os.path.isfile(path):
            os.remove(path)
            return artifact
    except Exception:
        pass
    return ""


def _read_accepted_chapter(project_dir: str, ch_num: int) -> tuple[str, str]:
    """Read the latest accepted layer for cross-chapter context.

    Failed L5 candidates are useful for the focus chapter's next fix pass, but they should
    not become neighboring-chapter facts during L5/L6 audits.
    """
    chapters = _load_chapter_queue(project_dir)
    ch = next((item for item in chapters if int(item.get("id") or 0) == ch_num), None)
    if ch:
        for stage in _chapter_truth_stage_order(ch, include_candidates=False):
            text, fname = _stage_file_text(project_dir, ch, stage)
            if text.strip():
                return text, fname
    return _read_best_chapter(project_dir, ch_num)


def _load_chapter_queue(project_dir: str) -> list:
    try:
        with open(os.path.join(project_dir, "chapters.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _has_l3_file(project_dir: str, ch: dict) -> bool:
    cid = ch.get("id")
    names = []
    if ch.get("l3Path"):
        names.append(ch.get("l3Path"))
    if cid:
        names.append(f"L3_ch{cid}.md")
    return any(_read_stage_file(project_dir, name).strip() for name in names if name)


def _l3_completion_block_reason(project_dir: str) -> str:
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return "找不到 chapters.json：L5 质量闸无法确认全书 L3 是否完成，请先从大纲初始化章节队列。"
    missing = [str(ch.get("id", "?")) for ch in chapters if not _has_l3_file(project_dir, ch)]
    if missing:
        shown = "、".join(missing[:20])
        suffix = "…" if len(missing) > 20 else ""
        return f"L5 质量闸要求全书 L3 草稿先完成；当前缺第 {shown}{suffix} 章 L3。"
    return ""


def _stage_file_text(project_dir: str, ch: dict, stage: str) -> tuple[str, str]:
    cid = ch.get("id")
    key = f"{stage.lower()}Path"
    names = []
    if ch.get(key):
        names.append(ch.get(key))
    if cid:
        names.append(f"{stage}_ch{cid}.md")
    for name in names:
        text = _read_stage_file(project_dir, name)
        if text.strip():
            return text, name
    return "", ""


def _stage_completion_block_reason(project_dir: str, stage: str, label: str) -> str:
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return f"找不到 chapters.json：{label} 无法确认全书 {stage} 是否完成。"
    missing = [str(ch.get("id", "?")) for ch in chapters if not _stage_file_text(project_dir, ch, stage)[0].strip()]
    if missing:
        shown = "、".join(missing[:20])
        suffix = "…" if len(missing) > 20 else ""
        return f"{label} 要求全书 {stage} 先完成；当前缺第 {shown}{suffix} 章 {stage}。"
    return ""


def _clip_text(text: str, limit: int) -> str:
    txt = " ".join((text or "").split())
    if len(txt) <= limit:
        return txt
    half = max(40, limit // 2)
    return txt[:half] + " …… " + txt[-half:]


def _full_book_l3_context(project_dir: str, focus_ch: int) -> str:
    """给 L5 的全书 L3 压缩索引。长篇只展开焦点邻域和里程碑章，避免上下文爆炸。"""
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return "【全书 L3 索引】\n未找到 chapters.json。"
    total = len(chapters)
    lines = [
        "【全书 L3 索引】",
        f"全书共 {total} 章。L5 审查必须参考全书 L3 的人物弧线、伏笔、时间线和节奏承诺。"
    ]
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        title = ch.get("title") or ""
        pov = ch.get("pov") or ""
        task = _clip_text(ch.get("task") or "", 180)
        l3_name = ch.get("l3Path") or (f"L3_ch{cid}.md" if cid else "")
        l3_text = _read_stage_file(project_dir, l3_name) if l3_name else ""
        should_expand = total <= 60 or abs(cid - focus_ch) <= 4 or cid in (1, total) or (cid and cid % 10 == 0)
        if should_expand and l3_text.strip():
            brief_limit = 260 if abs(cid - focus_ch) <= 4 else 140
            lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 任务:{task} L3摘要:{_clip_text(l3_text, brief_limit)}")
        else:
            state = "有L3" if l3_text.strip() else "缺L3"
            lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 任务:{task} [{state}]")
    text = "\n".join(lines)
    if len(text) > 26000:
        return text[:13000] + "\n...\n【全书 L3 索引后段】\n" + text[-12000:]
    return text


# ---- truth.json 真相档案：事实沉淀 + 冲突待审 ----

def _truth_archivist_role() -> dict:
    return {
        "id": "truth_archivist",
        "name": "真相档案官",
        "model": "default",
        "system": (
            "你是长篇小说的真相档案官。只抽取稳定事实、时间锚点、人物状态和冲突待审。"
            "不得改写正文，不得编造未出现事实。输出必须是合法 JSON 对象，不能有 Markdown 代码围栏或解释。"
        ),
    }


def _json_object_from_text(text: str) -> dict:
    txt = _clean_model_markdown(text or "")
    try:
        data = json.loads(txt)
        return data if isinstance(data, dict) else {}
    except Exception:
        pass
    start = txt.find("{")
    end = txt.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(txt[start:end + 1])
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def _truth_delta_prompt(project_dir: str, source: str, mode: str) -> str:
    spec_ctx = _spec_context(project_dir, f"真相档案·{mode}")
    base_chars = _character_context(_read_characters(project_dir), _read_live_characters(project_dir))
    return f"""{spec_ctx}

请维护 truth.json 的增量档案。你只能抽取事实和冲突，不写评论，不改正文。

输出必须是严格 JSON：
{{
  "facts": [
    {{"category": "character|character_state|world|seed|timeline|style|other", "key": "稳定键名", "value": "事实陈述", "source": "{mode}", "chapters": [1]}}
  ],
  "conflicts": [
    {{"category": "character|timeline|world|other", "key": "冲突键名", "value": "冲突说明", "severity": "P0|P1|P2", "source": "{mode}", "chapters": [1], "evidence": "短证据"}}
  ],
  "chapters": {{
    "1": {{"title": "章名", "pov": "视角", "time_anchor": "时间锚", "location": "地点", "exit_state": "本章出口状态"}}
  }}
}}

规则：
1. L0、L0.5、L2 和现有真相档案优先级高于章节草稿；若章节与上游冲突，写入 conflicts，不要把冲突当成新事实。
2. facts 只记录后续章节会依赖的硬事实：姓名/别名、身份、关系、承诺、伤病、物品归属、地点、时间先后、伏笔状态、章节出口。
3. conflicts 必须可执行：指出哪个事实和哪个文本冲突，严重度 P0=会污染后续，P1=需要返工确认，P2=可人工备注。
4. 不要记录泛泛文风评价，不要把同义改写反复写成多条事实。
5. 全部字段用中文短句；只输出 JSON。

【现有真相档案】
{truth_mod.as_context(project_dir) or "无"}

【L0 圣经】
{_clip_text(_read_stage_file(project_dir, "L0_bible.md"), 7000)}

【L0.5/L0.6 人物档案】
{_clip_text(base_chars or "无", 9000)}

【L2 大纲】
{_clip_text(_read_stage_file(project_dir, "L2_outline.md"), 10000)}

【本轮来源 · {mode}】
{source}
"""


def _truth_stats(truth: dict) -> dict:
    facts = truth.get("facts", []) if isinstance(truth, dict) else []
    conflicts = truth.get("conflicts", []) if isinstance(truth, dict) else []
    cats = {}
    for fact in facts:
        cat = fact.get("category") or "other"
        cats[cat] = cats.get(cat, 0) + 1
    unresolved = len([c for c in conflicts if c.get("status", "open") not in ("resolved", "closed", "ignored")])
    return {"facts": len(facts), "categories": cats, "conflicts": len(conflicts), "unresolved_conflicts": unresolved}


def state_get(project_dir: str, payload: dict) -> dict:
    """Return split state files plus the unified context consumed by prompts."""
    truth = truth_mod.load_truth(project_dir)
    return {
        "ok": True,
        "truth": truth,
        "world": story_state_mod.load_world(project_dir),
        "foreshadowing": story_state_mod.load_foreshadowing(project_dir),
        "state_stats": story_state_mod.stats(project_dir, truth=truth),
        "text": truth_mod.as_context(project_dir),
        "stage": "STATE_GET",
    }


def state_split_from_truth(project_dir: str, payload: dict) -> dict:
    """Initialize world/foreshadowing from S0/L0/L2.5 and legacy truth facts."""
    if not project_dir:
        return {"ok": False, "error": "project_dir 为空，无法初始化状态拆分。"}
    truth = truth_mod.load_truth(project_dir)
    try:
        result = story_state_mod.initialize_from_project(
            project_dir,
            truth=truth,
            overwrite=bool(payload.get("overwrite", False)),
        )
    except Exception as e:
        return {"ok": False, "error": f"world/foreshadowing 初始化失败，已阻断：{e}"}
    return {
        "ok": True,
        "text": truth_mod.as_context(project_dir),
        "truth": truth,
        "world": result.get("world") or story_state_mod.load_world(project_dir),
        "foreshadowing": result.get("foreshadowing") or story_state_mod.load_foreshadowing(project_dir),
        "state_stats": result.get("state_stats") or story_state_mod.stats(project_dir, truth=truth),
        "added": result.get("added", {}),
        "stage": "STATE_SPLIT",
    }


def _write_truth_raw_failure(project_dir: str, label: str, text: str) -> str:
    safe = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", label)[:80] or "truth_raw"
    outdir = os.path.join(project_dir, "ops", "truth_raw")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, f"{_now().replace(':', '').replace('-', '')}_{safe}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text or "")
    return path


def _extract_markdown_section(text: str, heading: str) -> str:
    if not text:
        return ""
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    next_heading = re.search(r"^##\s+", rest, re.M)
    return rest[:next_heading.start()] if next_heading else rest


def _truth_clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _local_truth_delta(project_dir: str, sources: list[dict]) -> dict:
    """Deterministic minimum truth archive when model JSON extraction is unavailable."""
    spec = _load_spec(project_dir) or {}
    live = _read_live_characters(project_dir)
    facts = []
    conflicts = []
    chapters = {}

    if spec.get("title"):
        facts.append({
            "category": "seed",
            "key": "项目标题",
            "value": spec.get("title"),
            "source": "LOCAL_TRUTH_FALLBACK",
            "chapters": [],
        })
    if spec.get("seed"):
        facts.append({
            "category": "seed",
            "key": "故事种子",
            "value": spec.get("seed"),
            "source": "LOCAL_TRUTH_FALLBACK",
            "chapters": [],
        })
    if spec.get("primary_genre"):
        facts.append({
            "category": "style",
            "key": "项目类型",
            "value": " / ".join([str(spec.get("audience_channel", "")), str(spec.get("primary_genre", ""))]).strip(" /"),
            "source": "LOCAL_TRUTH_FALLBACK",
            "chapters": [],
        })

    confirmed = _extract_markdown_section(live, "已确认人物事实")
    for idx, line in enumerate(re.findall(r"^\s*[-*]\s+(.+)$", confirmed, re.M), start=1):
        value = _truth_clean(line)
        if value:
            facts.append({
                "category": "character",
                "key": f"人物事实{idx}",
                "value": value,
                "source": "LOCAL_L0.6",
                "chapters": [int(x) for x in re.findall(r"ch(\d+)|第\s*(\d+)\s*章", value) for x in x if x.isdigit()],
            })

    conflict_section = _extract_markdown_section(live, "冲突待审")
    for m in re.finditer(r"^\s*\d+\.\s+\*\*(.+?)\*\*\s*(.*?)(?=^\s*\d+\.\s+\*\*|^##\s+|\Z)", conflict_section, re.M | re.S):
        key = _truth_clean(m.group(1))
        body = _truth_clean(m.group(2))
        if not key and not body:
            continue
        chapter_ids = sorted({int(x) for x in re.findall(r"ch(\d+)|第\s*(\d+)\s*章", body) for x in x if x.isdigit()})
        conflicts.append({
            "category": "character",
            "key": key or "L0.6冲突待审",
            "value": body[:900] or key,
            "severity": "P1",
            "source": "LOCAL_L0.6",
            "chapters": chapter_ids,
            "evidence": body[:500],
        })

    for item in sources:
        cid = int(item.get("id") or 0)
        if not cid:
            continue
        title = item.get("title") or f"第{cid}章"
        pov = item.get("pov") or ""
        task = item.get("task") or ""
        chapters[str(cid)] = {
            "title": title,
            "pov": pov,
            "time_anchor": "",
            "location": "",
            "exit_state": task,
            "source": item.get("file") or item.get("stage") or "LOCAL_TRUTH_FALLBACK",
        }
        if task:
            facts.append({
                "category": "timeline",
                "key": f"第{cid}章任务",
                "value": task,
                "source": "LOCAL_CHAPTER_QUEUE",
                "chapters": [cid],
            })

    return {"facts": facts, "conflicts": conflicts, "chapters": chapters}


def _local_truth_rebuild_result(project_dir: str, sources: list[dict], reason: str) -> dict:
    try:
        truth_mod.save_truth(project_dir, {})
        truth = truth_mod.merge_delta(project_dir, _local_truth_delta(project_dir, sources), source="LOCAL_TRUTH_FALLBACK")
    except Exception as e:
        return {"ok": False, "error": f"本地 truth fallback 写入失败，已阻断：{e}"}
    text = truth_mod.as_context(project_dir)
    if reason:
        text = f"【本地 fallback：{reason}】\n\n{text}"
    return {
        "ok": True,
        "text": text,
        "model": "local-rule",
        "stage": "TRUTH_REBUILD_LOCAL_FALLBACK",
        "usage": {"input": 0, "output": 0},
        "cost": {"usd": 0.0, "cny": 0.0},
        "elapsed": 0.0,
        "truth_stats": _truth_stats(truth),
        "fallback_reason": reason,
    }


def _local_truth_chapter_result(project_dir: str, ch_num: int, stage: str, chapter: dict,
                                fname: str, reason: str, raw_path: str = "") -> dict:
    source = dict(chapter or {})
    source["id"] = int(ch_num)
    source["stage"] = stage
    if fname:
        source["file"] = fname
    try:
        truth = truth_mod.merge_delta(
            project_dir,
            _local_truth_delta(project_dir, [source]),
            source=f"{stage}_ch{ch_num}_LOCAL_FALLBACK",
        )
    except Exception as e:
        return {"ok": False, "error": f"单章 truth fallback 写入失败，已阻断：{e}"}
    text = truth_mod.as_context(project_dir)
    prefix = f"【单章本地 fallback：{reason}】"
    if raw_path:
        prefix += f"\n原始输出：{raw_path}"
    return {
        "ok": True,
        "text": f"{prefix}\n\n{text}",
        "model": "local-rule",
        "stage": f"TRUTH_{stage}_ch{ch_num}_LOCAL_FALLBACK",
        "role": "truth_archivist",
        "provider": "local",
        "provider_label": "Local rule",
        "usage": {"input": 0, "output": 0},
        "cost": {"usd": 0.0, "cny": 0.0},
        "elapsed": 0.0,
        "truth_stats": _truth_stats(truth),
        "fallback_reason": reason,
        "raw_path": raw_path,
        "verdict": "fallback",
    }


def _add_truth_run_totals(total: dict, r: dict):
    usage = r.get("usage") or {}
    cost = r.get("cost") or {}
    total["input"] += int(usage.get("input", 0) or 0)
    total["output"] += int(usage.get("output", 0) or 0)
    total["cny"] += float(cost.get("cny", 0) or 0)
    total["elapsed"] += float(r.get("elapsed", 0) or 0)
    if r.get("model"):
        total["model"] = r.get("model")


def _rebuild_truth_in_chunks(project_dir: str, payload: dict, sources: list[dict], chunk_size: int = 3) -> dict:
    """Fallback for long projects: rebuild truth by small chapter batches."""
    role = _truth_archivist_role()
    total = {"input": 0, "output": 0, "cny": 0.0, "elapsed": 0.0, "model": ""}
    merged_chunks = 0
    total_chapters = len(_load_chapter_queue(project_dir)) or len(sources)

    def run_batch(batch: list[dict], label: str):
        source = _truth_digest_from_sources(batch, total_chapters=total_chapters)
        r = _run_role(project_dir, role, _truth_delta_prompt(project_dir, source, label),
                      "TRUTH_REBUILD_CHUNK", model_override=payload.get("model", ""), max_tokens=12000)
        if not r.get("ok"):
            return None, r
        delta = _json_object_from_text(r.get("text", ""))
        if not delta:
            raw_path = _write_truth_raw_failure(project_dir, label, r.get("text", ""))
            return None, {"ok": False, "error": f"{label} 未返回合法 JSON。原始输出已存：{raw_path}"}
        return delta, r

    for start in range(0, len(sources), chunk_size):
        batch = sources[start:start + chunk_size]
        ids = [str(item.get("id")) for item in batch]
        label = f"全书最新章节重建·分批第{start // chunk_size + 1}组({','.join(ids)})"
        delta, r = run_batch(batch, label)
        if delta is None and len(batch) > 1:
            for item in batch:
                cid = str(item.get("id"))
                single_label = f"全书最新章节重建·单章兜底第{cid}章"
                delta, r = run_batch([item], single_label)
                if delta is None:
                    return _local_truth_rebuild_result(project_dir, sources, f"{single_label}；{r.get('error', '未知错误')}")
                try:
                    truth = truth_mod.merge_delta(project_dir, delta, source=f"TRUTH_REBUILD_CH{cid}")
                except Exception as e:
                    return {"ok": False, "error": f"truth.json 写入失败，已阻断：{e}"}
                _add_truth_run_totals(total, r)
                merged_chunks += 1
            continue
        if delta is None:
            return _local_truth_rebuild_result(project_dir, sources, f"{label}；{r.get('error', '未知错误')}")
        try:
            truth = truth_mod.merge_delta(project_dir, delta, source=f"TRUTH_REBUILD_CHUNK_{start // chunk_size + 1}")
        except Exception as e:
            return {"ok": False, "error": f"truth.json 写入失败，已阻断：{e}"}
        _add_truth_run_totals(total, r)
        merged_chunks += 1

    truth = truth_mod.load_truth(project_dir)
    text = truth_mod.as_context(project_dir)
    return {
        "ok": True,
        "text": text,
        "model": total.get("model") or "chunked",
        "stage": "TRUTH_REBUILD_CHUNKED",
        "role": "truth_archivist",
        "usage": {"input": total["input"], "output": total["output"]},
        "cost": {"usd": round(total["cny"] / USD_TO_CNY, 6), "cny": round(total["cny"], 4)},
        "elapsed": round(total["elapsed"], 2),
        "truth_stats": _truth_stats(truth),
        "chunks": merged_chunks,
    }


def update_truth_from_chapter(project_dir: str, payload: dict) -> dict:
    """从单章 L3/L5/L6 产物抽取事实，增量合并到 truth.json。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号，无法更新 truth.json。"}
    stage = (payload.get("stage") or "L3").upper()
    text = (payload.get("text") or "").strip()
    fname = payload.get("source") or ""
    if not text:
        ch = _chapter_by_id(project_dir, ch_num)
        text, fname = _stage_file_text(project_dir, ch, stage)
    if not text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有 {stage} 文本，无法更新 truth.json。"}
    chapter = _chapter_by_id(project_dir, ch_num)
    source = f"""章节地图：{_chapter_map_line(chapter)}
文件：{fname or stage}

【第 {ch_num} 章 {stage} 文本】
{_clip_text(text, 16000)}
"""
    role = _truth_archivist_role()
    r = _run_role(project_dir, role, _truth_delta_prompt(project_dir, source, f"{stage}_ch{ch_num}"),
                  f"TRUTH_{stage}_ch{ch_num}", model_override=payload.get("model", ""), max_tokens=4500)
    if not r.get("ok"):
        if payload.get("local_fallback", True):
            return _local_truth_chapter_result(
                project_dir, ch_num, stage, chapter, fname,
                f"模型更新失败：{r.get('error', '未知错误')}",
            )
        return r
    delta = _json_object_from_text(r.get("text", ""))
    if not delta:
        raw_path = _write_truth_raw_failure(project_dir, f"{stage}_ch{ch_num}", r.get("text", ""))
        if payload.get("local_fallback", True):
            return _local_truth_chapter_result(
                project_dir, ch_num, stage, chapter, fname,
                "真相档案官未返回合法 JSON，已改用单章本地骨架。",
                raw_path,
            )
        return {"ok": False, "error": f"真相档案官没有返回合法 JSON，已拒绝写入 truth.json。原始输出已存：{raw_path}"}
    try:
        truth = truth_mod.merge_delta(project_dir, delta, source=f"{stage}_ch{ch_num}")
    except Exception as e:
        return {"ok": False, "error": f"truth.json 写入失败，已阻断：{e}"}
    r["text"] = truth_mod.as_context(project_dir)
    r["truth_stats"] = _truth_stats(truth)
    return r


def rebuild_truth_from_chapters(project_dir: str, payload: dict) -> dict:
    """从最新章节层批量重建 truth.json，给旧项目和返工循环补全硬事实。"""
    spec_block = _require_spec(project_dir)
    if spec_block:
        return spec_block
    if payload.get("reset", True):
        try:
            truth_mod.save_truth(project_dir, {})
        except Exception as e:
            return {"ok": False, "error": f"truth.json 重置失败，已阻断：{e}"}
    sources = _best_truth_sources(project_dir)
    if not sources:
        return {"ok": False, "error": "没有可用章节正文，无法重建 truth.json。"}
    if payload.get("force_local_fallback", False):
        return _local_truth_rebuild_result(project_dir, sources, "手动指定本地确定性 fallback")
    if payload.get("force_chunked", False):
        return _rebuild_truth_in_chunks(project_dir, payload, sources, chunk_size=int(payload.get("chunk_size", 3) or 3))
    source = _truth_digest_from_sources(sources, total_chapters=len(_load_chapter_queue(project_dir)) or len(sources))
    role = _truth_archivist_role()
    r = _run_role(project_dir, role, _truth_delta_prompt(project_dir, source, "全书最新章节重建"),
                  "TRUTH_REBUILD", model_override=payload.get("model", ""), max_tokens=7000)
    if not r.get("ok"):
        return r
    delta = _json_object_from_text(r.get("text", ""))
    if not delta:
        if payload.get("chunked_fallback", True):
            try:
                truth_mod.save_truth(project_dir, {})
            except Exception as e:
                return {"ok": False, "error": f"truth.json 回退重置失败，已阻断：{e}"}
            return _rebuild_truth_in_chunks(project_dir, payload, sources, chunk_size=int(payload.get("chunk_size", 3) or 3))
        return {"ok": False, "error": "真相档案官没有返回合法 JSON，已拒绝写入 truth.json。"}
    try:
        truth = truth_mod.merge_delta(project_dir, delta, source="TRUTH_REBUILD")
    except Exception as e:
        return {"ok": False, "error": f"truth.json 写入失败，已阻断：{e}"}
    r["text"] = truth_mod.as_context(project_dir)
    r["truth_stats"] = _truth_stats(truth)
    return r


def _foreshadowing_audit(project_dir: str, chapters) -> tuple:
    """Deterministic lifecycle checks for structured foreshadowing entries."""
    data = story_state_mod.load_foreshadowing(project_dir)
    entries = data.get("entries") or []
    issues = []
    notes = []
    if not entries:
        if _read_stage_file(project_dir, "L2_outline.md").strip():
            notes.append("foreshadowing.json 为空；可在事实页点“初始化状态”，把 L2.5 坑清单拆成逐条伏笔。")
        return issues, notes

    structured = [
        e for e in entries
        if e.get("hook_type") or e.get("plant_chapters") or e.get("payoff_chapters") or e.get("payoff_text")
    ]
    if not structured and any(e.get("key") == "L2.5坑清单" for e in entries):
        notes.append("foreshadowing.json 仍是整段 L2.5；建议重新初始化状态，启用逐条伏笔生命周期检查。")
        return issues, notes

    max_done = _max_materialized_chapter(project_dir, chapters)
    active = 0
    paid = 0
    open_hooks = 0
    for item in structured:
        key = item.get("key") or "未命名伏笔"
        status = (item.get("status") or "planned").lower()
        hook_type = str(item.get("hook_type") or item.get("group") or "")
        plant = _int_list(item.get("plant_chapters"))
        payoff = _int_list(item.get("payoff_chapters"))
        payoff_text = str(item.get("payoff_text") or "")
        is_open = any(x in hook_type + payoff_text for x in ("跨部", "永久", "不回收", "未回收"))
        if status == "paid_off":
            paid += 1
        elif is_open:
            open_hooks += 1
        else:
            active += 1

        if payoff and plant and min(payoff) < min(plant):
            issues.append((
                "P1",
                f"伏笔/{key}",
                f"回收章 {payoff} 早于埋设章 {plant}，属于“未埋先收”的结构错误。",
            ))
        if status == "overdue":
            issues.append(("P1", f"伏笔/{key}", "状态已标记 overdue，需要推进、回收或人工改为跨部/永久开放。"))
        if is_open and status == "paid_off":
            issues.append(("P2", f"伏笔/{key}", "该伏笔标注为跨部/永久开放，但状态却是 paid_off；请确认是否误标。"))
        if payoff and not is_open and max_done > max(payoff) and status not in ("paid_off", "dropped"):
            issues.append((
                "P1",
                f"伏笔/{key}",
                f"已生成到第 {max_done} 章，超过计划回收章 {payoff}，但状态仍为 {status}。",
            ))
        if plant and not payoff and not is_open and max_done > max(plant) + 3 and status not in ("paid_off", "dropped"):
            issues.append((
                "P2",
                f"伏笔/{key}",
                f"已过埋设章 {plant} 超过 3 章，但未给出回收章；建议补 L2.5 回收路径。",
            ))

    notes.append(f"结构化伏笔 {len(structured)} 条：活跃 {active}，已回收 {paid}，跨部/永久开放 {open_hooks}。")
    return issues, notes


def _int_list(value) -> list:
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


def _max_materialized_chapter(project_dir: str, chapters) -> int:
    max_done = 0
    for ch in chapters or []:
        try:
            cid = int(ch.get("id") or 0)
        except Exception:
            continue
        for stage in ("L6", "L5", "L4", "L3"):
            text, _ = _stage_file_text(project_dir, ch, stage)
            if text.strip():
                max_done = max(max_done, cid)
                break
    return max_done


def consistency_audit(project_dir: str, payload: dict) -> dict:
    """本地横切闸：不调模型，先挡规格缺失、truth 冲突、正文污染和阶段缺口。"""
    spec_block = _spec_required_block_reason(project_dir)
    issues = []
    if spec_block:
        issues.append(("P0", "S0项目规格", spec_block))
    spec = _load_spec(project_dir)
    chapters = _load_chapter_queue(project_dir)
    if chapters and spec:
        expected = _chapter_count(spec)
        if expected != len(chapters):
            issues.append(("P0", "章节数", f"S0 约定 {expected} 章，但 chapters.json 当前为 {len(chapters)} 章。"))
    elif not chapters:
        issues.append(("P1", "章节队列", "缺少 chapters.json，无法做跨章一致性。"))
    if chapters and not _read_beats(project_dir).strip():
        issues.append(("P1", "L2.7场景节拍", "缺少 L2_7_beats.md；L3/L4 缺少场景骨架，容易发生漂移。"))

    truth = truth_mod.load_truth(project_dir)
    if not truth.get("facts"):
        issues.append(("P1", "truth.json", "真相档案没有事实记录；建议先从全书 L3 重建。"))
    for conflict in truth_mod.unresolved_conflicts(project_dir):
        sev = conflict.get("severity") or "P1"
        key = conflict.get("key") or "未命名冲突"
        value = conflict.get("value") or conflict.get("evidence") or ""
        issues.append((sev, f"truth冲突/{key}", value))

    foreshadowing_issues, foreshadowing_notes = _foreshadowing_audit(project_dir, chapters)
    issues.extend(foreshadowing_issues)

    scan_stages = payload.get("stages") or ["L3", "L4", "L5", "L6"]
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        for stage in scan_stages:
            text, fname = _stage_file_text(project_dir, ch, stage)
            if not text.strip():
                continue
            pollution = _artifact_pollution_issues(text, f"第 {cid} 章 {stage}", report=False)
            for item in pollution[:5]:
                issues.append(("P0", fname or f"{stage}_ch{cid}.md", item))

    verdict = "返修" if any(sev in ("P0", "P1") for sev, _, _ in issues) else "通过"
    lines = [f"裁决：{verdict}", "", "## 本地横切检查"]
    if issues:
        for sev, where, msg in issues:
            lines.append(f"- [{sev}] {where}：{msg}")
    else:
        lines.append("- 未发现本地规则可识别的规格、truth 冲突或污染问题。")
    lines += ["", "## 伏笔生命周期检查"]
    if foreshadowing_notes:
        for note in foreshadowing_notes:
            lines.append(f"- {note}")
    else:
        lines.append("- 未发现结构化伏笔；如已生成大纲，可初始化状态拆分。")
    lines += ["", "## 建议项", "- 本检查不替代 L5/L6 模型审查；它只负责先挡确定性硬伤。"]
    report = "\n".join(lines)
    try:
        tmp = os.path.join(project_dir, "consistency_audit.md.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(report)
        os.replace(tmp, os.path.join(project_dir, "consistency_audit.md"))
    except Exception as e:
        return {"ok": False, "error": f"一致性闸报告写入失败，已阻断：{e}"}
    r = _local_result(report, "CONSISTENCY_AUDIT", verdict)
    r["artifact"] = "consistency_audit.md"
    r["truth_stats"] = _truth_stats(truth)
    r["state_stats"] = story_state_mod.stats(project_dir, truth=truth)
    return r


def _chapter_neighbor_context(project_dir: str, ch_num: int) -> str:
    parts = []
    for label, num in [("上一章", ch_num - 1), ("下一章", ch_num + 1)]:
        if num <= 0:
            continue
        text, fname = _read_accepted_chapter(project_dir, num)
        if text.strip():
            snippet = text.strip()
            if len(snippet) > 2400:
                snippet = snippet[:1200] + "\n...\n" + snippet[-1200:]
            parts.append(f"【{label} · {fname} 摘要片段】\n{snippet}")
    return "\n\n".join(parts)


def _extract_quality_verdict(text: str) -> str:
    head = (text or "").strip()[:300].replace(" ", "")
    declares_pass = "裁决：通过" in head or "裁决:通过" in head or head.startswith("通过")
    if declares_pass and _quality_report_has_actionable_must_fix(text):
        return "返工"
    if declares_pass:
        return "通过"
    if "裁决：返工" in head or "裁决:返工" in head or "裁决：打回" in head or "裁决:打回":
        return "返工"
    first = head.split("\n", 1)[0]
    if "返工" in first or "打回" in first or "必改" in first:
        return "返工"
    if "通过" in first:
        return "通过"
    return "未知"


def _quality_report_declares_pass(text: str) -> bool:
    head = (text or "").strip()[:300].replace(" ", "")
    return "裁决：通过" in head or "裁决:通过" in head or head.startswith("通过")


def _quality_report_has_actionable_must_fix(text: str) -> bool:
    """Guard against contradictory reports: first line says pass, body still has hard fixes."""
    if not (text or "").strip():
        return False
    section = re.search(
        r"(?:^|\n)\s*#{0,6}\s*必改项[^\n]*\n?(?P<body>.*?)(?=\n\s*#{1,6}\s*(?:建议项|建议|全书一致性|跨章整合|节拍覆盖)[^\n]*|\Z)",
        text,
        flags=re.S,
    )
    if section:
        body = section.group("body").strip()
        lines = [
            re.sub(r"^[>\s*\-+•\d.、)）]+", "", line).strip()
            for line in body.splitlines()
            if line.strip() and not re.fullmatch(r"[-—_]{3,}", line.strip())
        ]
        section_declares_no_fix = False
        if lines and re.match(r"^(无|暂无|没有|不适用)([。,.，；;、\s（(]|$)", lines[0]):
            extra_action_lines = [
                line for line in lines[1:]
                if not re.match(r"^(无|暂无|没有|不适用)([。,.，；;、\s（(]|$)", line)
            ]
            if not extra_action_lines:
                section_declares_no_fix = True
        compact = re.sub(r"[\s>*_`#\-|:：。,.，；;、()\[\]（）「」『』]+", "", body)
        no_fix_markers = {"", "无", "暂无", "无必改项", "没有必改项", "不适用"}
        if not section_declares_no_fix and compact not in no_fix_markers:
            return True
    for line in (text or "").splitlines():
        if "必改" not in line:
            continue
        stripped = line.strip()
        if re.match(r"^#{0,6}\s*必改项\b", stripped):
            continue
        if re.search(r"必改项[：:\s]*(无|暂无|没有|不适用)", stripped):
            continue
        if "必改或建议" in line or "必改/建议" in line or "若裁决返工" in line:
            continue
        if line.lstrip().startswith("|"):
            return True
        if re.search(r"(必须|需要|删除|修正|补齐|重置|统一|硬伤|严重|阻断)", line):
            return True
    return False


def _normalize_quality_report_text(text: str, verdict: str) -> str:
    if verdict != "返工" or not _quality_report_declares_pass(text):
        return text
    if not _quality_report_has_actionable_must_fix(text):
        return text
    replacement = "裁决：返工\n\n> 自动校正：报告正文包含可执行「必改项」或必改标记，质量闸按返工处理。"
    updated, count = re.subn(r"^\s*裁决\s*[:：]\s*通过[^\n]*", replacement, text, count=1, flags=re.M)
    if count:
        return updated
    return replacement + "\n\n" + text


def _quality_report_requires_reset(text: str) -> bool:
    """Detect reports where the old chapter is a bad seed instead of a useful base."""
    report = text or ""
    if not report.strip():
        return False
    strong_markers = [
        "需推倒重来", "推倒重来", "完全脱离", "完全不可用", "节拍完全乱序",
        "场景、时间、前情、POV", "全章必须", "重置视角", "重置考题",
        "修正时间线与场景", "删除所有", "凭空编造", "地点错用", "POV 错用",
        "严重断裂", "严重冲突", "严重偏离", "重写 Beat", "重写Beat",
        "关键伏笔漏写", "时间错误", "冲突弱化", "漏写了",
        "视角偏差", "视角错", "人物设定漂移", "身份漂移", "事实性 retcon",
        "父亲死因矛盾", "桥接第", "与第 8 章衔接", "衔接断裂",
    ]
    score = sum(1 for marker in strong_markers if marker in report)
    return score >= 2


def _quality_report_forbidden_terms(text: str) -> list[str]:
    report = text or ""
    if not report.strip():
        return []
    terms: set[str] = set()
    # Reviews sometimes quote generic section labels or verbs from the old draft
    # when asking to delete a whole range. Blocking these alone causes false
    # positives in otherwise valid rewrites, while concrete drift terms below
    # are still blocked.
    generic_terms = {
        "收紧", "由于", "因此", "所以", "但是", "然而", "同时", "以及",
        "继续", "规则", "锁链", "痉挛", "进度条", "判定条件",
        "绿色光晕", "吼——！",
    }
    triggers = ("删除", "不得", "不能", "禁止")
    quote_re = re.compile(r"[“\"「『`]([^”\"」』`]{2,32})[”\"」』`]")
    for line in report.splitlines():
        trigger_positions = [line.find(t) for t in triggers if t in line]
        if not trigger_positions:
            continue
        restricted = line[min(trigger_positions):]
        restricted = re.split(r"[。；;]", restricted, maxsplit=1)[0]
        for m in quote_re.finditer(restricted):
            raw = m.group(1).strip()
            prefix = restricted[max(0, m.start() - 18):m.start()]
            if re.search(r"(回归|保留|沿用|按\s*L\d|统一为|改为|建议沿用)\s*[^。；;，,]{0,12}$", prefix):
                continue
            for part in re.split(r"[/／、,，;；和与或及]+", raw):
                part = part.strip()
                if 4 <= len(part) <= 18 and part not in generic_terms:
                    terms.add(part)
    # Also catch unquoted concrete drift terms once a review names them.
    concrete_markers = [
        "下水道", "旧矿洞", "采石棚", "焦黑狼骨", "逃亡三天", "逃避搜捕",
        "学徒小津躲藏", "左手虎口", "掌心严重焦黑", "严重焦黑",
        "哑石", "地脉旧封",
    ]
    for marker in concrete_markers:
        if marker in report:
            terms.add(marker)
    for m in re.finditer(r"将文中所有的[“\"「『`]([^”\"」』`]{2,24})[”\"」』`]", report):
        term = m.group(1).strip()
        if term not in generic_terms:
            terms.add(term)
    return sorted(terms, key=len, reverse=True)


def _quality_report_forbidden_hits(report: str, text: str) -> list[str]:
    body = text or ""
    hits = []
    for term in _quality_report_forbidden_terms(report):
        if term and term in body:
            hits.append(term)
    return hits


def _repair_l5_fix_word_count(project_dir: str, role: dict, base_text: str, report: str,
                              fact_lock: str, ch_num: int, check: dict,
                              model_override: str = "") -> dict:
    spec = _load_spec(project_dir)
    lo, hi = _range_values(spec, "l4_words", 8000, 10000)
    count = int(check.get("count") or _effective_word_count(base_text))
    target = min(hi, max(lo, int(lo + (hi - lo) * 0.45)))
    if count > hi:
        direction = "压缩"
        instruction = (
            f"上一版 {count} 字，超过 S0 硬上限 {hi} 字。请压缩成 {lo}-{hi} 字，目标约 {target} 字。"
            "保留 L5 必改项的修复结果、关键情节、章节结局和事实锁；删除重复心理、重复环境、重复解释和不改变因果的铺陈。"
        )
        output_rule = f"只输出压缩后的完整第 {ch_num} 章正文，不要解释，不要代码围栏。"
    else:
        direction = "补足"
        gap = max(0, lo - count)
        supplement_min = min(1600, max(350, gap + 120))
        supplement_max = min(2200, max(supplement_min + 200, gap + 650))
        supplement_max = min(supplement_max, max(120, hi - count - 20))
        supplement_min = min(supplement_min, max(80, supplement_max - 100))
        instruction = (
            f"上一版已有 {count} 字，低于 S0 硬下限 {lo} 字。你只输出新增补写段落，目标 {supplement_min}-{supplement_max} 字，不要重写全文。"
            "补写段落会被程序插入到上一版结尾段之前，所以不要另写新结局，也不要重复上一版已有句子。"
            f"只补足动作因果、对话压力、场景阻力、内心转折、配角反应和过渡，不新增大型设定、后续高潮或新能力。合并后的完整正文必须保持在 {lo}-{hi} 字。"
        )
        output_rule = "只输出新增补写段落，不要标题、解释或代码围栏。"
    user = f"""【L5 返工字数二次修复 · 第 {ch_num} 章】

{instruction}

【章节事实锁】
{fact_lock}

【L5 质检报告】
{report}

【上一版 L5 返工稿】
{base_text}

{output_rule}
"""
    result = _run_role(
        project_dir, role, user, f"L5_FIX_WORD_{direction}_ch{ch_num}",
        model_override=model_override, max_tokens=max(8000, int(hi * 1.15)),
    )
    if result.get("ok") and direction == "补足":
        result["text"] = _merge_l4_supplement(base_text, result.get("text", ""))
        result["l5_supplement_repair"] = True
    return result


def _repair_l5_forbidden_hits(project_dir: str, role: dict, base_text: str, report: str,
                              fact_lock: str, ch_num: int, hits: list[str],
                              model_override: str = "") -> dict:
    spec = _load_spec(project_dir)
    lo, hi = _range_values(spec, "l4_words", 8000, 10000)
    forbidden = "\n".join(f"- `{term}`" for term in hits[:12])
    parts = re.split(r"(\n\s*\n)", base_text or "")
    targets: list[tuple[str, int, str]] = []
    for idx in range(0, len(parts), 2):
        paragraph = parts[idx]
        if paragraph.strip() and any(term in paragraph for term in hits):
            targets.append((f"p{len(targets) + 1}", idx, paragraph))
    if not targets:
        return {"ok": False, "error": "禁句定点修复找不到命中段落，已拒绝无目标重写。"}
    target_text = "\n\n".join(f"【{item_id}】\n{paragraph}" for item_id, _, paragraph in targets)
    user = f"""【L5 返工禁句定点修复 · 第 {ch_num} 章】

上一版已经完成主要返工，但仍原样复用了质检报告明确要求删除/禁止的片段：
{forbidden}

请只重写下面列出的命中段落，确保上述片段及其错误含义不再出现。
不得只做机械同义词替换，不得删空关键情节；必须按 L5 报告修正该段的动作、事实或表达，同时保持前后衔接。
每个替换段落长度尽量保持原段的 70%-130%，不得新增设定、后续高潮或新能力。
替换段落合并回正文后，整章仍须保持 S0 的 {lo}-{hi} 字范围。

【章节事实锁】
{fact_lock}

【L5 质检报告】
{report}

【只允许改写的命中段落】
{target_text}

只输出合法 JSON，不要解释或代码围栏，格式：
{{"replacements":[{{"id":"p1","text":"改写后的完整段落"}}]}}
必须为每个段落 id 返回且只返回一个 replacement。
"""
    result = _run_role(
        project_dir, role, user, f"L5_FIX_FORBIDDEN_ch{ch_num}",
        model_override=model_override, max_tokens=max(3000, min(8000, int(hi * 0.75))),
    )
    if not result.get("ok"):
        return result
    data = _json_object_from_text(result.get("text", ""))
    replacements = data.get("replacements") if isinstance(data, dict) else None
    by_id = {
        str(item.get("id") or ""): str(item.get("text") or "").strip()
        for item in (replacements or []) if isinstance(item, dict)
    }
    for item_id, idx, original in targets:
        replacement = by_id.get(item_id, "")
        if not replacement:
            return {"ok": False, "error": f"禁句定点修复未返回段落 {item_id}，已拒绝落盘。"}
        if any(term in replacement for term in hits):
            return {"ok": False, "error": f"禁句定点修复后的段落 {item_id} 仍含禁句，已拒绝落盘。"}
        original_count = max(1, _effective_word_count(original))
        replacement_count = _effective_word_count(replacement)
        if replacement_count < max(8, int(original_count * 0.45)) or replacement_count > max(24, int(original_count * 1.8)):
            return {"ok": False, "error": f"禁句定点修复段落 {item_id} 长度异常，已拒绝落盘。"}
        parts[idx] = replacement
    result["text"] = "".join(parts).strip()
    result["l5_targeted_forbidden_repair"] = True
    result["targeted_paragraphs"] = len(targets)
    return result


def review_chapter(project_dir: str, payload: dict) -> dict:
    """L5 质量闸：15 维单章质检 + 相邻章节整合审查。只写报告，不直接改正文。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    l3_block = _l3_completion_block_reason(project_dir)
    if l3_block:
        return {"ok": False, "error": l3_block, "blocked_by_l3": True}
    role = roster_mod.get_role(project_dir, "batch_auditor")
    probs = roster_mod.validate_card(role) if role else ["L5质量闸角色卡不存在"]
    if probs:
        return {"ok": False, "error": "L5质量闸未通过上岗校验：" + "；".join(probs)}
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    chapter_text = payload.get("text") or ""
    source_name = payload.get("source") or ""
    if not chapter_text.strip():
        chapter_text, source_name = _read_best_chapter(project_dir, ch_num)
    if not chapter_text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有 L4/L5 正文，无法进入 L5 质检。"}
    pollution = _artifact_pollution_issues(chapter_text, f"第 {ch_num} 章 {source_name}", report=False)
    if pollution:
        report = "裁决：返工\n\n## 输出卫生\n" + "\n".join(f"- {x}" for x in pollution[:12]) + \
            "\n\n## 必改项\n- 清理上述污染文本后重新进入 L5。"
        try:
            _write_stage_file(project_dir, f"L5_ch{ch_num}_review.md", report)
        except Exception as e:
            return {"ok": False, "error": f"L5 质检报告写入失败，已阻断：{e}"}
        r = _local_result(report, f"L5_REVIEW_ch{ch_num}", "返工")
        r["source"] = source_name
        r["artifact"] = f"L5_ch{ch_num}_review.md"
        return r
    wc = _word_count_check(project_dir, chapter_text, "L4")
    if not wc.get("ok"):
        return _local_word_count_review(project_dir, ch_num, source_name, wc)
    duplicate_issues = _previous_chapter_duplicate_issues(project_dir, ch_num, chapter_text)
    if duplicate_issues:
        return _local_previous_chapter_duplicate_review(
            project_dir, ch_num, source_name, duplicate_issues, wc
        )
    bible = _read_stage_file(project_dir, "L0_bible.md")
    outline = _read_stage_file(project_dir, "L2_outline.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    ctx = truth_mod.as_context(project_dir)
    neighbor = _chapter_neighbor_context(project_dir, ch_num)
    full_l3 = _full_book_l3_context(project_dir, ch_num)
    beats_ctx = _beats_for_chapter(project_dir, ch_num)
    spec_ctx = _spec_context(project_dir, f"L5第{ch_num}章质量闸")
    user = f"""{spec_ctx}

【真相档案】
{ctx or "无"}

【L0 圣经】
{bible}

【L0.5 人物角色卡】
{characters}

【L2 大纲】
{outline}

【L2.7 本章场景节拍】
{beats_ctx or "未找到本章节拍。若这是旧项目，应先补 L2.7 场景节拍后再稳定质检。"}

{full_l3}

{neighbor or "【相邻章节】暂无可用相邻章节正文。"}

【待质检章节 · 第 {ch_num} 章 · {source_name}】
{chapter_text}

请执行 L5 质量闸。输出要求：
1. 第一行必须是「裁决：通过」或「裁决：返工」。
2. 用 Markdown 表格给出 15 维评分：维度 / 分数(0-10) / 问题 / 必改或建议。
3. 必须另列「全书一致性」：参考全书 L3 索引，检查人物弧线、时间线、伏笔回收、节奏位置是否和全书一致。
4. 必须另列「跨章整合」：检查相邻章衔接、真相档案一致性、人物设定漂移、伏笔承接。
5. 必须另列「节拍覆盖」：逐项检查 L2.7 beat 是否漏写、乱序、改 POV、改变关键转折或提前泄露后文。
6. 必须另列「必改项」：若裁决返工，列出可执行改法；若通过，写「无」。
7. 必须另列「建议项」：不阻断 L6 的语言/节奏优化。
8. 只有影响成品交付的硬伤才返工；单纯“可更细腻/可更丰富”不得阻断。
9. 判定优先级：S0/L0/L0.5、L2 当前章节地图、L2.7 本章节拍是本章硬合同；truth.json 中未标注当前章的事实只作背景，不得覆盖本章节拍。
10. 若 truth.json 与 L2.7 本章节拍对同一局部事件（伤痕位置、时间、地点、物件、身份揭示时机）给出不同要求，以 L2.7 本章节拍为准；可以在建议项提示 truth 需清理，但不要据此误判正文。
"""
    r = _run_role(project_dir, role, user, f"L5_REVIEW_ch{ch_num}",
                  model_override=payload.get("model", ""), max_tokens=5000)
    if r.get("ok"):
        verdict = _extract_quality_verdict(r.get("text", ""))
        r["text"] = _normalize_quality_report_text(r.get("text", ""), verdict)
        r["verdict"] = verdict
        r["source"] = source_name
        _attach_word_count(r, wc)
        try:
            _write_stage_file(project_dir, f"L5_ch{ch_num}_review.md", r.get("text") or "")
        except Exception as e:
            return {"ok": False, "error": f"L5 质检报告写入失败，已阻断：{e}"}
        r["artifact"] = f"L5_ch{ch_num}_review.md"
        if verdict == "通过":
            try:
                _write_stage_file(project_dir, f"L5_ch{ch_num}.md", chapter_text)
            except Exception as e:
                return {"ok": False, "error": f"L5 通过稿固化失败，已阻断 L6：{e}"}
            r["accepted_artifact"] = f"L5_ch{ch_num}.md"
        else:
            invalidated = _discard_l5_acceptance(project_dir, ch_num)
            if invalidated:
                r["invalidated_accepted_artifact"] = invalidated
    return r


def fix_chapter(project_dir: str, payload: dict) -> dict:
    """L5 返工：按 L5 报告必改项修正文，产出 L5 定稿候选。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "expand_writer")
    probs = roster_mod.validate_card(role) if role else ["扩容写手角色卡不存在"]
    if probs:
        return {"ok": False, "error": "返工写手未通过上岗校验：" + "；".join(probs)}
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    chapter_text, source_name = _read_best_chapter(project_dir, ch_num)
    if not chapter_text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有 L4/L5 正文，无法返工。"}
    report = payload.get("review") or _read_stage_file(project_dir, f"L5_ch{ch_num}_review.md")
    if not report.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有 L5 质检报告，无法定向返工。"}
    reset_mode = _quality_report_requires_reset(report)
    bible = _read_stage_file(project_dir, "L0_bible.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec = _load_spec(project_dir)
    l4_min, l4_max = _range_values(spec, "l4_words", 8000, 10000)
    spec_ctx = _spec_context(project_dir, f"L5第{ch_num}章返工")
    ctx = truth_mod.as_context(project_dir)
    fact_lock = _chapter_fact_lock(project_dir, ch_num, characters, "L5返工")
    if reset_mode:
        source_block = f"""【旧稿处理 · 结构性返工】
当前 {source_name} 已被 L5 质检判定为结构性不可用，本轮不要把它当作续写或润色基底。
旧稿只用于识别禁用漂移；正文必须按 L2.7 场景节拍、章节事实锁和必改项从头重写。
被报告点名删除、不得出现、提前泄露、地点/时间/POV 错用的内容，一律不得复用。
"""
        mode_rule = "本轮是结构性返工：以 L2.7 场景节拍从头重写，旧稿只作反例，不要局部修补旧稿。"
    else:
        source_block = f"""【待返工正文 · {source_name}】
{chapter_text}
"""
        mode_rule = "本轮是定向返工：保留可用正文肌理，但必须修掉 L5 必改项。"
    user = f"""{spec_ctx}

【真相档案】
{ctx or "无"}

【L0.5 人物角色卡】
{characters}

{fact_lock}

【L5 质检报告】
{report}

{source_block}

请按 L5 质检报告做定向返工，产出完整第 {ch_num} 章 L5 定稿候选。
要求：
1. {mode_rule}
2. 只输出修订后的完整章节正文，不要解释，不要代码围栏。
3. 必须逐条修复「必改项」，不要只在正文里口头解释。
4. 不要改变 S0 规格、L0/L0.5 设定、章节核心任务和大纲事实。
5. 字数尽量保持在 L4 目标 {l4_min}-{l4_max} 字附近；若模型上下文受限，也要保持完整章节形态。
6. 可以优化衔接、动机、时间线、伏笔和必要段落，但不要重写成另一部小说。
7. 必须严格执行「章节事实锁」；返工时优先修复姓名、身份、POV、时间线和相邻章节边界，禁止引入新的漂移。
8. 若待返工正文、相邻章片段与 L2.7 本章节拍冲突，以 L2.7 本章节拍和 L5 必改项为最高优先级；不得提前完成下一章的反噬、代价、坦白或高潮。
9. 若 L5 报告引用的 truth 事实与 L2.7 本章节拍冲突，以 L2.7 本章节拍为准；truth 中未标注当前章的伤痕、物件或后续事件，不得被提前写入本章。
"""
    r = _run_role(project_dir, role, user, f"L5_FIX_ch{ch_num}",
                  model_override=payload.get("model", ""), max_tokens=max(12000, int(l4_max * 1.35)))
    if r.get("ok"):
        repair_calls = [r]
        text = r.get("text", "")
        text, duplicate_removed_chars = _remove_previous_chapter_duplicate_blocks(
            project_dir, ch_num, text
        )
        if duplicate_removed_chars:
            r["text"] = text
        word_count_repair_attempts = 0
        forbidden_repair_attempts = 0
        for _ in range(4):
            wc = _word_count_check(project_dir, text, "L5")
            _attach_word_count(r, wc)
            forbidden_hits = _quality_report_forbidden_hits(report, text)
            if wc.get("ok") and not forbidden_hits:
                break
            repaired = None
            if not wc.get("ok") and word_count_repair_attempts < 2:
                repaired = _repair_l5_fix_word_count(
                    project_dir, role, text, report, fact_lock, ch_num, wc,
                    model_override=payload.get("model", ""),
                )
                word_count_repair_attempts += 1
            elif forbidden_hits and forbidden_repair_attempts < 1:
                repaired = _repair_l5_forbidden_hits(
                    project_dir, role, text, report, fact_lock, ch_num, forbidden_hits,
                    model_override=payload.get("model", ""),
                )
                forbidden_repair_attempts += 1
            if repaired is None:
                break
            repair_calls.append(repaired)
            if not repaired.get("ok"):
                return _aggregate_role_calls(repaired, repair_calls)
            r = repaired
            text = r.get("text", "")
            text, removed_chars = _remove_previous_chapter_duplicate_blocks(
                project_dir, ch_num, text
            )
            duplicate_removed_chars += removed_chars
            if removed_chars:
                r["text"] = text
        wc = _word_count_check(project_dir, text, "L5")
        _attach_word_count(r, wc)
        r["word_count_repair_attempts"] = word_count_repair_attempts
        r["forbidden_repair_attempts"] = forbidden_repair_attempts
        r["cross_chapter_duplicate_removed_chars"] = duplicate_removed_chars
        forbidden_hits = _quality_report_forbidden_hits(report, text)
        if forbidden_hits:
            failed = {
                "ok": False,
                "error": "L5 返工稿仍包含质检报告点名禁止/删除的漂移词，已拒绝落盘：" + "；".join(forbidden_hits[:8]),
                "word_count_repair_attempts": word_count_repair_attempts,
                "forbidden_repair_attempts": forbidden_repair_attempts,
            }
            return _aggregate_role_calls(failed, repair_calls)
        pollution = _artifact_pollution_issues(text, f"第 {ch_num} 章 L5 返工稿", report=False)
        if pollution:
            failed = {"ok": False, "error": "L5 返工稿疑似污染，已拒绝落盘：" + "；".join(pollution[:5])}
            return _aggregate_role_calls(failed, repair_calls)
        duplicate_issues = _previous_chapter_duplicate_issues(project_dir, ch_num, text)
        if duplicate_issues:
            failed = {
                "ok": False,
                "error": "L5 返工稿仍与上一章存在大段连续重复，已拒绝落盘：" + "；".join(duplicate_issues[:3]),
                "cross_chapter_duplicate_removed_chars": duplicate_removed_chars,
            }
            return _aggregate_role_calls(failed, repair_calls)
        if not wc.get("ok"):
            failed = {
                "ok": False,
                "error": _word_count_error(ch_num, "L5 返工稿", wc),
                "stage": f"L5_FIX_ch{ch_num}",
                "blocked_by_spec": True,
                "word_count": wc.get("count"),
                "word_range": {"min": wc.get("min"), "max": wc.get("max")},
                "word_count_repair_attempts": word_count_repair_attempts,
                "forbidden_repair_attempts": forbidden_repair_attempts,
            }
            return _aggregate_role_calls(failed, repair_calls)
        if payload.get("candidate_only"):
            r["artifact"] = f"L5_ch{ch_num}_candidate.md"
            r["candidate_only"] = True
        else:
            try:
                _write_stage_file(project_dir, f"L5_ch{ch_num}.md", r.get("text") or "")
            except Exception as e:
                return {"ok": False, "error": f"L5 返工稿写入失败，已阻断：{e}"}
            r["artifact"] = f"L5_ch{ch_num}.md"
    return r


def _repair_l6_word_count(project_dir: str, role: dict, base_text: str, fact_lock: str,
                          ch_num: int, check: dict, model_override: str = "") -> dict:
    spec = _load_spec(project_dir)
    lo, hi = _range_values(spec, "l4_words", 8000, 10000)
    count = int(check.get("count") or _effective_word_count(base_text))
    target = min(hi, max(lo, int(lo + (hi - lo) * 0.4)))
    if count > hi:
        direction = "压缩"
        instruction = (
            f"上一版 L6 有效字数 {count}，超过 S0 硬上限 {hi}。请压缩到 {lo}-{hi} 字，目标约 {target} 字。"
            "只删除重复表达、冗余心理、重复环境和不改变因果的铺陈；不得改变情节、事实、人物动机和章节结局。"
        )
        output_rule = f"只输出压缩后的完整第 {ch_num} 章正文，不要解释，不要代码围栏。"
    else:
        direction = "补足"
        gap = max(0, lo - count)
        supplement_min = min(600, max(120, gap + 60))
        supplement_max = min(900, max(supplement_min + 100, gap + 260))
        supplement_max = min(supplement_max, max(120, hi - count - 20))
        supplement_min = min(supplement_min, max(80, supplement_max - 80))
        instruction = (
            f"上一版 L6 有效字数 {count}，低于 S0 硬下限 {lo}。只输出 {supplement_min}-{supplement_max} 字的新增补写段落，不要重写全文。"
            "程序会把补写段落插入上一版结尾段之前；不得另写新结局，不得重复已有句子。"
            f"只补足动作因果、场景阻力、对话压力或过渡，合并后必须保持在 {lo}-{hi} 字；"
            "禁止新增设定、能力、人物、地点和后续情节。"
        )
        output_rule = "只输出新增补写段落，不要标题、解释或代码围栏。"
    user = f"""【L6 字数受控修复 · 第 {ch_num} 章】

{instruction}

【章节事实锁】
{fact_lock}

【上一版 L6 润色稿】
{base_text}

{output_rule}
"""
    result = _run_role(
        project_dir, role, user, f"L6_WORD_{direction}_ch{ch_num}",
        model_override=model_override, max_tokens=max(5000, int(hi * 1.15)),
    )
    if result.get("ok") and direction == "补足":
        result["text"] = _merge_l4_supplement(base_text, result.get("text", ""))
        result["l6_supplement_repair"] = True
    return result


def polish_chapter(project_dir: str, payload: dict) -> dict:
    """L6 润色：只做语言、节奏、语气一致性，不改情节结构。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "polisher")
    probs = roster_mod.validate_card(role) if role else ["润色师角色卡不存在"]
    if probs:
        return {"ok": False, "error": "润色师未通过上岗校验：" + "；".join(probs)}
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    chapter = payload.get("text") or _read_stage_file(project_dir, f"L5_ch{ch_num}.md")
    if not chapter.strip():
        report = _read_stage_file(project_dir, f"L5_ch{ch_num}_review.md")
        if _extract_quality_verdict(report) == "通过":
            chapter, source_name = _read_best_chapter(project_dir, ch_num)
            if chapter.strip():
                try:
                    _write_stage_file(project_dir, f"L5_ch{ch_num}.md", chapter)
                except Exception as e:
                    return {"ok": False, "error": f"第 {ch_num} 章 L5 通过稿补写失败，不能进入 L6：{e}"}
        else:
            source_name = ""
    else:
        source_name = f"L5_ch{ch_num}.md"
    if not chapter.strip():
        return {"ok": False, "error": f"第 {ch_num} 章还没有 L5 定稿，不能进入 L6。"}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec_ctx = _spec_context(project_dir, f"L6第{ch_num}章润色")
    fact_lock = _chapter_fact_lock(project_dir, ch_num, characters, "L6润色")
    user = f"""{spec_ctx}

【L0.5 人物角色卡】
{characters}

{fact_lock}

【L5 定稿 · {source_name or f"L5_ch{ch_num}.md"}】
{chapter}

请做 L6 成品润色。
要求：
1. 只输出润色后的完整章节正文，不要解释，不要代码围栏。
2. 只打磨语言节奏、语气一致、段落流动、冗余句、病句和读感。
3. 不改情节结构、不新增设定、不改人物动机、不改章节结局。
4. 如果是第 1 章，加强开篇代入、钩子、节奏，但仍不得改主线事实。
5. 如果发现 L5 定稿中仍有明显英文词、现代口吻或姓名小错，只能做最小语言级修正；任何会改变事实的疑点保留给最终抽检，不要擅自重写剧情。
"""
    spec = _load_spec(project_dir)
    _, l4_max = _range_values(spec, "l4_words", 8000, 10000)
    r = _run_role(project_dir, role, user, f"L6_ch{ch_num}",
                  model_override=payload.get("model", ""), max_tokens=max(12000, int(l4_max * 1.3)))
    if r.get("ok"):
        repair_calls = [r]
        text = r.get("text", "")
        word_count_repair_attempts = 0
        wc = _word_count_check(project_dir, text, "L6")
        while not wc.get("ok") and word_count_repair_attempts < 2:
            repaired = _repair_l6_word_count(
                project_dir, role, text, fact_lock, ch_num, wc,
                model_override=payload.get("model", ""),
            )
            repair_calls.append(repaired)
            word_count_repair_attempts += 1
            if not repaired.get("ok"):
                return _aggregate_role_calls(repaired, repair_calls)
            r = repaired
            text = r.get("text", "")
            wc = _word_count_check(project_dir, text, "L6")
        r["text"] = text
        r["word_count_repair_attempts"] = word_count_repair_attempts
        pollution = _artifact_pollution_issues(text, f"第 {ch_num} 章 L6 成品", report=False)
        if pollution:
            failed = {"ok": False, "error": "L6 润色稿疑似污染，已拒绝落盘：" + "；".join(pollution[:5])}
            return _aggregate_role_calls(failed, repair_calls)
        _attach_word_count(r, wc)
        if not wc.get("ok"):
            failed = {
                "ok": False,
                "error": _word_count_error(ch_num, "L6 润色稿", wc),
                "stage": f"L6_ch{ch_num}",
                "blocked_by_spec": True,
                "word_count": wc.get("count"),
                "word_range": {"min": wc.get("min"), "max": wc.get("max")},
                "word_count_repair_attempts": word_count_repair_attempts,
            }
            return _aggregate_role_calls(failed, repair_calls)
        if payload.get("candidate_only"):
            r["artifact"] = f"L6_ch{ch_num}_candidate.md"
            r["candidate_only"] = True
        else:
            try:
                _write_stage_file(project_dir, f"L6_ch{ch_num}.md", r.get("text") or "")
            except Exception as e:
                return {"ok": False, "error": f"L6 润色稿写入失败，已阻断：{e}"}
            r["artifact"] = f"L6_ch{ch_num}.md"
        return _aggregate_role_calls(r, repair_calls)
    return r


def _sample_chapter_ids(total: int) -> list[int]:
    if total <= 0:
        return []
    picks = {1, total}
    picks.add(max(1, (total + 1) // 2))
    if total >= 6:
        picks.add(2)
        picks.add(total - 1)
    if total >= 20:
        for step in range(5, total + 1, 10):
            picks.add(step)
    return sorted(x for x in picks if 1 <= x <= total)


def _l5_report_digest(project_dir: str, chapters: list) -> str:
    lines = ["【L5 报告摘要】"]
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        title = ch.get("title") or ""
        report = _read_stage_file(project_dir, f"L5_ch{cid}_review.md")
        if not report.strip():
            lines.append(f"- 第 {cid} 章《{title}》：缺 L5 报告。")
            continue
        verdict = _extract_quality_verdict(report)
        required = ""
        m = re.search(r"##\s*必改项(?P<body>.*?)(?:\n##\s*建议项|\Z)", report, flags=re.S)
        if m:
            required = _clip_text(m.group("body"), 700)
        lines.append(f"- 第 {cid} 章《{title}》L5裁决:{verdict} 必改摘要:{required or '无'}")
    return "\n".join(lines)


def _l6_book_digest(project_dir: str, chapters: list) -> str:
    total = len(chapters)
    sample_ids = set(_sample_chapter_ids(total))
    lines = [
        "【L6 全书压缩索引】",
        f"全书共 {total} 章。所有章节只提供压缩摘录；样本章提供更长首尾片段，用于经济型终检。",
        f"样本章：{', '.join(str(x) for x in sorted(sample_ids)) or '无'}",
    ]
    for ch in chapters:
        cid = int(ch.get("id") or 0)
        title = ch.get("title") or ""
        pov = ch.get("pov") or ""
        task = _clip_text(ch.get("task") or "", 220)
        text, fname = _stage_file_text(project_dir, ch, "L6")
        if not text.strip():
            lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 任务:{task} [缺L6]")
            continue
        limit = 2200 if cid in sample_ids else 800
        lines.append(f"- 第 {cid} 章《{title}》视角:{pov} 文件:{fname} 任务:{task} L6摘录:{_clip_text(text, limit)}")
    out = "\n".join(lines)
    if len(out) > 32000:
        return out[:16000] + "\n...\n【L6 全书压缩索引后段】\n" + out[-15000:]
    return out


def final_quality_audit(project_dir: str, payload: dict) -> dict:
    """L6 后最终质量闸：经济型全书检查 + 关键章节抽查，不重写正文。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    l6_block = _stage_completion_block_reason(project_dir, "L6", "最终抽检")
    if l6_block:
        return {"ok": False, "error": l6_block, "blocked_by_l6": True}
    local = consistency_audit(project_dir, {"stages": ["L3", "L4", "L5", "L6"]})
    if local.get("verdict") == "返修":
        local["stage"] = "L6_FINAL_AUDIT"
        return local
    role = roster_mod.get_role(project_dir, "batch_auditor") or roster_mod.get_role(project_dir, "polisher")
    probs = roster_mod.validate_card(role) if role else ["最终抽检角色卡不存在"]
    if probs:
        return {"ok": False, "error": "最终抽检角色未通过上岗校验：" + "；".join(probs)}
    chapters = _load_chapter_queue(project_dir)
    bible = _read_stage_file(project_dir, "L0_bible.md")
    outline = _read_stage_file(project_dir, "L2_outline.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec_ctx = _spec_context(project_dir, "L6最终抽检")
    truth_ctx = truth_mod.as_context(project_dir)
    l5_digest = _l5_report_digest(project_dir, chapters)
    l6_digest = _l6_book_digest(project_dir, chapters)
    user = f"""{spec_ctx}

【真相档案】
{truth_ctx or "无"}

【L0 圣经】
{_clip_text(bible, 9000)}

【L0.5 人物角色卡】
{characters}

【L2 大纲】
{_clip_text(outline, 12000)}

{l5_digest}

{l6_digest}

请执行 L6 后最终质量抽检。输出要求：
1. 第一行必须是「裁决：通过」或「裁决：返修」。
2. 本轮不改正文，只做最终门禁报告。
3. 重点检查：角色姓名/身份漂移、时间线倒序、章节边界错位、POV 合同、核心动机闭环、伏笔回收、结局闭环、英文/现代词混入、L6 是否擅自改了 L5 已通过事实。
4. 用「全书一致性」「样本章抽查」「风险章清单」「必修项」「建议项」五节输出。
5. 只有影响成品交付的硬伤才「返修」；单章局部文采、可更细腻、可更有画面感只放建议项。
6. 若返修，必修项必须按「第 N 章：问题 → 改法」列出，方便回到 L5/L6 定向处理。
"""
    r = _run_role(project_dir, role, user, "L6_FINAL_AUDIT",
                  model_override=payload.get("model", ""), max_tokens=6500)
    if r.get("ok"):
        r["verdict"] = _extract_final_verdict(r.get("text", ""))
    return r


def _final_repair_tasks_path(project_dir: str) -> str:
    return os.path.join(project_dir, "final_repair_tasks.json")


def _valid_chapter_ids(project_dir: str) -> set[int]:
    ids = set()
    for ch in _load_chapter_queue(project_dir):
        try:
            cid = int(ch.get("id") or 0)
            if cid:
                ids.add(cid)
        except Exception:
            continue
    return ids


def _chapter_ids_from_text(text: str, valid_ids: set[int]) -> list[int]:
    found = set()
    for m in re.finditer(r"第\s*(\d+)\s*章", text or ""):
        found.add(int(m.group(1)))
    for m in re.finditer(r"(?:chapters?|章(?:节)?)[：:\s\[]+([0-9、,，\s]+)", text or "", flags=re.I):
        for n in re.findall(r"\d+", m.group(1)):
            found.add(int(n))
    if valid_ids:
        found = {x for x in found if x in valid_ids}
    return sorted(found)


def _suspect_repair_chapters(text: str, evidence: str, valid_ids: set[int]) -> list[int]:
    """Prefer the chapter named after 'but/however' as the likely deviating side."""
    txt = f"{text or ''}\n{evidence or ''}"
    found = set()
    for m in re.finditer(r"(?:但|但是|然而|却)[^。；\n]{0,90}?第\s*(\d+)\s*章", txt):
        found.add(int(m.group(1)))
    if not found:
        for m in re.finditer(r"第\s*(\d+)\s*章[^。；\n]{0,50}?(?:实际文本明确|回忆显示|回忆场景中|复苏记忆中)", txt):
            found.add(int(m.group(1)))
    if valid_ids:
        found = {x for x in found if x in valid_ids}
    return sorted(found)


def _task_summary(text: str, fallback: str = "最终抽检返修") -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    cleaned = re.sub(r"^[-*]\s*", "", cleaned)
    cleaned = re.sub(r"^\[[Pp]\d\]\s*", "", cleaned)
    if not cleaned:
        return fallback
    if "：" in cleaned:
        head = cleaned.split("：", 1)[0]
    elif ":" in cleaned:
        head = cleaned.split(":", 1)[0]
    else:
        head = cleaned
    return head[:80] or fallback


def _add_final_repair_task(tasks: list[dict], seen: set[tuple], project_dir: str, chapter: int,
                           severity: str, source: str, summary: str, detail: str,
                           evidence: str = ""):
    if not chapter:
        return
    ch = _chapter_by_id(project_dir, chapter)
    normalized_summary = re.sub(r"^(?:truth\s*)?冲突[/：:]\s*", "", summary or "").strip()
    normalized_summary = normalized_summary or summary or "最终抽检返修"
    key = (chapter, normalized_summary)
    if key in seen:
        return
    seen.add(key)
    tasks.append({
        "id": f"FR-{chapter}-{len(tasks) + 1}",
        "chapter": chapter,
        "title": ch.get("title") or f"第{chapter}章",
        "severity": severity or "P1",
        "source": source or "final_audit",
        "summary": normalized_summary,
        "detail": (
            f"修复方向：以 L0/L2/人物档案和其它章节已确认事实为准；第 {chapter} 章只做消除该冲突的最小改动，"
            "不要把上游规则或无关章节改向另一边。\n\n" + (detail or summary or "")
        ),
        "evidence": evidence or "",
        "status": "open",
        "created_at": _now(),
    })


def _write_final_repair_task_files(project_dir: str, tasks: list[dict]):
    with open(_final_repair_tasks_path(project_dir), "w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)
    grouped = {}
    for task in tasks:
        grouped.setdefault(int(task.get("chapter") or 0), []).append(task)
    for cid, items in grouped.items():
        if not cid:
            continue
        lines = [f"# 第 {cid} 章最终抽检返修单", ""]
        for idx, task in enumerate(items, start=1):
            lines += [
                f"## {idx}. [{task.get('severity', 'P1')}] {task.get('summary', '')}",
                "",
                task.get("detail", ""),
            ]
            if task.get("evidence"):
                lines += ["", f"证据：{task.get('evidence')}"]
            lines.append("")
        with open(os.path.join(project_dir, f"L6_final_repair_ch{cid}.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines).strip() + "\n")


def final_repair_plan(project_dir: str, payload: dict) -> dict:
    """把最终抽检 / truth 冲突转成可执行的逐章返修队列。"""
    report = payload.get("report") or _read_stage_file(project_dir, "L6_final_audit.md")
    valid_ids = _valid_chapter_ids(project_dir)
    tasks = []
    seen = set()

    truth = truth_mod.load_truth(project_dir)
    for conflict in truth_mod.unresolved_conflicts(project_dir):
        chapters = _suspect_repair_chapters(
            conflict.get("value") or "",
            conflict.get("evidence") or "",
            valid_ids,
        ) or (conflict.get("chapters") or [])
        for cid in chapters:
            try:
                chapter_id = int(cid)
            except Exception:
                continue
            if valid_ids and chapter_id not in valid_ids:
                continue
            _add_final_repair_task(
                tasks, seen, project_dir, chapter_id,
                conflict.get("severity") or "P1",
                "truth_conflict",
                conflict.get("key") or "truth 冲突",
                conflict.get("value") or conflict.get("evidence") or "",
                conflict.get("evidence") or "",
            )

    for raw_line in (report or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if not (("第" in line and "章" in line) or re.search(r"\[[Pp]\d\]", line)):
            continue
        ids = _suspect_repair_chapters(line, "", valid_ids) or _chapter_ids_from_text(line, valid_ids)
        if not ids:
            continue
        sev_match = re.search(r"\[([Pp]\d)\]", line)
        severity = sev_match.group(1).upper() if sev_match else "P1"
        for cid in ids:
            _add_final_repair_task(
                tasks, seen, project_dir, cid, severity, "final_audit",
                _task_summary(line), line, "",
            )

    tasks.sort(key=lambda x: (int(x.get("chapter") or 0), x.get("severity", "P9"), x.get("summary", "")))
    try:
        _write_final_repair_task_files(project_dir, tasks)
    except Exception as e:
        return {"ok": False, "error": f"最终返修队列写入失败，已阻断：{e}"}

    lines = [f"最终抽检返修队列：共 {len(tasks)} 条。"]
    grouped = {}
    for task in tasks:
        grouped.setdefault(task["chapter"], []).append(task)
    for cid in sorted(grouped):
        labels = "；".join(f"[{t.get('severity','P1')}] {t.get('summary','')}" for t in grouped[cid])
        lines.append(f"- 第 {cid} 章：{labels}")
    if not tasks:
        lines.append("- 未解析到需要逐章返修的问题。若最终报告仍为返修，请人工检查报告格式。")
    return {
        "ok": True,
        "text": "\n".join(lines),
        "stage": "FINAL_REPAIR_PLAN",
        "model": "local-rule",
        "usage": {"input": 0, "output": 0},
        "cost": {"usd": 0.0, "cny": 0.0},
        "elapsed": 0.0,
        "final_repair_tasks": tasks,
        "truth_stats": _truth_stats(truth),
    }


def _final_repair_context(project_dir: str, ch_num: int, task_text: str) -> str:
    path = os.path.join(project_dir, f"L6_final_repair_ch{ch_num}.md")
    local = _read_stage_file(project_dir, f"L6_final_repair_ch{ch_num}.md")
    if task_text.strip():
        return task_text.strip()
    if local.strip():
        return local
    try:
        with open(_final_repair_tasks_path(project_dir), encoding="utf-8") as f:
            tasks = json.load(f)
        items = [t for t in tasks if int(t.get("chapter") or 0) == ch_num and t.get("status", "open") == "open"]
        if items:
            return "\n\n".join(f"[{t.get('severity','P1')}] {t.get('summary','')}\n{t.get('detail','')}\n证据：{t.get('evidence','')}" for t in items)
    except Exception:
        pass
    return _read_stage_file(project_dir, "L6_final_audit.md")


def _context_preview_token_estimate(text: str) -> int:
    """Cheap local estimate for UI observability, not billing."""
    raw = text or ""
    return max(0, int(len(raw) / 2.2))


def _context_artifact(project_dir: str, label: str, path: str, required: bool = False,
                      reason: str = "", max_chars: int = 0) -> dict:
    text = _read_stage_file(project_dir, path) if path else ""
    exists = bool(text.strip())
    included = exists
    return {
        "label": label,
        "path": path,
        "required": required,
        "included": included,
        "chars": len(text),
        "token_estimate": _context_preview_token_estimate(text),
        "reason": reason or ("已纳入上下文" if included else ("必需但缺失" if required else "文件不存在，已省略")),
        "preview": _clip_text(text, max_chars) if exists and max_chars > 0 else "",
    }


def _checker_item(check_id: str, name: str, category: str, ok: bool, severity: str,
                  message: str, detail: str = "", artifact: str = "", chapter: int = 0) -> dict:
    normalized = (severity or "P2").upper()
    return {
        "id": check_id,
        "name": name,
        "category": category,
        "ok": bool(ok),
        "severity": normalized if not ok else "OK",
        "message": message if message else ("通过" if ok else "未通过"),
        "detail": detail,
        "artifact": artifact,
        "chapter": chapter,
    }


def _context_checker(name: str, ok: bool, severity: str, message: str, detail: str = "") -> dict:
    return _checker_item(name, name, "context", ok, severity, message, detail)


def _checker_summary(checks: list[dict]) -> dict:
    summary = {"total": len(checks), "ok": 0, "p0": 0, "p1": 0, "p2": 0}
    for item in checks:
        if item.get("ok"):
            summary["ok"] += 1
            continue
        sev = (item.get("severity") or "P2").lower()
        if sev in ("p0", "p1", "p2"):
            summary[sev] += 1
    summary["blocking"] = summary["p0"] + summary["p1"]
    return summary


def _highest_checker_severity(items: list[tuple]) -> str:
    order = {"P0": 0, "P1": 1, "P2": 2}
    best = "P2"
    for item in items:
        sev = str(item[0] if item else "P2").upper()
        if order.get(sev, 9) < order.get(best, 9):
            best = sev
    return best


def _run_local_checkers(project_dir: str, action: str, ch_num: int = 0,
                        candidate_text: str = "", candidate_stage: str = "",
                        candidate_artifact: str = "") -> dict:
    """Reusable deterministic checks for preview, reports, and future queues."""
    action = _clean_config_text(action or "gen_chapter_expanded")
    checks = []

    spec_reason = _spec_required_block_reason(project_dir)
    checks.append(_checker_item(
        "spec_checker", "S0 规格检查", "spec", not spec_reason, "P0",
        spec_reason or "S0 规格字段完整", artifact="project_spec.json",
    ))

    if action.startswith(("gen_chapter", "review", "fix", "polish", "final")):
        gate_reason = _gate_block_reason(project_dir)
        checks.append(_checker_item(
            "gate_checker", "结构 Gate 检查", "gate", not gate_reason, "P0",
            gate_reason or "结构 gate 可放行", artifact="gate.json",
        ))

    if action in ("gen_chapter_draft", "gen_chapter_expanded", "review_chapter"):
        beats_reason = _beats_block_reason(project_dir)
        chapter_beats = _beats_for_chapter(project_dir, ch_num) if ch_num else _read_beats(project_dir)
        detail = "" if chapter_beats.strip() else "未匹配到当前章节拍；若是旧项目，请补 L2.7。"
        checks.append(_checker_item(
            "beat_checker", "L2.7 节拍检查", "beat", not beats_reason and bool(chapter_beats.strip()), "P1",
            beats_reason or "L2.7 已存在", detail, artifact="L2_7_beats.md", chapter=ch_num,
        ))

    if action == "review_chapter":
        l3_reason = _l3_completion_block_reason(project_dir)
        checks.append(_checker_item(
            "l3_completion_checker", "全书 L3 完成度", "chapter", not l3_reason, "P0",
            l3_reason or "全书 L3 已完成", artifact="chapters.json",
        ))

    if ch_num:
        if candidate_text.strip():
            chapter_text = candidate_text
            source_name = candidate_artifact or f"{candidate_stage or 'candidate'}_ch{ch_num}_candidate"
        else:
            chapter_text, source_name = _read_best_chapter(project_dir, ch_num)
        needs_existing_text = action.startswith(("review", "fix", "polish"))
        if not chapter_text.strip() and needs_existing_text:
            checks.append(_checker_item(
                "focus_chapter_source_checker", "目标章节来源", "chapter", False, "P0",
                f"第 {ch_num} 章缺少可检查的章节正文。", chapter=ch_num,
            ))
        elif chapter_text.strip():
            pollution = _artifact_pollution_issues(chapter_text, f"第 {ch_num} 章 {source_name}", report=False)
            checks.append(_checker_item(
                "artifact_pollution_checker", "正文污染检查", "artifact", not pollution, "P0",
                "未发现正文污染" if not pollution else "发现疑似正文污染",
                "；".join(pollution[:8]), artifact=source_name, chapter=ch_num,
            ))
            duplicate_issues = _previous_chapter_duplicate_issues(project_dir, ch_num, chapter_text)
            checks.append(_checker_item(
                "previous_chapter_duplicate_checker", "相邻章连续重复检查", "artifact",
                not duplicate_issues, "P1",
                "未发现与上一章的大段连续复制" if not duplicate_issues else "发现与上一章的大段连续复制",
                "；".join(duplicate_issues[:3]), artifact=source_name, chapter=ch_num,
            ))
            stage = candidate_stage or ("L3" if source_name.startswith("L3") else "L4")
            wc = _word_count_check(project_dir, chapter_text, stage)
            checks.append(_checker_item(
                "word_count_checker", "字数硬约束", "spec", bool(wc.get("ok")), "P0",
                f"有效字数 {wc.get('count', 0)} / 目标 {wc.get('min', 0)}-{wc.get('max', 0)}",
                source_name, artifact=source_name, chapter=ch_num,
            ))

    chapters = _load_chapter_queue(project_dir)
    foreshadowing_issues, foreshadowing_notes = _foreshadowing_audit(project_dir, chapters)
    if foreshadowing_issues:
        detail = "\n".join(f"[{sev}] {where}：{msg}" for sev, where, msg in foreshadowing_issues[:12])
        checks.append(_checker_item(
            "foreshadowing_checker", "伏笔生命周期", "foreshadowing", False,
            _highest_checker_severity(foreshadowing_issues),
            f"伏笔生命周期发现 {len(foreshadowing_issues)} 个问题",
            detail, artifact="foreshadowing.json",
        ))
    else:
        note_text = "；".join(foreshadowing_notes[:4])
        needs_attention = any(("为空" in note or "整段" in note) for note in foreshadowing_notes)
        checks.append(_checker_item(
            "foreshadowing_checker", "伏笔生命周期", "foreshadowing", not needs_attention,
            "P2", note_text or "伏笔生命周期未发现确定性问题",
            artifact="foreshadowing.json",
        ))

    local = consistency_audit(project_dir, {"stages": ["L3", "L4", "L5", "L6"]})
    if not local.get("ok", True):
        checks.append(_checker_item(
            "consistency_audit", "本地一致性闸", "cross_chapter", False, "P0",
            local.get("error") or "一致性闸执行失败", artifact="consistency_audit.md",
        ))
    else:
        checks.append(_checker_item(
            "consistency_audit", "本地一致性闸", "cross_chapter",
            local.get("verdict") != "返修", "P1",
            f"本地一致性闸：{local.get('verdict', '未知')}",
            _clip_text(local.get("text", ""), 900), artifact="consistency_audit.md",
        ))

    return {
        "action": action,
        "chapter": ch_num,
        "generated_at": _now(),
        "summary": _checker_summary(checks),
        "checks": checks,
    }


def _checker_report_markdown(report: dict) -> str:
    summary = report.get("summary") or {}
    lines = [
        "# Local Checker Report",
        "",
        f"- action: `{report.get('action', '')}`",
        f"- chapter: `{report.get('chapter', '')}`",
        f"- generated_at: `{report.get('generated_at', '')}`",
        (
            f"- summary: total `{summary.get('total', 0)}`, ok `{summary.get('ok', 0)}`, "
            f"P0 `{summary.get('p0', 0)}`, P1 `{summary.get('p1', 0)}`, P2 `{summary.get('p2', 0)}`"
        ),
    ]
    candidate = report.get("candidate") or {}
    if candidate:
        lines.extend([
            f"- candidate_stage: `{candidate.get('stage', '')}`",
            f"- candidate_artifact: `{candidate.get('artifact', '')}`",
            f"- candidate_size: `{candidate.get('chars', 0)}` chars · ~`{candidate.get('token_estimate', 0)}` tokens",
        ])
    lines.append("")
    grouped = {}
    for item in report.get("checks", []):
        grouped.setdefault(item.get("category") or "other", []).append(item)
    for category in sorted(grouped):
        lines.append(f"## {category}")
        for item in grouped[category]:
            mark = "OK" if item.get("ok") else item.get("severity", "WARN")
            suffix = ""
            if item.get("artifact"):
                suffix += f" · `{item.get('artifact')}`"
            if item.get("chapter"):
                suffix += f" · ch{item.get('chapter')}"
            lines.append(f"- [{mark}] {item.get('name', '')}: {item.get('message', '')}{suffix}")
            if item.get("detail"):
                detail = str(item.get("detail"))
                for line in detail.splitlines()[:10]:
                    lines.append(f"  - {line}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _context_preview_report(preview: dict) -> str:
    lines = [
        "# Context Preview / Local Checkers",
        "",
        f"- action: `{preview.get('action', '')}`",
        f"- chapter: `{preview.get('chapter', '')}`",
        f"- estimated tokens: `{preview.get('token_estimate', 0)}`",
        f"- artifacts: included `{preview.get('included_count', 0)}` / omitted `{preview.get('omitted_count', 0)}`",
        "",
        "## Included Artifacts",
    ]
    for item in preview.get("artifacts", []):
        mark = "IN" if item.get("included") else "OUT"
        req = "required" if item.get("required") else "optional"
        lines.append(
            f"- [{mark}] {item.get('label', '')} · `{item.get('path', '')}` · {req} · "
            f"{item.get('chars', 0)} chars · ~{item.get('token_estimate', 0)} tokens · {item.get('reason', '')}"
        )
    lines.extend(["", "## Local Checkers"])
    for item in preview.get("checkers", []):
        mark = "OK" if item.get("ok") else item.get("severity", "WARN")
        lines.append(f"- [{mark}] {item.get('name', '')}: {item.get('message', '')}")
        if item.get("detail"):
            lines.append(f"  - {item.get('detail')}")
    if preview.get("omitted"):
        lines.extend(["", "## Omitted"])
        for item in preview.get("omitted", []):
            lines.append(f"- {item.get('label', '')} · `{item.get('path', '')}` · {item.get('reason', '')}")
    return "\n".join(lines).strip() + "\n"


def context_preview(project_dir: str, payload: dict) -> dict:
    """P2 minimal context compiler/checker view: no model call, no content mutation."""
    action = _clean_config_text(payload.get("target_action") or payload.get("action") or "gen_chapter_expanded")
    ch_num = int(payload.get("chapter", 0) or 0)
    focus_ch = _chapter_by_id(project_dir, ch_num) if ch_num else {}
    artifacts = [
        _context_artifact(project_dir, "S0 project spec", "project_spec.json", True, "频道/题材/章节数/字数硬约束", 900),
        _context_artifact(project_dir, "L0 bible", "L0_bible.md", True, "世界、主线、规则与类型承诺", 900),
        _context_artifact(project_dir, "L0.5 characters", "L0_characters.md", True, "基础人物卡硬约束", 900),
        _context_artifact(project_dir, "L0.6 live characters", "L0_characters_live.md", False, "随 L3 增量出现的人物与互动", 900),
        _context_artifact(project_dir, "L2 outline", "L2_outline.md", True, "章节地图和 L2.5 坑清单", 900),
        _context_artifact(project_dir, "L2.7 beats", "L2_7_beats.md", action.startswith(("gen_chapter", "review", "fix", "polish")), "章节场景节拍骨架", 900),
        _context_artifact(project_dir, "structure gate", "gate.json", action.startswith(("gen_chapter", "review", "fix", "polish")), "结构门禁裁决与依赖指纹", 900),
        _context_artifact(project_dir, "truth archive", "truth.json", False, "已确认事实与冲突", 900),
        _context_artifact(project_dir, "world state", "world.json", False, "顶层世界规则，不随 truth 重建覆盖", 900),
        _context_artifact(project_dir, "foreshadowing state", "foreshadowing.json", False, "伏笔生命周期", 900),
    ]
    if ch_num:
        for stage in ("L3", "L4", "L5", "L6"):
            fname = f"{stage}_ch{ch_num}.md"
            artifacts.append(_context_artifact(
                project_dir, f"{stage} chapter {ch_num}", fname,
                required=(action.startswith("review") and stage == "L4") or (action.startswith("polish") and stage == "L5"),
                reason=f"第 {ch_num} 章 {stage} 正文候选来源", max_chars=700,
            ))
        artifacts.append(_context_artifact(
            project_dir, f"L5 review chapter {ch_num}", f"L5_ch{ch_num}_review.md",
            required=action.startswith("fix"), reason="L5 返工必改项来源", max_chars=700,
        ))

    checker_report_data = _run_local_checkers(project_dir, action, ch_num)
    checker_rows = checker_report_data.get("checks", [])

    included = [item for item in artifacts if item.get("included")]
    omitted = [item for item in artifacts if not item.get("included")]
    preview = {
        "action": action,
        "chapter": ch_num,
        "chapter_title": focus_ch.get("title") or "",
        "artifacts": artifacts,
        "omitted": omitted,
        "checkers": checker_rows,
        "checker_report": checker_report_data,
        "included_count": len(included),
        "omitted_count": len(omitted),
        "token_estimate": sum(int(item.get("token_estimate") or 0) for item in included),
        "generated_at": _now(),
    }
    report = _context_preview_report(preview)
    try:
        _write_stage_file(project_dir, "context_preview.md", report)
        _write_stage_file(project_dir, "context_preview.json", json.dumps(preview, ensure_ascii=False, indent=2))
    except Exception as e:
        return {"ok": False, "error": f"context preview 写入失败：{e}", "stage": "CONTEXT_PREVIEW"}
    return {
        "ok": True,
        "text": report,
        "stage": "CONTEXT_PREVIEW",
        "model": "local-rule",
        "provider": "local",
        "usage": {"input": 0, "output": 0},
        "cost": {"usd": 0.0, "cny": 0.0},
        "context_preview": preview,
        "artifact": "context_preview.md",
    }


def checker_report(project_dir: str, payload: dict) -> dict:
    """Standalone local checker report, shared with context_preview."""
    action = _clean_config_text(payload.get("target_action") or payload.get("action") or "review_chapter")
    ch_num = int(payload.get("chapter", 0) or 0)
    candidate_text = payload.get("candidate_text") or ""
    candidate_stage = _clean_config_text(payload.get("candidate_stage") or "")
    candidate_artifact = _clean_config_text(payload.get("candidate_artifact") or "")
    report_data = _run_local_checkers(
        project_dir, action, ch_num,
        candidate_text=candidate_text,
        candidate_stage=candidate_stage,
        candidate_artifact=candidate_artifact,
    )
    if candidate_text.strip():
        report_data["candidate"] = {
            "stage": candidate_stage,
            "artifact": candidate_artifact,
            "chars": len(candidate_text),
            "token_estimate": _context_preview_token_estimate(candidate_text),
        }
    report = _checker_report_markdown(report_data)
    try:
        _write_stage_file(project_dir, "checker_report.md", report)
        _write_stage_file(project_dir, "checker_report.json", json.dumps(report_data, ensure_ascii=False, indent=2))
    except Exception as e:
        return {"ok": False, "error": f"checker report 写入失败：{e}", "stage": "CHECKER_REPORT"}
    summary = report_data.get("summary") or {}
    verdict = "返修" if int(summary.get("blocking") or 0) > 0 else "通过"
    out = _local_result(report, "CHECKER_REPORT", verdict)
    out["provider"] = "local"
    out["checker_report"] = report_data
    out["artifact"] = "checker_report.md"
    return out


def _load_jsonl_records(path: str, limit: int = 3000) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except Exception:
        return []
    records = []
    for line in lines[-limit:]:
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            records.append(item)
    return records


def _candidate_records(project_dir: str) -> list[dict]:
    root = os.path.join(project_dir, "artifacts")
    try:
        dir_names = os.listdir(root)
    except Exception:
        return []
    items = []
    for dir_name in dir_names:
        m = re.match(r"^(L[56])_ch(\d+)$", dir_name)
        if not m:
            continue
        stage = m.group(1)
        chapter = int(m.group(2))
        manifest_path = os.path.join(root, dir_name, "manifest.json")
        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            continue
        for rec in manifest.get("candidates") or []:
            if not isinstance(rec, dict):
                continue
            p0 = int(rec.get("checker_p0") or 0)
            p1 = int(rec.get("checker_p1") or 0)
            p2 = int(rec.get("checker_p2") or 0)
            verdict = rec.get("checker_verdict") or ""
            rel_file = rec.get("file") or ""
            report_path = rec.get("checker_report_path") or ""
            items.append({
                "id": rec.get("id") or "",
                "stage": stage,
                "chapter": chapter,
                "ts": rec.get("ts") or "",
                "file": os.path.join("artifacts", dir_name, rel_file) if rel_file else "",
                "checker_verdict": verdict,
                "checker_p0": p0,
                "checker_p1": p1,
                "checker_p2": p2,
                "checker_report_path": os.path.join("artifacts", dir_name, report_path) if report_path else "",
                "model": rec.get("model") or "",
                "cost_cny": rec.get("cost_cny") or 0,
                "linked_issue": rec.get("linked_issue") or "",
                "risk": verdict in ("返修", "检查失败") or p0 + p1 > 0,
                "unverified": not verdict,
            })
    return sorted(items, key=lambda x: (x.get("chapter", 0), x.get("stage", ""), x.get("ts", "")))


def _batch_diagnosis_report_markdown(data: dict) -> str:
    s = data.get("summary") or {}
    lines = [
        "# Batch Diagnosis Report",
        "",
        f"- generated_at: `{data.get('generated_at', '')}`",
        f"- tasks: total `{s.get('tasks_total', 0)}`, failed `{s.get('tasks_failed', 0)}`, invalidated `{s.get('tasks_invalidated', 0)}`",
        f"- candidates: total `{s.get('candidates_total', 0)}`, risky `{s.get('candidates_risky', 0)}`, unverified `{s.get('candidates_unverified', 0)}`",
        "",
        "## Failed / Invalidated Tasks",
    ]
    failed = data.get("failed_tasks") or []
    if not failed:
        lines.append("- 无失败或失效任务。")
    else:
        for item in failed[:80]:
            lines.append(
                f"- [{item.get('status', '')}] {item.get('batch_action', '')} · {item.get('stage', '')} ch{item.get('chapter', '')}"
                f" · {item.get('error') or item.get('note') or '无错误详情'}"
            )
            if item.get("artifact"):
                lines.append(f"  - artifact: `{item.get('artifact')}`")

    lines.extend(["", "## Candidate Risks"])
    risks = data.get("risky_candidates") or []
    if not risks:
        lines.append("- 无 P0/P1 或返修候选风险。")
    else:
        for item in risks[:80]:
            lines.append(
                f"- [{item.get('checker_verdict') or '未判定'}] {item.get('stage')} ch{item.get('chapter')}"
                f" · P0 {item.get('checker_p0', 0)} / P1 {item.get('checker_p1', 0)} / P2 {item.get('checker_p2', 0)}"
                f" · `{item.get('file', '')}`"
            )
            if item.get("checker_report_path"):
                lines.append(f"  - report: `{item.get('checker_report_path')}`")

    lines.extend(["", "## Unverified Candidates"])
    unverified = data.get("unverified_candidates") or []
    if not unverified:
        lines.append("- 无未预检候选。")
    else:
        for item in unverified[:80]:
            lines.append(f"- {item.get('stage')} ch{item.get('chapter')} · `{item.get('file', '')}`")

    lines.extend(["", "## Suggested Order"])
    suggestions = data.get("suggestions") or []
    if suggestions:
        for item in suggestions:
            lines.append(f"- {item}")
    else:
        lines.append("- 暂无需要处理的批量风险。")
    return "\n".join(lines).strip() + "\n"


def batch_diagnosis_report(project_dir: str, payload: dict) -> dict:
    """Summarize scheduler failures and candidate precheck risks into one readable report."""
    tasks = _load_jsonl_records(os.path.join(project_dir, "tasks.jsonl"))
    latest = {}
    for item in tasks:
        key = item.get("task_id") or f"{item.get('batch_action','')}:ch{item.get('chapter', item.get('chapter_id', ''))}"
        latest[key] = item
    latest_tasks = list(latest.values())
    failed_statuses = {"failed", "invalidated", "blocked", "budget_blocked"}
    failed = [item for item in latest_tasks if str(item.get("status") or "") in failed_statuses]
    candidates = _candidate_records(project_dir)
    risky = [item for item in candidates if item.get("risk")]
    unverified = [item for item in candidates if item.get("unverified")]
    suggestions = []
    if failed:
        suggestions.append(f"先处理 {len(failed)} 个失败/失效任务；若集中在同一 action，优先检查 provider、预算或上游 gate。")
    if risky:
        p0_count = sum(1 for item in risky if int(item.get("checker_p0") or 0) > 0)
        suggestions.append(f"再处理 {len(risky)} 个风险候选，其中 P0 候选 {p0_count} 个；P0 候选不要接受，先看对应 .check.md。")
    if unverified:
        suggestions.append(f"有 {len(unverified)} 个旧候选未预检；建议重新生成候选或在接受前触发预检。")
    if not suggestions:
        suggestions.append("本轮批量任务和候选预检没有确定性硬伤，可继续人工 diff 或进入下一道质量闸。")
    data = {
        "generated_at": _now(),
        "summary": {
            "tasks_total": len(latest_tasks),
            "tasks_failed": sum(1 for item in failed if item.get("status") == "failed"),
            "tasks_invalidated": sum(1 for item in failed if item.get("status") == "invalidated"),
            "candidates_total": len(candidates),
            "candidates_risky": len(risky),
            "candidates_unverified": len(unverified),
        },
        "failed_tasks": sorted(failed, key=lambda x: (x.get("stage", ""), int(x.get("chapter") or x.get("chapter_id") or 0))),
        "risky_candidates": risky,
        "unverified_candidates": unverified,
        "suggestions": suggestions,
    }
    report = _batch_diagnosis_report_markdown(data)
    try:
        _write_stage_file(project_dir, "batch_diagnosis.md", report)
        _write_stage_file(project_dir, "batch_diagnosis.json", json.dumps(data, ensure_ascii=False, indent=2))
    except Exception as e:
        return {"ok": False, "error": f"批量归因报告写入失败：{e}", "stage": "BATCH_DIAGNOSIS"}
    out = _local_result(report, "BATCH_DIAGNOSIS", "完成")
    out["provider"] = "local"
    out["artifact"] = "batch_diagnosis.md"
    out["batch_diagnosis"] = data
    return out


def _safe_export_filename(text: str, fallback: str) -> str:
    name = re.sub(r'[\\/:*?"<>|]+', "_", text or "")
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    return name[:60].strip(" .") or fallback


def _chapter_l6_source_name(ch: dict) -> str:
    l6_path = str(ch.get("l6Path") or "").strip()
    if l6_path:
        return l6_path
    return f"L6_ch{int(ch.get('id') or 0)}.md"


def _chapter_txt_body(ch_num: int, title: str, raw: str) -> str:
    body = (raw or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = [line.strip() for line in body.split("\n") if line.strip()]
    first = lines[0] if lines else ""
    title_line = f"第{ch_num}章 {title}".strip()
    has_chapter_heading = bool(re.match(r"^第\s*[0-9一二三四五六七八九十百千零〇两]+\s*章", first))
    if not has_chapter_heading:
        body = title_line + "\n\n" + body if body else title_line
    return body.strip() + "\n"


def export_finished_txt(project_dir: str, payload: dict) -> dict:
    """Export the official L6 manuscript as one TXT file per chapter."""
    chapters = _load_chapter_queue(project_dir)
    if not chapters:
        return {"ok": False, "error": "找不到 chapters.json：无法确认成品章节顺序。请先初始化章节队列。", "stage": "EXPORT_TXT"}

    ordered = sorted(chapters, key=lambda ch: int(ch.get("id") or 0))
    missing = []
    export_items = []
    for ch in ordered:
        ch_num = int(ch.get("id") or 0)
        if ch_num <= 0:
            missing.append("未知编号")
            continue
        source = _chapter_l6_source_name(ch)
        text = _read_stage_file(project_dir, source)
        if not text.strip():
            missing.append(f"第 {ch_num} 章({source})")
            continue
        title = str(ch.get("title") or f"第{ch_num}章").strip()
        txt = _chapter_txt_body(ch_num, title, text)
        export_items.append({
            "chapter": ch_num,
            "title": title,
            "source": source,
            "text": txt,
            "word_count": _effective_word_count(txt),
            "sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest(),
        })
    if missing:
        shown = "、".join(missing[:20])
        suffix = "…" if len(missing) > 20 else ""
        return {
            "ok": False,
            "error": f"成品 TXT 导出被拦截：缺少正式 L6 成品文件 {shown}{suffix}。请先完成 L6 润色/终检返修。",
            "stage": "EXPORT_TXT",
        }

    stamp = _now().replace("-", "").replace(":", "").replace("T", "_")
    root = os.path.join(project_dir, "finished")
    export_dir = os.path.join(root, f"finished_{stamp}")
    try:
        os.makedirs(export_dir, exist_ok=False)
        total_words = 0
        files = []
        for item in export_items:
            ch_num = int(item["chapter"])
            fname = f"{ch_num:03d}_{_safe_export_filename(item['title'], f'ch{ch_num:03d}')}.txt"
            path = os.path.join(export_dir, fname)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(item["text"])
            os.replace(tmp, path)
            total_words += int(item["word_count"])
            files.append({
                "chapter": ch_num,
                "title": item["title"],
                "file": fname,
                "source": item["source"],
                "word_count": item["word_count"],
                "sha256": item["sha256"],
            })

        spec = _load_spec(project_dir)
        title = spec.get("title") or os.path.basename(project_dir.rstrip(os.sep)) or "NovelFactory Project"
        final_audit = _read_stage_file(project_dir, "L6_final_audit.md")
        final_verdict = _extract_final_verdict(final_audit) if final_audit.strip() else ""
        manifest = {
            "exported_at": _now(),
            "project_title": title,
            "chapter_count": len(files),
            "total_word_count": total_words,
            "source_stage": "L6",
            "final_audit_verdict": final_verdict,
            "files": files,
        }
        manifest_path = os.path.join(export_dir, "manifest.json")
        with open(manifest_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(manifest_path + ".tmp", manifest_path)

        readme_lines = [
            f"《{title}》成品 TXT 导出",
            "",
            f"导出时间：{manifest['exported_at']}",
            f"章节数量：{len(files)}",
            f"合计有效字数：{total_words}",
            f"来源阶段：L6",
        ]
        if final_verdict:
            readme_lines.append(f"最终抽检：{final_verdict}")
        readme_lines.extend(["", "章节文件："])
        for file in files:
            readme_lines.append(f"- {file['file']}（{file['word_count']} 字，来源 {file['source']}）")
        readme = "\n".join(readme_lines).strip() + "\n"
        with open(os.path.join(export_dir, "导出说明.txt"), "w", encoding="utf-8") as f:
            f.write(readme)

        report_lines = [
            "# 成品 TXT 导出",
            "",
            f"- 项目：{title}",
            f"- 导出目录：`{export_dir}`",
            f"- 章节数量：{len(files)}",
            f"- 合计有效字数：{total_words}",
            f"- 来源阶段：L6",
        ]
        if final_verdict:
            report_lines.append(f"- 最终抽检：{final_verdict}")
        report_lines.extend(["", "## 章节清单"])
        for file in files:
            report_lines.append(f"- `{file['file']}` · {file['word_count']} 字 · source `{file['source']}`")
        report = "\n".join(report_lines).strip() + "\n"
        _write_stage_file(project_dir, "finished_export_latest.md", report)
        _write_stage_file(project_dir, "finished_export_latest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    except Exception as e:
        return {"ok": False, "error": f"成品 TXT 导出写入失败：{e}", "stage": "EXPORT_TXT"}

    out = _local_result(report, "EXPORT_TXT", "完成")
    out["provider"] = "local"
    out["artifact"] = os.path.relpath(export_dir, project_dir)
    out["export_dir"] = export_dir
    out["manifest"] = manifest
    return out


def fix_final_repair_chapter(project_dir: str, payload: dict) -> dict:
    """最终抽检返修：按全书终检 / truth 冲突，最小改动修复单章 L6。"""
    gate_block = _gate_block_reason(project_dir)
    if gate_block:
        return {"ok": False, "error": gate_block, "blocked_by_gate": True}
    role = roster_mod.get_role(project_dir, "expand_writer") or roster_mod.get_role(project_dir, "polisher")
    probs = roster_mod.validate_card(role) if role else ["最终返修写手角色卡不存在"]
    if probs:
        return {"ok": False, "error": "最终返修写手未通过上岗校验：" + "；".join(probs)}
    ch_num = int(payload.get("chapter", 0) or 0)
    if not ch_num:
        return {"ok": False, "error": "缺章节编号"}
    chapter_text, source_name = _stage_file_text(project_dir, _chapter_by_id(project_dir, ch_num), "L6")
    if not chapter_text.strip():
        chapter_text, source_name = _stage_file_text(project_dir, _chapter_by_id(project_dir, ch_num), "L5")
    if not chapter_text.strip():
        chapter_text, source_name = _read_best_chapter(project_dir, ch_num)
    if not chapter_text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有可返修正文。"}
    task_text = _final_repair_context(project_dir, ch_num, payload.get("task", ""))
    if not task_text.strip():
        return {"ok": False, "error": f"第 {ch_num} 章没有最终抽检返修任务。"}
    bible = _read_stage_file(project_dir, "L0_bible.md")
    outline = _read_stage_file(project_dir, "L2_outline.md")
    characters, char_error = _ensure_characters(project_dir, bible, payload)
    if char_error:
        return {"ok": False, "error": char_error}
    spec = _load_spec(project_dir)
    _, l4_max = _range_values(spec, "l4_words", 8000, 10000)
    spec_ctx = _spec_context(project_dir, f"最终抽检第{ch_num}章返修")
    fact_lock = _chapter_fact_lock(project_dir, ch_num, characters, "最终抽检返修")
    neighbor = _chapter_neighbor_context(project_dir, ch_num)
    user = f"""{spec_ctx}

【最终抽检返修任务】
{task_text}

【真相档案】
{truth_mod.as_context(project_dir) or "无"}

【L0 圣经】
{_clip_text(bible, 9000)}

【L0.5/L0.6 人物档案】
{characters}

【L2 大纲】
{_clip_text(outline, 12000)}

{fact_lock}

{neighbor or "【相邻章节】暂无可用相邻章节正文。"}

【待返修正文 · 第 {ch_num} 章 · {source_name}】
{chapter_text}

请按最终抽检返修任务，输出完整第 {ch_num} 章 L6 修复稿。
要求：
1. 只输出修复后的完整章节正文，不要解释，不要代码围栏。
2. 只修复最终抽检指出的硬冲突；不要重写成另一章，不要新增设定。
3. 若冲突涉及跨章物理闭环（物件、血迹、伤口、信件载体、证据来源、空间动作），必须在本章内用具体动作和物理细节修正。
4. 必须保持 L0/L2/人物档案和相邻章节边界一致；不能把冲突转移到其它章节。
5. 保持既有文风和段落完整度，字数尽量不低于原文的 90%。
"""
    r = _run_role(project_dir, role, user, f"L6_FINAL_REPAIR_ch{ch_num}",
                  model_override=payload.get("model", ""), max_tokens=max(12000, int(l4_max * 1.3)))
    if r.get("ok"):
        pollution = _artifact_pollution_issues(r.get("text", ""), f"第 {ch_num} 章最终返修稿", report=False)
        if pollution:
            return {"ok": False, "error": "最终返修稿疑似污染，已拒绝落盘：" + "；".join(pollution[:5])}
        r["stage"] = f"L6_FINAL_REPAIR_ch{ch_num}"
    return r


def _extract_final_verdict(text: str) -> str:
    head = (text or "").strip()[:300].replace(" ", "")
    if "裁决：通过" in head or "裁决:通过" in head or head.startswith("通过"):
        return "通过"
    if "裁决：返修" in head or "裁决:返修" in head or "裁决：返工" in head or "裁决:返工" in head:
        return "返修"
    first = head.split("\n", 1)[0]
    if "返修" in first or "返工" in first or "必修" in first:
        return "返修"
    if "通过" in first:
        return "通过"
    return "未知"


def _log_cost(project_dir, stage, role, model, in_tok, out_tok, cny,
              provider: str = "", pricing_unknown: bool = False):
    """每次调用记一笔，append 到项目目录的 cost_log.jsonl（思路同生产 llm_cost_log）。"""
    if not project_dir:
        return
    try:
        os.makedirs(project_dir, exist_ok=True)
        rec = {"ts": _now(), "stage": stage, "role": role,
               "provider": provider,
               "model": model, "input": in_tok, "output": out_tok,
               "cny": round(cny, 4), "pricing_unknown": bool(pricing_unknown)}
        with open(os.path.join(project_dir, "cost_log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass   # 记账失败不阻断主流程


def _event_path(project_dir: str) -> str:
    return os.path.join(project_dir, "events.jsonl")


def _log_event(project_dir: str, action: str, payload: dict, out: dict, started_at: float):
    """v2 run ledger：轻量、append-only。写失败不阻断生成，但不再让长任务完全黑盒。"""
    if not project_dir:
        return
    try:
        os.makedirs(project_dir, exist_ok=True)
        ended_at = time.time()
        usage = out.get("usage") if isinstance(out, dict) else {}
        cost = out.get("cost") if isinstance(out, dict) else {}
        status = "ok" if out.get("ok") else "failed"
        if (out.get("blocked_by_gate") or out.get("blocked_by_spec") or out.get("blocked_by_l3") or
                out.get("blocked_by_l6") or out.get("blocked_by_beats")):
            status = "blocked"
        rec = {
            "event_id": f"{int(started_at * 1000)}-{os.getpid()}-{action}",
            "run_id": payload.get("run_id") or "",
            "ts_start": _iso_from_ts(started_at),
            "ts_end": _iso_from_ts(ended_at),
            "action": action,
            "stage": out.get("stage", ""),
            "chapter": payload.get("chapter", ""),
            "role": out.get("role", ""),
            "provider": out.get("provider", ""),
            "provider_label": out.get("provider_label", ""),
            "model": out.get("model", ""),
            "status": status,
            "elapsed": round(float(out.get("elapsed", ended_at - started_at) or (ended_at - started_at)), 2),
            "usage": usage if isinstance(usage, dict) else {},
            "cost": cost if isinstance(cost, dict) else {},
            "pricing_unknown": bool(out.get("pricing_unknown", False)),
            "word_count": out.get("word_count", None),
            "word_range": out.get("word_range", {}),
            "fallback_used": bool(out.get("fallback_used", False)),
            "fallback_from": out.get("fallback_from", ""),
            "fallback_summary": out.get("fallback_summary", ""),
            "fallback_attempts": out.get("fallback_attempts", []),
            "verdict": out.get("verdict", ""),
            "artifact": out.get("artifact", ""),
            "error": out.get("error", ""),
        }
        with open(_event_path(project_dir), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def probe_providers(payload: dict) -> dict:
    """轻量探测已配置 API：只请求极短 OK，不输出密钥。"""
    cfg = _load_config()
    providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    requested = payload.get("provider_ids") or list(providers.keys())
    lines = []
    results = []
    failures = 0
    checked = 0
    for provider_id in requested:
        profile = providers.get(provider_id)
        if not isinstance(profile, dict):
            continue
        if not profile.get("enabled", False):
            continue
        label = _clean_config_text(profile.get("label") or provider_id)
        t0 = time.time()
        prov = _provider(provider_id)
        if not prov.get("config_error"):
            prov["timeout"] = min(int(prov.get("timeout") or 45), 45)
        model = _resolve_model("", prov)
        if prov.get("config_error"):
            failures += 1
            lines.append(f"✗ {label}：{prov['config_error']}")
            results.append({
                "provider_id": provider_id, "label": label, "model": model,
                "kind": prov.get("kind", ""), "ok": False, "error": prov["config_error"],
                "elapsed": 0.0,
            })
            continue
        try:
            probe_tokens = 24
            resp = _call_model(
                prov,
                model,
                "你是 API 连通性探测器。只输出 OK。",
                "请只输出 OK，不要输出其它内容。",
                max_tokens=probe_tokens,
            )
            text = (resp.get("choices", [{}])[0].get("message", {}).get("content", "") or "").strip()
            elapsed = round(time.time() - t0, 2)
            checked += 1
            ok_hint = "OK" if text else "空响应"
            lines.append(f"✓ {label} / {model} / {prov.get('kind')}：{ok_hint}（{elapsed}s）")
            results.append({
                "provider_id": provider_id, "label": label, "model": model,
                "kind": prov.get("kind", ""), "ok": True, "error": "",
                "elapsed": elapsed,
            })
        except RuntimeError as e:
            message = str(e)
            failures += 1
            lines.append(f"✗ {label} / {model}：{message[:260]}")
            results.append({
                "provider_id": provider_id, "label": label, "model": model,
                "kind": prov.get("kind", ""), "ok": False,
                "error": message[:260], "elapsed": round(time.time() - t0, 2),
            })
        except urllib.error.HTTPError as e:
            failures += 1
            detail = e.read().decode("utf-8", "ignore")[:220]
            lines.append(f"✗ {label} / {model}：HTTP {e.code} {detail}")
            results.append({
                "provider_id": provider_id, "label": label, "model": model,
                "kind": prov.get("kind", ""), "ok": False,
                "error": f"HTTP {e.code} {detail}", "elapsed": round(time.time() - t0, 2),
            })
        except Exception as e:
            failures += 1
            lines.append(f"✗ {label} / {model}：{str(e)[:260]}")
            results.append({
                "provider_id": provider_id, "label": label, "model": model,
                "kind": prov.get("kind", ""), "ok": False,
                "error": str(e)[:260], "elapsed": round(time.time() - t0, 2),
            })
    if not lines:
        return {"ok": False, "text": "没有启用且可检测的 API provider。", "stage": "PROBE", "probe_results": []}
    summary = f"API 探测：成功 {checked}，失败 {failures}\n" + "\n".join(lines)
    return {"ok": failures == 0, "text": summary, "stage": "PROBE", "probe_results": results}


def main():
    started_at = time.time()
    raw = sys.stdin.read()
    try:
        req = json.loads(raw)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"输入不是合法 JSON：{e}"}, ensure_ascii=False))
        return
    action = req.get("action", "")
    project_dir = req.get("project_dir", "")
    payload = req.get("payload", {}) or {}

    try:
        if action == "ping":
            prov = _provider()
            if prov.get("config_error") and payload.get("check_provider"):
                out = {"ok": False, "error": prov["config_error"], "provider": prov.get("provider_id", prov["kind"]),
                       "model": prov.get("model", "")}
            else:
                out = {"ok": True, "msg": "engine alive", "provider": prov.get("provider_id", prov["kind"]),
                       "model": _resolve_model("", prov)}
        elif action == "probe_providers":
            out = probe_providers(payload)
        elif action == "research_market":
            out = research_market(project_dir, payload)
        elif action == "topic_research_get":
            out = topic_research_get(project_dir, payload)
        elif action == "generate_topic_candidates":
            out = generate_topic_candidates(project_dir, payload)
        elif action == "gen_bible":
            out = gen_bible(project_dir, payload)
        elif action == "gen_characters":
            out = gen_characters(project_dir, payload)
        elif action == "update_character_ledger":
            out = update_character_ledger(project_dir, payload)
        elif action == "rebuild_character_ledger":
            out = rebuild_character_ledger(project_dir, payload)
        elif action == "update_truth_from_chapter":
            out = update_truth_from_chapter(project_dir, payload)
        elif action == "rebuild_truth_from_chapters":
            out = rebuild_truth_from_chapters(project_dir, payload)
        elif action == "consistency_audit":
            out = consistency_audit(project_dir, payload)
        elif action == "context_preview":
            out = context_preview(project_dir, payload)
        elif action == "checker_report":
            out = checker_report(project_dir, payload)
        elif action == "batch_diagnosis_report":
            out = batch_diagnosis_report(project_dir, payload)
        elif action == "export_finished_txt":
            out = export_finished_txt(project_dir, payload)
        elif action == "state_get":
            out = state_get(project_dir, payload)
        elif action == "state_split_from_truth":
            out = state_split_from_truth(project_dir, payload)
        elif action == "gen_outline":
            out = gen_outline(project_dir, payload)
        elif action == "gen_beats":
            out = gen_beats(project_dir, payload)
        elif action == "review_structure":
            out = review_structure(project_dir, payload)
        elif action == "gen_chapter_draft":
            out = gen_chapter_draft(project_dir, payload)
        elif action == "gen_chapter_expanded":
            out = gen_chapter_expanded(project_dir, payload)
        elif action == "review_chapter":
            out = review_chapter(project_dir, payload)
        elif action == "fix_chapter":
            out = fix_chapter(project_dir, payload)
        elif action == "polish_chapter":
            out = polish_chapter(project_dir, payload)
        elif action == "final_quality_audit":
            out = final_quality_audit(project_dir, payload)
        elif action == "final_repair_plan":
            out = final_repair_plan(project_dir, payload)
        elif action == "fix_final_repair_chapter":
            out = fix_final_repair_chapter(project_dir, payload)
        elif action == "gate_override":
            out = gate_override(project_dir, payload)
        elif action == "rewrite_outline_block":
            out = rewrite_outline_block(project_dir, payload)
        elif action == "rewrite_outline_global":
            out = rewrite_outline_global(project_dir, payload)
        elif action == "roster_report":
            out = roster_mod.roster_report(project_dir)
        elif action == "roster_get":
            out = {"ok": True, "roster": roster_mod.load_roster(project_dir)}
        elif action == "roster_init":
            # 用默认花名册初始化（已存在则不覆盖）
            if not os.path.exists(roster_mod.roster_path(project_dir)):
                roster_mod.save_roster(project_dir, roster_mod.load_roster(project_dir))
            out = {"ok": True, "roster": roster_mod.load_roster(project_dir)}
        elif action == "truth_get":
            truth = truth_mod.load_truth(project_dir)
            out = {
                "ok": True,
                "truth": truth,
                "world": story_state_mod.load_world(project_dir),
                "foreshadowing": story_state_mod.load_foreshadowing(project_dir),
                "state_stats": story_state_mod.stats(project_dir, truth=truth),
                "text": truth_mod.as_context(project_dir),
            }
        elif action == "truth_add":
            f = truth_mod.add_fact(project_dir, payload.get("category", "other"),
                                   payload.get("key", ""), payload.get("value", ""),
                                   payload.get("source", ""), payload.get("chapters"))
            out = {"ok": True, "fact": f}
        else:
            out = {"ok": False, "error": f"未知 action：{action}"}
    except Exception as e:
        out = {"ok": False, "error": f"引擎执行 {action or '?'} 异常：{e}"}
    _log_event(project_dir, action, payload, out, started_at)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
