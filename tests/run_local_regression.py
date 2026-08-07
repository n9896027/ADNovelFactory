#!/usr/bin/env python3
"""Local regression checks that do not call remote models or spend API budget."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine" / "novel_engine.py"


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def ok(message: str) -> None:
    print(f"OK: {message}")


def run(cmd: list[str], *, input_text: str | None = None, env: dict[str, str] | None = None, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        cwd=ROOT,
        env=env,
        timeout=timeout,
    )


def engine_call(action: str, project_dir: pathlib.Path, payload: dict | None = None,
                env: dict[str, str] | None = None) -> dict:
    req = {
        "action": action,
        "project_dir": str(project_dir),
        "payload": payload or {},
    }
    proc = run(["python3", str(ENGINE)], input_text=json.dumps(req, ensure_ascii=False), env=env, timeout=90)
    if proc.returncode != 0:
        fail(f"engine {action} exited {proc.returncode}: {proc.stderr}")
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        fail(f"engine {action} returned no stdout; stderr={proc.stderr}")
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        fail(f"engine {action} returned bad JSON: {exc}; stdout={proc.stdout}; stderr={proc.stderr}")


def minimal_spec(title: str = "回归项目") -> dict:
    return {
        "title": title,
        "seed": "本地回归种子",
        "spec_fingerprint": "local-regression-spec",
        "audience_channel": "regression",
        "primary_genre": "test",
        "genre_tags": ["回归"],
        "tone_tags": ["稳定"],
        "target_total_words": 9000,
        "chapter_count": {"value": 3, "min": 3, "max": 3},
        "l3_words": {"min": 200, "max": 300},
        "l4_words": {"min": 400, "max": 600},
        "created_at": "2026-07-09T00:00:00Z",
    }


def write_json(path: pathlib.Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_action_contract() -> None:
    engine_text = (ROOT / "engine" / "novel_engine.py").read_text(encoding="utf-8")
    engine_actions = set(re.findall(r'(?:if|elif) action == "([^"]+)"', engine_text))
    swift_actions: set[str] = set()
    for path in (ROOT / "Sources" / "NovelFactory").glob("*.swift"):
        text = path.read_text(encoding="utf-8")
        swift_actions.update(re.findall(r'Engine\.call\(action:\s*"([^"]+)"', text))
    missing = sorted(swift_actions - engine_actions)
    if missing:
        fail(f"Swift calls actions not routed by engine: {missing}")
    ok(f"action contract: {len(swift_actions)} Swift actions are routed")


def qimao_rank_fixture() -> str:
    rows = []
    books = [
        ("900001", "山城旧事簿", "悬疑", "推理悬疑", "12.5", "万"),
        ("900002", "雨夜候车室", "都市", "都市生活", "9.8", "万"),
        ("900003", "长街灯火录", "现代言情", "总裁豪门", "76000", ""),
        ("900004", "第七码头", "科幻", "未来世界", "6.2", "万"),
        ("900005", "春山有信", "古代言情", "宫闱宅斗", "51000", ""),
    ]
    for rank, (book_id, title, category, subcategory, heat, unit) in enumerate(books, 1):
        rows.append(f'''<li class="rank-list-item">
          <a href="https://www.qimao.com/shuku/{book_id}/"><span class="rank-number">{rank}</span></a>
          <a href="https://www.qimao.com/shuku/{book_id}/" class="s-book-title">{title}</a>
          <span class="s-book-info"><a>测试作者{rank}</a><a>{category}</a><a>{subcategory}</a><em>连载中</em><em>{10 + rank}.5万字</em></span>
          <span class="s-book-intro">这段简介绝不能进入快照-{rank}</span>
          <span class="s-book-update"><a>最近更新 第{rank}章</a><em>2026-08-07 0{rank}:00:00</em></span>
          <span class="rank-tag"><em>上升</em></span>
          <em class="rank-num">{heat}</em><em class="rank-unit">{unit}</em>
        </li>''')
    return "<html><body><ul class=\"rank-list\">" + "".join(rows) + "</ul></body></html>"


def test_topic_research_metadata_boundary(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import topic_research

    project = tmp / "topic_research_project"
    project.mkdir()
    result = topic_research.collect(
        str(project), channel="boy", ranking="new", period="date", limit=5,
        scope="single", force=True, html_override=qimao_rank_fixture(),
    )
    snapshot = result["snapshot"]
    if len(snapshot.get("entries") or []) != 5 or snapshot["entries"][0]["title"] != "山城旧事簿":
        fail(f"topic metadata parser returned wrong entries: {snapshot.get('entries')}")
    if snapshot.get("stats", {}).get("sample_size") != 5:
        fail(f"topic statistics returned wrong sample size: {snapshot.get('stats')}")
    persisted = (project / "S-1_market_research.json").read_text(encoding="utf-8")
    report = (project / "S-1_market_research.md").read_text(encoding="utf-8")
    if "这段简介绝不能进入快照" in persisted + report or "s-book-intro" in persisted + report:
        fail("topic research persisted source blurb or raw HTML")
    try:
        topic_research.collect(str(project), channel="all", html_override=qimao_rank_fixture())
        fail("topic research accepted a non-allowlisted channel")
    except ValueError:
        pass
    matrix = topic_research.collect(
        str(project), channel="boy", ranking="new", period="date", limit=5,
        scope="channel", force=True, html_override=qimao_rank_fixture(),
    )["snapshot"]
    matrix_stats = matrix.get("stats") or {}
    if matrix_stats.get("source_count") != 8 or matrix_stats.get("observation_count") != 40:
        fail(f"topic matrix returned wrong source/observation counts: {matrix_stats}")
    if matrix_stats.get("sample_size") != 5 or matrix_stats.get("cross_list_books") != 5:
        fail(f"topic matrix did not deduplicate or count cross-list books: {matrix_stats}")
    if any(item.get("appearance_count") != 8 for item in matrix.get("entries") or []):
        fail("topic matrix lost per-book source appearances")
    old_snapshot = (project / "S-1_market_research.json").read_text(encoding="utf-8")
    queries = topic_research._collection_queries("boy", "new", "date", "channel")
    broken_pages = {
        topic_research._source_id(*query): (qimao_rank_fixture() if index == 0 else "<html></html>")
        for index, query in enumerate(queries)
    }
    try:
        topic_research.collect(
            str(project), channel="boy", scope="channel", limit=5, force=True,
            html_overrides=broken_pages,
        )
        fail("topic matrix accepted coverage below the safety threshold")
    except RuntimeError:
        pass
    if (project / "S-1_market_research.json").read_text(encoding="utf-8") != old_snapshot:
        fail("failed topic matrix overwrote the last valid snapshot")
    try:
        topic_research.collect(
            str(project), channel="boy", scope="unbounded", html_override=qimao_rank_fixture()
        )
        fail("topic research accepted an unbounded scope")
    except ValueError:
        pass
    persisted = (project / "S-1_market_research.json").read_text(encoding="utf-8")
    report = (project / "S-1_market_research.md").read_text(encoding="utf-8")
    if "这段简介绝不能进入快照" in persisted + report or "s-book-intro" in persisted + report:
        fail("topic matrix persisted source blurb or raw HTML")
    ok("topic research parses metadata, expands to a bounded matrix, and excludes source text")


def test_topic_candidate_regression(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine
    import topic_research

    home = tmp / "topic_home"
    config_dir = home / "ADNovelFactory"
    config_dir.mkdir(parents=True)
    env = os.environ.copy()
    env["HOME"] = str(home)
    write_json(config_dir / "engine_config.json", {
        "provider": "regression",
        "providers": {
            "regression": {
                "id": "regression", "label": "Regression", "kind": "regression",
                "enabled": True, "base_url": "", "default_model": "local-regression",
                "models_text": "local-regression", "api_key_service": "", "timeout": 30,
                "free_limited": False, "note": "local topic test",
            }
        },
        "agent_models": {
            "market_analyst": {"tier": "quality", "model_ref": "regression::local-regression"}
        },
    })
    project = tmp / "topic_candidate_project"
    project.mkdir()
    topic_research.collect(
        str(project), channel="boy", ranking="new", period="date", limit=5,
        scope="single", force=True, html_override=qimao_rank_fixture(),
    )
    out = engine_call("generate_topic_candidates", project, env=env)
    candidates = out.get("topic_candidates") or []
    if out.get("ok") is not True or len(candidates) != 3:
        fail(f"regression topic candidates failed: {out}")
    source_titles = {item["title"] for item in topic_research.load_snapshot(str(project))["entries"]}
    if any(item.get("title") in source_titles for item in candidates):
        fail("topic candidates copied a source ranking title")
    if not (project / "S-1_topic_candidates.json").exists() or not (project / "S-1_topic_candidates.md").exists():
        fail("validated topic candidates were not persisted")
    archive = json.loads((project / "S-1_topic_candidates.json").read_text(encoding="utf-8"))
    if archive.get("policy", {}).get("no_source_text_reproduction") is not True:
        fail("topic candidate archive lost its source-text boundary")
    concise = {
        "audience_channel": "male", "primary_genre": "xuanhuan",
        "genre_tags": ["system"], "tone_tags": ["悬疑"],
        "seed": "高武都市里的职业收容机制",
        "core_hook": "主角能够收容危险职业并提取其能力，但每次使用都会留下可追踪的异常痕迹。",
        "protagonist": "边缘学生", "contrast": "普通身份与危险能力的反差",
        "mechanism": "收容、解封、承担代价", "key_relationships": ["收容局调查员"],
        "opening_plan": ["第一章遭遇失控职业并被迫收容", "第二章使用能力解决危机并暴露痕迹", "第三章面对调查选择隐藏部分真相"],
        "differentiation": "以职业收容和证据追踪构成持续压力",
        "evidence": ["跨榜高武题材活跃"], "risks": ["榜单快照不能证明收益"], "confidence": "medium",
    }
    concise_raw = {"candidates": [
        dict(concise, title="雾城收容档案"),
        dict(concise, title="边关职业簿"),
        dict(concise, title="荒原禁职录"),
    ]}
    normalized, normalization_problems = novel_engine._sanitize_topic_candidates(concise_raw, {"entries": []})
    if normalization_problems or len(normalized) != 3 or any(len(item["seed"]) < 35 for item in normalized):
        fail(f"concise but valid topic seeds were not normalized: {normalization_problems} / {normalized}")
    malformed = {"candidates": [dict(concise, title="缺章候选", opening_plan=["只有一章"])]}
    _, malformed_problems = novel_engine._sanitize_topic_candidates(malformed, {"entries": []})
    if not any("opening_plan" in item for item in malformed_problems):
        fail(f"topic validation did not report the precise missing field: {malformed_problems}")
    ok("topic analyst produces validated candidates and normalizes concise local-model seeds")


def test_terminal_failed_batch_requires_manual_resume() -> None:
    source = (ROOT / "Sources" / "NovelFactory" / "AppModel.swift").read_text(encoding="utf-8")
    if '(state.status == "failed" && state.running > 0)' not in source:
        fail("terminal failed scheduler batches may auto-resume on app launch")
    if '["running", "failed", "provider_overloaded"].contains(state.status)' in source:
        fail("legacy unconditional failed-batch auto-resume is still present")
    ok("terminal failed scheduler batches require manual resume")


def test_l5_reaudit_uses_current_chapter_state() -> None:
    source = (ROOT / "Sources" / "NovelFactory" / "AppModel.swift").read_text(encoding="utf-8")
    expected = 'if batchAction == "batch_l5_review" {\n                return true\n            }'
    if expected not in source:
        fail("L5 re-review candidates may still be skipped by stale succeeded scheduler tasks")
    ok("L5 re-review always runs current fixed/expanded candidates")


def test_gate_blocks_chapter_generation(tmp: pathlib.Path) -> None:
    project = tmp / "gate_block_project"
    project.mkdir()
    write_json(project / "project_spec.json", minimal_spec("Gate Block"))
    (project / "L0_bible.md").write_text("圣经\n", encoding="utf-8")
    (project / "L0_characters.md").write_text("人物卡\n", encoding="utf-8")
    (project / "L2_outline.md").write_text("第1章：测试\n", encoding="utf-8")
    write_json(project / "gate.json", {
        "verdict": "打回",
        "report": "裁决：打回\n必改项：测试阻断",
        "outline_sha256": "bad",
        "bible_sha256": "bad",
        "characters_sha256": "bad",
        "spec_fingerprint": "local-regression-spec",
    })
    out = engine_call("gen_chapter_draft", project, {"chapter": 1})
    if out.get("ok") is not False or not out.get("blocked_by_gate"):
        fail(f"gate did not block chapter generation: {out}")
    ok("gate blocks L3 generation")


def test_export_requires_l6(tmp: pathlib.Path) -> None:
    project = tmp / "export_project"
    project.mkdir()
    write_json(project / "project_spec.json", minimal_spec("Export Block"))
    write_json(project / "chapters.json", [
        {"id": 1, "title": "第一章", "status": "L5质检", "l6Path": None},
        {"id": 2, "title": "第二章", "status": "L5质检", "l6Path": None},
    ])
    out = engine_call("export_finished_txt", project, {})
    if out.get("ok") is not False or "缺少正式 L6" not in out.get("error", ""):
        fail(f"export did not require official L6 files: {out}")
    ok("export blocks when official L6 files are missing")


def test_export_finished_txt_success(tmp: pathlib.Path) -> None:
    project = tmp / "export_success_project"
    project.mkdir()
    repaired = project / "repaired"
    repaired.mkdir()
    write_json(project / "project_spec.json", minimal_spec("导出回归书"))
    write_json(project / "chapters.json", [
        {"id": 1, "title": "开端", "status": "L6成品", "l6Path": None},
        {"id": 2, "title": "转折/测试", "status": "L6成品", "l6Path": "repaired/L6_ch2_final.md"},
    ])
    (project / "L6_ch1.md").write_text("这里是第一章正式成品。人物行动清楚，事件闭合。\n", encoding="utf-8")
    (repaired / "L6_ch2_final.md").write_text("第2章 转折/测试\n\n这里是第二章终检返修后的正式成品。\n", encoding="utf-8")
    (project / "L6_final_audit.md").write_text("裁决：通过\n\n终检通过。\n", encoding="utf-8")

    out = engine_call("export_finished_txt", project, {})
    if out.get("ok") is not True:
        fail(f"export should succeed when all official L6 files exist: {out}")
    export_dir = pathlib.Path(out.get("export_dir", ""))
    if not export_dir.is_dir():
        fail(f"export_dir was not created: {out}")
    manifest_path = export_dir / "manifest.json"
    readme_path = export_dir / "导出说明.txt"
    if not manifest_path.exists() or not readme_path.exists():
        fail(f"export did not write manifest/readme under {export_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("chapter_count") != 2 or manifest.get("project_title") != "导出回归书":
        fail(f"manifest basic fields are wrong: {manifest}")
    if manifest.get("final_audit_verdict") != "通过":
        fail(f"final audit verdict was not carried into manifest: {manifest}")
    files = manifest.get("files") or []
    if [item.get("source") for item in files] != ["L6_ch1.md", "repaired/L6_ch2_final.md"]:
        fail(f"manifest did not preserve L6 sources: {files}")
    txt_files = sorted(p.name for p in export_dir.glob("*.txt") if p.name != "导出说明.txt")
    if txt_files != ["001_开端.txt", "002_转折_测试.txt"]:
        fail(f"exported TXT filenames are wrong: {txt_files}")
    ch1 = (export_dir / "001_开端.txt").read_text(encoding="utf-8")
    if not ch1.startswith("第1章 开端\n\n"):
        fail(f"chapter heading was not inserted for heading-less L6 text: {ch1[:80]}")
    ch2 = (export_dir / "002_转折_测试.txt").read_text(encoding="utf-8")
    if not ch2.startswith("第2章 转折/测试\n\n"):
        fail(f"existing chapter heading should be preserved: {ch2[:80]}")
    latest = json.loads((project / "finished_export_latest.json").read_text(encoding="utf-8"))
    if latest.get("chapter_count") != 2:
        fail(f"latest export manifest was not persisted to project root: {latest}")
    ok("export writes finished TXT folder, manifest, readme, and latest report")


def test_project_index_migrates_legacy_and_scans(tmp: pathlib.Path) -> None:
    home = tmp / "home"
    legacy_root = home / "NovelFactory"
    new_project_root = home / "ADNovelFactory" / "projects"
    legacy_root.mkdir(parents=True)
    (new_project_root / "scanned").mkdir(parents=True)
    write_json(new_project_root / "scanned" / "project_spec.json", minimal_spec("Scanned Project"))
    write_json(legacy_root / "projects_index.json", [
        {
            "id": "legacy",
            "title": "Legacy Project",
            "seed": "legacy seed",
            "progress": "结构打回",
            "updatedAt": "2026-07-08T00:00:00Z",
        }
    ])

    source = tmp / "check_project_index.swift"
    fake_config = tmp / "FakeConfig.swift"
    fake_home = str(home).replace("\\", "\\\\").replace('"', '\\"')
    fake_config.write_text(
        f"""
import Foundation

enum Config {{
    static var home: String {{ "{fake_home}" }}
    static var projectsRoot: String {{
        let dir = home + "/ADNovelFactory/projects"
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        return dir
    }}
}}
""",
        encoding="utf-8",
    )
    source.write_text(
        """
import Foundation

@main
struct CheckProjectIndex {
    static func main() {
        let entries = ProjectIndex.shared.load()
        for entry in entries {
            print("\\(entry.id)|\\(entry.title)|\\(entry.progress.rawValue)")
        }
    }
}
""",
        encoding="utf-8",
    )
    binary = tmp / "check_project_index"
    compile_proc = run([
        "swiftc",
        str(fake_config),
        str(ROOT / "Sources" / "NovelFactory" / "ProjectIndex.swift"),
        str(source),
        "-o",
        str(binary),
    ], timeout=120)
    if compile_proc.returncode != 0:
        fail(f"project index helper did not compile: {compile_proc.stderr}")
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["NSHomeDirectory"] = str(home)
    proc = run([str(binary)], env=env, timeout=30)
    if proc.returncode != 0:
        fail(f"project index helper failed: {proc.stderr}")
    output = proc.stdout
    if "legacy|Legacy Project|结构打回" not in output or "scanned|Scanned Project|S0规格" not in output:
        fail(f"project index did not merge legacy+scan correctly:\n{output}")
    merged = home / "ADNovelFactory" / "projects_index.json"
    if not merged.exists():
        fail("project index load did not persist merged ADNovelFactory index")
    ok("project index merges legacy index and scans ADNovelFactory/projects")


def test_provider_surface_is_constrained(tmp: pathlib.Path) -> None:
    home = tmp / "provider_home"
    config_dir = home / "ADNovelFactory"
    config_dir.mkdir(parents=True)
    env = os.environ.copy()
    env["HOME"] = str(home)

    write_json(config_dir / "engine_config.json", {
        "provider": "dianli",
        "providers": {
            "dianli": {
                "id": "dianli",
                "label": "Legacy Dianli",
                "kind": "openai",
                "enabled": True,
                "base_url": "https://aigc.dianlichina.com.cn/v1",
                "default_model": "gpt-5-mini",
                "models_text": "gpt-5-mini",
                "api_key_service": "LegacyDianli",
                "timeout": 30,
                "free_limited": False,
                "note": "legacy provider should be rejected",
            }
        },
    })
    rejected = engine_call("ping", tmp, {"check_provider": True}, env=env)
    if rejected.get("ok") is not False or "只支持 NorthDipper" not in rejected.get("error", ""):
        fail(f"legacy provider was not rejected clearly: {rejected}")

    write_json(config_dir / "engine_config.json", {
        "provider": "regression",
        "providers": {
            "regression": {
                "id": "regression",
                "label": "Regression",
                "kind": "regression",
                "enabled": True,
                "base_url": "",
                "default_model": "local-regression",
                "models_text": "local-regression",
                "api_key_service": "",
                "timeout": 30,
                "free_limited": False,
                "note": "local test provider",
            }
        },
    })
    regression = engine_call("ping", tmp, {"check_provider": True}, env=env)
    if regression.get("ok") is not True or regression.get("provider") != "regression":
        fail(f"regression provider should remain available for local tests: {regression}")
    ok("provider surface rejects legacy providers and keeps regression test channel")


def test_missing_provider_key_does_not_expose_credential_identifiers(tmp: pathlib.Path) -> None:
    home = tmp / "credential_error_home"
    config_dir = home / "ADNovelFactory"
    config_dir.mkdir(parents=True)
    project = tmp / "credential_error_project"
    project.mkdir()
    env = os.environ.copy()
    env["HOME"] = str(home)
    provider_id = "northdipper_secret_service_probe"
    service_name = "RegressionCredentialServiceMustNotLeak"
    env_name = "NOVELFACTORY_NORTHDIPPER_SECRET_SERVICE_PROBE_API_KEY"
    env.pop(env_name, None)
    write_json(config_dir / "engine_config.json", {
        "provider": provider_id,
        "providers": {
            provider_id: {
                "id": provider_id,
                "label": "NorthDipper regression channel",
                "kind": "openai",
                "enabled": True,
                "base_url": "https://northdipper.ai/v1",
                "default_model": "deepseek-v4-flash",
                "models_text": "deepseek-v4-flash",
                "api_key_service": service_name,
                "timeout": 30,
            }
        },
    })

    result = engine_call("ping", project, {"check_provider": True}, env=env)
    serialized = json.dumps(result, ensure_ascii=False)
    event_text = (project / "events.jsonl").read_text(encoding="utf-8")
    if result.get("ok") is not False or "缺少 API Key" not in result.get("error", ""):
        fail(f"missing provider key did not return a useful error: {result}")
    if service_name in serialized or env_name in serialized or service_name in event_text or env_name in event_text:
        fail("credential storage identifiers leaked into engine output or event ledger")
    ok("missing provider key errors do not expose credential storage identifiers")


def test_multi_northdipper_config_serializes(tmp: pathlib.Path) -> None:
    source = tmp / "check_provider_config.swift"
    source.write_text(
        """
import Foundation

@main
struct CheckProviderConfig {
    static func main() throws {
        let json = \"\"\"
        {
          "provider": "northdipper_2",
          "providers": {
            "northdipper": {
              "id": "northdipper",
              "label": "NorthDipper 主通道",
              "kind": "openai",
              "enabled": true,
              "base_url": "https://northdipper.ai/v1",
              "default_model": "deepseek-v4-flash",
              "models_text": "deepseek-v4-flash, deepseek-v4-pro\\\\nqwen/qwen3.7-plus",
              "api_key_service": "NovelFactoryNorthDipperAPIKey",
              "timeout": 600,
              "free_limited": false,
              "note": "primary"
            },
            "northdipper_2": {
              "id": "northdipper_2",
              "label": "NorthDipper 通道 2",
              "kind": "openai",
              "enabled": true,
              "base_url": "https://northdipper.ai/v1",
              "default_model": "google/gemini-3.1-pro-preview",
              "models_text": "google/gemini-3.1-pro-preview， moonshotai/kimi-k2.7-code-highspeed\\\\nqwen/qwen3.7-plus",
              "api_key_service": "NovelFactoryNorthDipperAPIKey_2",
              "timeout": 1200,
              "free_limited": false,
              "note": "second"
            }
          },
          "agent_models": {
            "architect": {
              "tier": "quality",
              "model_ref": "northdipper_2::google/gemini-3.1-pro-preview"
            },
            "draft_writer": {
              "tier": "fast",
              "model_ref": "northdipper::deepseek-v4-flash"
            }
          }
        }
        \"\"\"
        let data = Data(json.utf8)
        let decoded = try JSONDecoder().decode(EngineConfigFile.self, from: data)
        guard decoded.provider == "northdipper_2" else { throw CheckError("provider not preserved") }
        guard let providers = decoded.providers,
              let primary = providers["northdipper"],
              let second = providers["northdipper_2"] else {
            throw CheckError("providers missing")
        }
        let primaryModels = primary.modelNames
        guard primaryModels == ["deepseek-v4-flash", "deepseek-v4-pro", "qwen/qwen3.7-plus"] else {
            throw CheckError("primary models parsed incorrectly: \\(primaryModels)")
        }
        let secondModels = second.modelNames
        guard secondModels == ["google/gemini-3.1-pro-preview", "moonshotai/kimi-k2.7-code-highspeed", "qwen/qwen3.7-plus"] else {
            throw CheckError("second models parsed incorrectly: \\(secondModels)")
        }
        guard second.apiKeyService == "NovelFactoryNorthDipperAPIKey_2" else {
            throw CheckError("second keychain service lost")
        }
        guard decoded.agentModels?["architect"]?.modelRef == "northdipper_2::google/gemini-3.1-pro-preview" else {
            throw CheckError("agent model ref lost")
        }
        let encoded = try JSONEncoder().encode(decoded)
        let roundTrip = try JSONDecoder().decode(EngineConfigFile.self, from: encoded)
        guard roundTrip.providers?["northdipper_2"]?.apiKeyService == "NovelFactoryNorthDipperAPIKey_2" else {
            throw CheckError("roundtrip keychain service lost")
        }
        guard roundTrip.agentModels?["architect"]?.modelRef == "northdipper_2::google/gemini-3.1-pro-preview" else {
            throw CheckError("roundtrip model ref lost")
        }
        print("OK multi northdipper config")
    }
}

struct CheckError: Error, CustomStringConvertible {
    let description: String
    init(_ description: String) { self.description = description }
}
""",
        encoding="utf-8",
    )
    binary = tmp / "check_provider_config"
    compile_proc = run([
        "swiftc",
        str(ROOT / "Sources" / "NovelFactory" / "ProjectSpec.swift"),
        str(ROOT / "Sources" / "NovelFactory" / "Models.swift"),
        str(source),
        "-o",
        str(binary),
    ], timeout=120)
    if compile_proc.returncode != 0:
        fail(f"provider config helper did not compile: {compile_proc.stderr}")
    proc = run([str(binary)], timeout=30)
    if proc.returncode != 0:
        fail(f"provider config helper failed: stdout={proc.stdout} stderr={proc.stderr}")
    if "OK multi northdipper config" not in proc.stdout:
        fail(f"provider config helper returned unexpected output: {proc.stdout}")
    ok("multi NorthDipper config parses model lists and roundtrips agent refs")


def test_gen_beats_resumes_partial_batches(tmp: pathlib.Path) -> None:
    home = tmp / "beats_home"
    config_dir = home / "ADNovelFactory"
    config_dir.mkdir(parents=True)
    env = os.environ.copy()
    env["HOME"] = str(home)
    write_json(config_dir / "engine_config.json", {
        "provider": "regression",
        "providers": {
            "regression": {
                "id": "regression",
                "label": "Regression",
                "kind": "regression",
                "enabled": True,
                "base_url": "",
                "default_model": "local-regression",
                "models_text": "local-regression",
                "api_key_service": "",
                "timeout": 30,
                "free_limited": False,
                "note": "local test provider",
            }
        },
        "agent_models": {
            "architect": {"tier": "fast", "model_ref": "regression::local-regression"}
        },
    })

    project = tmp / "beats_project"
    project.mkdir()
    spec = minimal_spec("Beats Resume")
    spec["chapter_count"] = {"value": 5, "min": 5, "max": 5}
    spec["mode"] = "regression"
    write_json(project / "project_spec.json", spec)
    bible = "圣经：林澈按证据推进。"
    chars = "人物卡：林澈，巡检员，目标是查清异常记录。"
    outline = "\n".join([
        "# 【L2 章节地图】",
        "| 章次 | 章名 | 剧情 |",
        "| --- | --- | --- |",
        *[f"| {i} | 回声记录 | 第{i}章线索推进 |" for i in range(1, 6)],
    ])
    (project / "L0_bible.md").write_text(bible, encoding="utf-8")
    (project / "L0_characters.md").write_text(chars, encoding="utf-8")
    (project / "L2_outline.md").write_text(outline, encoding="utf-8")
    gate = engine_call("gate_override", project, {"note": "local regression"}, env=env)
    if gate.get("ok") is not True:
        fail(f"gate override failed for beats resume test: {gate}")

    first = engine_call("gen_beats", project, {
        "batch_size": 2, "max_batches": 1, "compact_response": True,
    }, env=env)
    if first.get("ok") is not True or first.get("partial") is not True:
        fail(f"first beats batch should be partial ok: {first}")
    if first.get("completed_chapters") != 2 or first.get("remaining_chapters") != 3:
        fail(f"first beats progress wrong: {first}")
    if first.get("text") is not None:
        fail("compact beats response should not return the growing full manuscript")
    parts_dir = project / "L2_7_beats.parts"
    if len(list(parts_dir.glob("*.md"))) != 1 or (project / "L2_7_beats.md").exists():
        fail("one atomic beats shard should exist before final beats file")
    state = json.loads((project / "L2_7_beats_state.json").read_text(encoding="utf-8"))
    if state.get("next_chapter") != 3 or state.get("completed_chapters") != 2:
        fail(f"beats state should point at chapter 3: {state}")

    # Simulate the old app's single growing partial file, then verify the new shard loader migrates it.
    legacy_part = next(parts_dir.glob("*.md"))
    legacy_part.rename(project / "L2_7_beats.partial.md")
    parts_dir.rmdir()
    (project / "L2_7_beats_state.json").unlink()

    second = engine_call("gen_beats", project, {
        "batch_size": 2, "max_batches": 2, "parallel_batches": 2,
    }, env=env)
    if second.get("ok") is not True or second.get("partial") is not False:
        fail(f"parallel beats batches should complete final file: {second}")
    if second.get("completed_chapters") != 5 or second.get("remaining_chapters") != 0:
        fail(f"parallel beats progress wrong: {second}")
    final_path = project / "L2_7_beats.md"
    if not final_path.exists() or parts_dir.exists() or (project / "L2_7_beats_state.json").exists():
        fail("final beats file should replace all resumable shards and progress state")
    final_text = final_path.read_text(encoding="utf-8")
    missing = [str(i) for i in range(1, 6) if f"第 {i} 章" not in final_text]
    if missing:
        fail(f"final beats missing chapters: {missing}\n{final_text}")
    ok("gen_beats migrates legacy partials, runs bounded parallel shards, and finalizes without reruns")


def test_beat_numeric_fact_guard() -> None:
    script = r'''
import json
import sys
sys.path.insert(0, "engine")
import novel_engine as engine

source = "初始怨气值100；林夜用100冥币交易；每印100万冥币积累1点阴气。"
allowed = "第 5 章《首笔交易：冥币换阳物》\n获得 100 点初始怨气值；拿出 100 元面额的冥币；积累 1 点阴气。"
invented = "消耗 10 点初始怨气值；余额剩余 90 点怨气值；印出 1000 元面额的冥币；当前怨气值为零。"
print(json.dumps({
    "allowed": engine._beat_batch_local_issues(allowed, source),
    "invented": engine._beat_batch_local_issues(invented, source),
    "future": engine._beat_batch_local_issues(
        "林夜做出决定：不去见苏清雪。",
        "苏清雪正打电话约林夜见面。",
        "林夜决定不去见苏清雪，而是赶往城市边缘的废弃医院。",
    ),
}, ensure_ascii=False))
'''
    proc = run(["python3", "-c", script])
    if proc.returncode != 0:
        fail(f"beat numeric guard probe failed: {proc.stderr}")
    result = json.loads(proc.stdout)
    if result["allowed"]:
        fail(f"beat numeric guard rejected sourced values: {result['allowed']}")
    joined = "；".join(result["invented"])
    for expected in ("10 点初始怨气值", "90 点怨气值", "1000 元面额的冥币", "怨气值为零"):
        if expected not in joined:
            fail(f"beat numeric guard missed invented value: {expected}; got {joined}")
    if not any("提前写入后续章节动作" in item for item in result["future"]):
        fail(f"beat future guard missed premature action: {result['future']}")
    ok("beat numeric guard catches spaced and qualified invented values")


def test_provider_fallback_stays_in_scope() -> None:
    script = r'''
import json
import sys
sys.path.insert(0, "engine")
import novel_engine as engine

cfg = {
    "provider": "northdipper",
    "providers": {
        "northdipper": {"enabled": True, "kind": "openai", "default_model": "remote-a", "models_text": "remote-a"},
        "northdipper_2": {"enabled": True, "kind": "openai", "default_model": "remote-b", "models_text": "remote-b"},
        "mlx": {"enabled": True, "kind": "mlx", "default_model": "local", "models_text": "local"},
        "regression": {"enabled": True, "kind": "regression", "default_model": "fixture", "models_text": "fixture"},
    },
}
same_model_cfg = json.loads(json.dumps(cfg))
same_model_cfg["providers"]["northdipper_2"]["models_text"] = "vendor/remote-a,remote-b"
print(json.dumps({
    "remote": engine._role_candidate_refs(cfg, "northdipper_2::remote-b", "default"),
    "local": engine._role_candidate_refs(cfg, "mlx::local", "default"),
    "regression": engine._role_candidate_refs(cfg, "regression::fixture", "default"),
    "same_model": engine._role_candidate_refs(same_model_cfg, "northdipper::remote-a", "default"),
}))
'''
    proc = run(["python3", "-c", script])
    if proc.returncode != 0:
        fail(f"provider fallback scope probe failed: {proc.stderr}")
    result = json.loads(proc.stdout)
    remote_refs = [item[0] for item in result["remote"]]
    local_refs = [item[0] for item in result["local"]]
    regression_refs = [item[0] for item in result["regression"]]
    if any(ref.startswith("mlx::") or ref.startswith("regression::") for ref in remote_refs):
        fail(f"remote fallback crossed provider scope: {remote_refs}")
    if local_refs != ["mlx::local"]:
        fail(f"local fallback escaped MLX scope: {local_refs}")
    if regression_refs != ["regression::fixture"]:
        fail(f"regression fallback escaped fixture scope: {regression_refs}")
    same_refs = [item[0] for item in result["same_model"]]
    if "northdipper_2::vendor/remote-a" not in same_refs:
        fail(f"remote fallback missed same model with provider namespace: {same_refs}")
    ok("provider fallback never crosses remote, MLX, and regression scopes")


def test_remote_provider_requires_https_and_same_origin_redirects() -> None:
    script = r'''
import json
import sys
sys.path.insert(0, "engine")
import novel_engine as engine

blocked = engine._provider_from_profile({}, "northdipper_2", {
    "label": "NorthDipper 2",
    "kind": "openai",
    "enabled": True,
    "base_url": "http://northdipper.ai/v1",
    "default_model": "remote-model",
    "api_key_service": "UnusedRegressionKey",
})
print(json.dumps({
    "blocked_error": blocked.get("config_error", ""),
    "same_origin": engine._same_https_origin(
        "https://northdipper.ai/v1/chat/completions",
        "https://northdipper.ai/v2/chat/completions",
    ),
    "cross_host": engine._same_https_origin(
        "https://northdipper.ai/v1/chat/completions",
        "https://example.invalid/v1/chat/completions",
    ),
    "cross_port": engine._same_https_origin(
        "https://northdipper.ai/v1/chat/completions",
        "https://northdipper.ai:444/v1/chat/completions",
    ),
    "downgrade": engine._same_https_origin(
        "https://northdipper.ai/v1/chat/completions",
        "http://northdipper.ai/v1/chat/completions",
    ),
    "credential_url": engine._https_origin("https://user:pass@northdipper.ai/v1"),
}, ensure_ascii=False))
'''
    proc = run(["python3", "-c", script])
    if proc.returncode != 0:
        fail(f"remote endpoint security probe failed: {proc.stderr}")
    result = json.loads(proc.stdout)
    if "HTTPS" not in result["blocked_error"]:
        fail(f"remote HTTP endpoint was not rejected: {result}")
    if result["same_origin"] is not True:
        fail(f"same-origin HTTPS redirect should remain available: {result}")
    for key in ("cross_host", "cross_port", "downgrade"):
        if result[key] is not False:
            fail(f"unsafe remote redirect was allowed ({key}): {result}")
    if result["credential_url"] is not None:
        fail(f"credential-bearing remote URL was accepted: {result}")
    ok("remote providers require HTTPS and redirects stay on the same origin")


def test_outline_beat_compiler_preserves_order() -> None:
    script = r'''
import json
import sys
sys.path.insert(0, "engine")
import novel_engine as engine

rows = {
    2: "| 2 | 林夜 | 系统觉醒 | 诡异降临瞬间，林夜激活冥币印钞厂；系统确认绑定，获得初始怨气值100；林夜决定不去见苏清雪，而是赶往城市边缘的废弃医院。 | 爽 |",
}
text = engine._compile_beat_batch(rows, 2, 2)
print(json.dumps({
    "text": text,
    "issues": engine._validate_beat_batch(text, 2, 2),
}, ensure_ascii=False))
'''
    proc = run(["python3", "-c", script])
    if proc.returncode != 0:
        fail(f"outline beat compiler probe failed: {proc.stderr}")
    result = json.loads(proc.stdout)
    text = result["text"]
    if result["issues"]:
        fail(f"outline beat compiler produced invalid table: {result['issues']}")
    anchors = ["诡异降临瞬间", "系统确认绑定", "林夜决定不去见苏清雪", "而是赶往城市边缘"]
    positions = [text.find(anchor) for anchor in anchors]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        fail(f"outline beat compiler changed L2 order: {positions}")
    if any(term in text for term in ("安全区", "旧照片", "系统扫描")):
        fail("outline beat compiler invented facts")
    ok("outline beat compiler preserves L2 order without model inventions")


def test_l3_local_contract_guard(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    project = tmp / "l3_contract_project"
    project.mkdir()
    spec = minimal_spec("L3 Contract")
    spec["chapter_count"] = {"value": 4, "min": 4, "max": 4}
    write_json(project / "project_spec.json", spec)
    (project / "L0_bible.md").write_text("前世苏清雪将林夜推给厉鬼抵债。\n", encoding="utf-8")
    outline = """| 章次 | 视角 | 章名 | 核心任务 | 情绪 |
| --- | --- | --- | --- | --- |
| 1 | 林夜 | 前夜 | 林夜重生在诡异降临前3个小时，苏清雪正打电话约他见面。 | 惊 |
| 2 | 林夜 | 觉醒 | 诡异降临瞬间，林夜激活系统并绑定，决定不去见苏清雪。 | 爽 |
| 3 | 林夜 | 医院 | 林夜赶往废弃医院。 | 平 |
| 4 | 林夜 | 西区财团的金融宣战 | 发现西区诡异代理人财团联合西区各大凶宅之主，对黄泉商会发起价格战。 | 混 |
"""
    (project / "L2_outline.md").write_text(outline, encoding="utf-8")
    task = "林夜重生在诡异降临前3个小时，苏清雪正打电话约他见面。"
    beats = ("必守事实：重生在诡异降临前3个小时；苏清雪来电约见。\n"
             "| 1 | 林夜 | 室内 | 降临前3个小时 | 确认重生 | 无 | 来电约见 | 警觉 | 无 | 来电约见 | 不得新增系统 |")
    good = "夕阳沉入城市天际线，电子万年历微亮。林夜重生在诡异降临前三小时。电话铃声响起，来电人是苏清雪，他准备晚一点回答。"
    bad = ("2024年11月7日，林夜想着系统，灵魂中的力量等待苏醒。官方与猎杀者会在第三天崩溃，"
           "他前世求生三年，苏清雪曾用刀刺穿他。他记得江城市和城东印刷厂，"
           "只收到苏清雪的文字消息，他绝不可能在这个女人身上浪费时间。")
    good_issues = engine._l3_local_contract_issues(str(project), 1, task, "", beats, good)
    bad_issues = engine._l3_local_contract_issues(str(project), 1, task, "", beats, bad)
    if good_issues:
        fail(f"L3 local contract guard rejected sourced prose: {good_issues}")
    known_force = "老鬼把账本递给林夜，低声说西区财团已经开始压价，几名凶宅之主也在观望。"
    known_force_issues = engine._l3_local_contract_issues(
        str(project), 4, "发现西区诡异代理人财团联合西区各大凶宅之主。", "", "", known_force)
    if any("命名地点" in item or "势力/人群" in item for item in known_force_issues):
        fail(f"L3 local contract guard rejected current-row force alias: {known_force_issues}")
    pseudo_place = "李岩想在林夜名下的铺面里植入公会产权，结果被契约反噬。"
    pseudo_place_issues = engine._l3_local_contract_issues(
        str(project), 1, "试图强行在林夜名下的一个凶宅中植入公会产权。", "", "", pseudo_place)
    if any("命名地点" in item for item in pseudo_place_issues):
        fail(f"L3 local contract guard mistook prose fragment for named place: {pseudo_place_issues}")
    sourced_contract_mark = engine._l3_local_contract_issues(
        str(project), 1, "展示自己的产能和契约力量。", "", "",
        "林夜抬起手，系统契约印记浮现，六只厉鬼同时低头。")
    if any("当前章合同没有系统" in item for item in sourced_contract_mark):
        fail(f"L3 local contract guard rejected sourced system-contract mark: {sourced_contract_mark}")
    if not engine._l3_generation_soft_upper_ok({"count": 1550, "min": 1000, "max": 1400}):
        fail("L3 generation soft upper did not accept a narrow draft overshoot")
    if engine._l3_generation_soft_upper_ok({"count": 800, "min": 1000, "max": 1400}):
        fail("L3 generation soft upper accepted an underfilled draft")
    near_tail_issues = [
        "正文疑似在句中截断，末尾为“他知道苏清”",
        "第 80 章 L3 草稿 不符合 S0 字数硬约束：当前有效字数 979，要求 1000-1400。已拒绝进入下游。",
    ]
    if not engine._l3_tail_repairable_issues(near_tail_issues, {"count": 979, "min": 1000, "max": 1400}):
        fail("L3 tail repair gate did not accept a near-min truncated draft")
    if engine._l3_tail_repairable_issues(near_tail_issues + ["未授权新增组织"], {"count": 979, "min": 1000, "max": 1400}):
        fail("L3 tail repair gate accepted a factual contract issue")
    joined_tail = engine._l3_join_tail_suffix(
        "林夜看着窗外的血月。\n\n他知道苏清",
        "苏清雪不会停下。她会把最后能交换的东西压上赌桌，而他必须等黑市出现真正异常，再用证据确认那股新力量的来源。",
    )
    if "苏清苏清雪" in joined_tail or not joined_tail.endswith("来源。"):
        fail(f"L3 tail suffix join duplicated or damaged the overlap: {joined_tail}")
    ordinary_call = engine._l3_local_contract_issues(
        str(project), 1, task, "", beats, "厉鬼叫一声，走廊里的灯随即熄灭。"
    )
    if any("未命名的新角色" in item for item in ordinary_call):
        fail(f"L3 local contract guard mistook ordinary ‘叫一声’ for a person: {ordinary_call}")
    truncated = engine._l3_local_contract_issues(
        str(project), 1, task, "", beats, "电话铃声响起，林夜抬起头，目光"
    )
    if not any("句中截断" in item for item in truncated):
        fail(f"L3 local contract guard missed a mid-sentence truncation: {truncated}")
    joined = "；".join(bad_issues)
    for expected in ("精确时间/年龄", "不得提前", "官方", "打电话/来电约见",
                     "命名地点", "前世死亡方式", "提前执行下一章", "提前暗示"):
        if expected not in joined:
            fail(f"L3 local contract guard missed {expected}: {bad_issues}")

    chapter_two_task = "诡异降临瞬间，林夜激活系统并绑定，决定不去见苏清雪，而是赶往城市边缘的废弃医院。"
    chapter_two_beats = "| 2 | 林夜 | 本章场景 | 本章 | 激活系统并绑定 | - | 获得初始怨气值100；决定不去见苏清雪，而是赶往城市边缘的废弃医院 | - | - | 决定不去见苏清雪，而是赶往城市边缘的废弃医院 | - |"
    chapter_two_bad = "系统显示唯一神级天赋，灵魂契约度100%，当前印钞厂等级1级。【系统新增功能：无限印刷】那个人叫陆火山，拥有火焰异能和某种强化体质的异能。前世有人协助背叛林夜。林夜对苏清雪说自己晚一点过去。"
    chapter_two_issues = engine._l3_local_contract_issues(
        str(project), 2, chapter_two_task, "", chapter_two_beats, chapter_two_bad)
    chapter_two_joined = "；".join(chapter_two_issues)
    for expected in ("系统功能/状态", "系统提示面板", "未命名的新角色", "未定义的具体异能", "没有给出前世回忆", "晚一点/稍后再去", "未落实拒约结果", "未落实该出口"):
        if expected not in chapter_two_joined:
            fail(f"L3 local contract guard missed current-chapter outcome: {chapter_two_issues}")
    chapter_two_good = "他不会去见苏清雪，一分一秒也不愿浪费，数十年阴怨笼罩在远处，拿起水果刀赶往城市边缘的废弃医院。"
    chapter_two_good_issues = engine._l3_local_contract_issues(
        str(project), 2, chapter_two_task, "", chapter_two_beats, chapter_two_good)
    if chapter_two_good_issues:
        fail(f"L3 local contract guard rejected sourced chapter-two outcome: {chapter_two_good_issues}")
    chapter_three_task = "林夜到达前世记忆中的慈恩医院，发现一小队异能者，其中有一名苏清雪后来的盟友。林夜匿名旁观。"
    chapter_three_beats = "| 3 | 林夜 | 慈恩医院 | 本章 | 发现一小队异能者 | - | 其中有一名苏清雪后来的盟友 | - | - | 林夜匿名旁观 | - |"
    chapter_three_bad = "在记忆中，这个青年后来迅速崛起。前世林夜遭遇背叛时，这个青年曾协助封锁林夜的退却路线。"
    chapter_three_issues = engine._l3_local_contract_issues(
        str(project), 3, chapter_three_task, "", chapter_three_beats, chapter_three_bad)
    if not any("匿名盟友不得补写来源外前世履历" in item for item in chapter_three_issues):
        fail(f"L3 local contract guard missed anonymous ally history: {chapter_three_issues}")
    if not any("前世记忆只能落在既定锚点" in item for item in chapter_three_issues):
        fail(f"L3 local contract guard missed memory anchor: {chapter_three_issues}")
    action_source = "林夜用阳气规避老鬼一杀规则，并确认阴气平衡。"
    action_beats = "| 1 | 林夜 | 医院 | 本章 | 用阳气规避老鬼一杀规则 | - | 规则被避开 | - | - | 用阳气规避老鬼一杀规则 | - |"
    missing_outcome = engine._l3_local_contract_issues(
        str(project), 1, action_source, "", action_beats,
        "林夜把黑狗血涂在刀上，掌心一热，重新看向老鬼。"
    )
    if not any("必须明确写出" in item for item in missing_outcome):
        fail(f"L3 local contract guard missed a required explicit outcome: {missing_outcome}")
    ok("L3 local contract guard blocks temporal, system, group, and phone drift")


def test_l5_blocks_previous_chapter_duplicate(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    project = tmp / "l5_duplicate_project"
    project.mkdir()
    prior = (
        "林夜挂断电话，盯着黑掉的手机屏幕。"
        "他没有犹豫，迅速把苏清雪拉入黑名单。"
        "冰冷的屏幕映出他压住杀意的脸，楼道里只剩钟摆声。"
        "他收起手机，拿起水果刀，走进弥漫血雾的街道。"
        "暮色正在坠落，远处的医院像一张等待张开的黑口。"
        "他避开了楼下慌乱的人群，沿着记忆里的小路向城边赶去。"
        "这一次，他不会再为任何人的求救停下脚步。"
        "他要先活下来，再把前世欠下的血债一笔笔算清。"
    )
    unique_continuation = (
        "随后，血月降临，系统在他眼前激活。"
        "林夜沿着废弃高架进入城西，先检查印钞厂的封条，再核对仓库里剩余的冥币。"
        "街口的雾越来越浓，他借橱窗反光确认身后没有追踪者，才推开生锈的卷帘门。"
        "厂房里传来压纸轮空转的闷响，控制台却显示一笔来源不明的订单正在排队。"
        "他没有立刻启动机器，而是逐项切断外部线路，把异常订单单独锁进隔离区。"
        "红灯熄灭后，墙后的暗格自行弹开，露出一张从未登记过的黑色契约。"
        "契约只写着交付时间，没有买家姓名，落款处残留着尚未干透的血迹。"
        "林夜收起契约，决定在午夜前查清订单来源，并让老鬼守住厂房唯一入口。"
    )
    current = prior + "\n\n" + unique_continuation + "\n\n" + unique_continuation.replace("林夜", "他")
    (project / "L4_ch1.md").write_text(prior, encoding="utf-8")
    (project / "L4_ch2.md").write_text(current, encoding="utf-8")
    issues = engine._previous_chapter_duplicate_issues(str(project), 2, current)
    if not issues or "连续重复正文" not in issues[0]:
        fail(f"L5 duplicate guard missed copied chapter boundary: {issues}")
    cleaned, removed = engine._remove_previous_chapter_duplicate_blocks(str(project), 2, current)
    if removed <= 0:
        fail("L5 duplicate repair did not remove copied chapter prose")
    if "随后，血月降临，系统在他眼前激活。" not in cleaned:
        fail("L5 duplicate repair removed the chapter's unique continuation")
    if engine._previous_chapter_duplicate_issues(str(project), 2, cleaned):
        fail("L5 duplicate repair left a production-blocking copied block")
    checker = engine._run_local_checkers(
        str(project), "fix_chapter", 2,
        candidate_text=current, candidate_stage="L5", candidate_artifact="candidate.md",
    )
    duplicate_rows = [
        row for row in checker.get("checks", [])
        if row.get("id") == "previous_chapter_duplicate_checker"
    ]
    if not duplicate_rows or duplicate_rows[0].get("ok") is not False:
        fail(f"candidate precheck did not block copied neighboring prose: {duplicate_rows}")
    if engine._previous_chapter_duplicate_issues(str(project), 1, prior):
        fail("L5 duplicate guard should not block the first chapter")
    ok("L5 blocks and safely removes copied prose from the previous chapter")


def test_l5_forbidden_terms_ignore_generic_fragments() -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    report = (
        "裁决：返工\n"
        "- 删除泛化描写“绿色光晕”和音效“吼——！”，避免重复。\n"
        "- 删除来源外地点“旧矿洞”和时间漂移“逃亡三天”。\n"
    )
    terms = engine._quality_report_forbidden_terms(report)
    for generic in ("绿色光晕", "吼——！"):
        if generic in terms:
            fail(f"L5 forbidden-term guard retained generic prose fragment: {terms}")
    for concrete in ("旧矿洞", "逃亡三天"):
        if concrete not in terms:
            fail(f"L5 forbidden-term guard dropped concrete drift marker: {terms}")
    ok("L5 forbidden-term guard ignores generic prose and keeps concrete drift")


def test_l5_forbidden_repair_is_bounded_and_explicit(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    project = tmp / "l5_forbidden_repair_project"
    project.mkdir()
    write_json(project / "project_spec.json", minimal_spec("L5 Forbidden Repair"))
    captured = {}
    original = engine._run_role

    def fake_run_role(project_dir, role, user_content, stage, model_override="", max_tokens=4000):
        captured.update({"user": user_content, "stage": stage, "max_tokens": max_tokens})
        return {
            "ok": True,
            "text": json.dumps({"replacements": [
                {"id": "p1", "text": "林夜压低重心，忍住翻涌的痛意。"},
                {"id": "p2", "text": "门后的回声随即彻底沉寂。"},
            ]}, ensure_ascii=False),
            "usage": {}, "cost": {}, "elapsed": 0,
        }

    engine._run_role = fake_run_role
    try:
        result = engine._repair_l5_forbidden_hits(
            str(project), {"id": "expand_writer"},
            "林夜死死咬着后槽牙，向前迈了一步。\n\n发出最后的咆哮后，门内归于安静。\n\n原定结尾。",
            "裁决：返工", "事实锁",
            170, ["林夜死死咬着后槽牙", "发出最后的咆哮"], model_override="mlx::local",
        )
    finally:
        engine._run_role = original
    if not result.get("ok") or not result.get("l5_targeted_forbidden_repair") or captured.get("stage") != "L5_FIX_FORBIDDEN_ch170":
        fail(f"L5 forbidden repair did not use its bounded stage: {captured}")
    if any(term in result.get("text", "") for term in ("林夜死死咬着后槽牙", "发出最后的咆哮")):
        fail(f"L5 forbidden repair did not replace the targeted paragraphs: {result}")
    if not result.get("text", "").endswith("原定结尾。"):
        fail(f"L5 forbidden repair disturbed an untargeted ending: {result}")
    prompt = captured.get("user", "")
    for expected in ("林夜死死咬着后槽牙", "发出最后的咆哮", "400-600", '"replacements"'):
        if expected not in prompt:
            fail(f"L5 forbidden repair prompt missed {expected}: {prompt}")
    ok("L5 forbidden repair replaces only named paragraphs and keeps the S0 range")


def test_l5_underflow_repair_appends_without_rewriting(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    project = tmp / "l5_underflow_repair_project"
    project.mkdir()
    write_json(project / "project_spec.json", minimal_spec("L5 Underflow Repair"))
    captured = {}
    original = engine._run_role

    def fake_run_role(project_dir, role, user_content, stage, model_override="", max_tokens=4000):
        captured.update({"user": user_content, "stage": stage, "max_tokens": max_tokens})
        return {"ok": True, "text": "补写动作与对话。", "usage": {}, "cost": {}, "elapsed": 0}

    engine._run_role = fake_run_role
    try:
        result = engine._repair_l5_fix_word_count(
            str(project), {"id": "expand_writer"}, "开场段。\n\n原定结尾。", "裁决：返工", "事实锁",
            92, {"count": 218}, model_override="mlx::local",
        )
    finally:
        engine._run_role = original
    if not result.get("ok") or not result.get("l5_supplement_repair"):
        fail(f"L5 underflow repair did not mark supplement mode: {result}")
    if result.get("text") != "开场段。\n\n补写动作与对话。\n\n原定结尾。":
        fail(f"L5 underflow repair did not preserve the original ending: {result.get('text')}")
    prompt = captured.get("user", "")
    for expected in ("只输出新增补写段落", "不要重写全文", "400-600"):
        if expected not in prompt:
            fail(f"L5 underflow supplement prompt missed {expected}: {prompt}")
    ok("L5 underflow repair appends a bounded supplement and preserves the ending")


def test_l6_underflow_repair_appends_without_rewriting(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import novel_engine as engine

    project = tmp / "l6_underflow_repair_project"
    project.mkdir()
    write_json(project / "project_spec.json", minimal_spec("L6 Underflow Repair"))
    captured = {}
    original = engine._run_role

    def fake_run_role(project_dir, role, user_content, stage, model_override="", max_tokens=4000):
        captured.update({"user": user_content, "stage": stage, "max_tokens": max_tokens})
        return {"ok": True, "text": "补写一段动作压力与过渡。", "usage": {}, "cost": {}, "elapsed": 0}

    engine._run_role = fake_run_role
    try:
        result = engine._repair_l6_word_count(
            str(project), {"id": "polisher"}, "开场段。\n\n原定结尾。", "事实锁",
            39, {"count": 346}, model_override="northdipper_2::model",
        )
    finally:
        engine._run_role = original
    if not result.get("ok") or not result.get("l6_supplement_repair"):
        fail(f"L6 underflow repair did not mark supplement mode: {result}")
    if result.get("text") != "开场段。\n\n补写一段动作压力与过渡。\n\n原定结尾。":
        fail(f"L6 underflow repair did not preserve the original ending: {result.get('text')}")
    prompt = captured.get("user", "")
    for expected in ("只输出", "新增补写段落", "不要重写全文", "400-600"):
        if expected not in prompt:
            fail(f"L6 underflow supplement prompt missed {expected}: {prompt}")
    if captured.get("stage") != "L6_WORD_补足_ch39":
        fail(f"L6 underflow repair used the wrong stage: {captured}")
    ok("L6 underflow repair appends a bounded supplement and preserves the ending")


def test_truth_merge_is_retry_idempotent(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import truth

    project = tmp / "truth_merge_project"
    project.mkdir()
    truth.merge_delta(str(project), {"facts": [
        {"category": "timeline", "key": "降临时间", "value": "降临前3小时", "chapters": [1]},
        {"category": "character_state", "key": "林夜状态", "value": "普通人", "chapters": [1]},
    ]}, source="L3_ch1")
    truth.merge_delta(str(project), {"facts": [
        {"category": "timeline", "key": "降临时间", "value": "重生于降临前3小时", "chapters": [1]},
        {"category": "character_state", "key": "林夜状态", "value": "普通人，保留记忆", "chapters": [1]},
    ]}, source="L3_ch1_retry")
    merged = truth.load_truth(str(project))
    if len(merged["facts"]) != 2:
        fail(f"same-chapter truth retry duplicated facts: {merged['facts']}")
    truth.merge_delta(str(project), {"facts": [
        {"category": "timeline", "key": "降临时间", "value": "降临前2小时", "chapters": [2]},
        {"category": "character_state", "key": "林夜状态", "value": "已觉醒", "chapters": [2]},
    ]}, source="L3_ch2")
    merged = truth.load_truth(str(project))
    if len(merged["facts"]) != 2 or len(merged.get("conflicts", [])) != 1:
        fail(f"truth immutable conflict or mutable state upsert failed: {merged}")
    state = next(item for item in merged["facts"] if item["category"] == "character_state")
    if state["value"] != "已觉醒" or state["chapters"] != [1, 2] or not state.get("history"):
        fail(f"truth mutable state history failed: {state}")
    ok("truth merge is idempotent across retries and tracks mutable history")


def test_l25_list_parser_replaces_legacy_false_hooks(tmp: pathlib.Path) -> None:
    sys.path.insert(0, str(ROOT / "engine"))
    import story_state

    project = tmp / "l25_list_project"
    project.mkdir()
    write_json(project / "foreshadowing.json", {
        "entries": [
            {
                "id": "f1", "group": "permanent", "key": "3", "value": "旧章节地图误解析",
                "source": "L2_outline.md", "status": "planned", "payoff_chapters": [100],
            },
            {
                "id": "f2", "group": "manual", "key": "人工伏笔", "value": "必须保留",
                "source": "manual", "status": "seeded",
            },
        ]
    })
    (project / "L2_outline.md").write_text("""【L2.5 坑清单】

短程坑（本部回收）：
1. 坑类型：系统功能坑
   坑描述：跨城交易模块解锁条件。
   埋设章：第1章（产能100冥币）
   回收章：第2章（资金12500冥币时解锁）
   回收内容：明确条件。

长程坑（跨部）：
1. 坑类型：系统来源坑
   坑描述：系统来源。
   埋设章：第1章
   回收章：第二部/第三部
   回收内容：跨部追查。

永久开放坑（不回收）：
1. 坑类型：世界观氛围坑
   坑描述：时代广场历史。
   埋设章：第3章
   回收章：不回收
   回收内容：只作背景。

【L2 章节地图】
| 章次 | 视角 | 章名 | 核心任务 | 情绪 |
| 1 | 林夜 | 开始 | 含100冥币 | 平 |
""", encoding="utf-8")
    write_json(project / "chapters.json", [{"id": 100, "status": "L6成品"}])
    (project / "L6_ch100.md").write_text("完成章。", encoding="utf-8")

    result = story_state.initialize_from_project(str(project), truth={}, overwrite=False)
    entries = result["foreshadowing"]["entries"]
    outline_entries = [item for item in entries if item.get("source") == "L2_outline.md"]
    if len(outline_entries) != 3:
        fail(f"L2.5 list parser did not produce exactly three hooks: {outline_entries}")
    if any(item.get("key") == "3" for item in entries):
        fail(f"legacy chapter-map hook survived L2.5 migration: {entries}")
    if not any(item.get("key") == "人工伏笔" for item in entries):
        fail(f"manual foreshadowing entry was removed: {entries}")
    short = next(item for item in outline_entries if item.get("group") == "short")
    if short.get("plant_chapters") != [1] or short.get("payoff_chapters") != [2]:
        fail(f"amounts were mistaken for chapter ids: {short}")
    if short.get("status") != "paid_off":
        fail(f"completed short hook was not marked paid_off: {short}")
    if {item.get("group") for item in outline_entries} != {"short", "long", "permanent"}:
        fail(f"L2.5 hook groups were parsed incorrectly: {outline_entries}")
    ok("L2.5 list parser migrates legacy false hooks without treating amounts as chapters")


def test_outline_batches_and_blocks_incomplete_gate(tmp: pathlib.Path) -> None:
    home = tmp / "outline_home"
    config_dir = home / "ADNovelFactory"
    config_dir.mkdir(parents=True)
    env = os.environ.copy()
    env["HOME"] = str(home)
    write_json(config_dir / "engine_config.json", {
        "provider": "regression",
        "providers": {
            "regression": {
                "id": "regression", "label": "Regression", "kind": "regression",
                "enabled": True, "base_url": "", "default_model": "local-regression",
                "models_text": "local-regression", "api_key_service": "", "timeout": 30,
                "free_limited": False, "note": "local test provider",
            }
        },
        "agent_models": {
            "architect": {"tier": "fast", "model_ref": "regression::local-regression"}
        },
    })
    project = tmp / "outline_project"
    project.mkdir()
    spec = minimal_spec("Outline Resume")
    spec["chapter_count"] = {"value": 9, "min": 9, "max": 9}
    spec["mode"] = "regression"
    write_json(project / "project_spec.json", spec)
    (project / "L0_bible.md").write_text("圣经：按证据推进。\n", encoding="utf-8")
    (project / "L0_characters.md").write_text("人物卡：林澈，巡检员。\n", encoding="utf-8")
    incomplete = "\n".join([
        "【L1 分部概览】", "第一部：回声调查。", "", "【L2 章节地图】", "",
        "| 章次 | 视角 | 章名 | 核心任务 | 情绪 |", "| --- | --- | --- | --- | --- |",
        *[f"| {idx} | 林澈 | 回声记录{idx} | 推进第{idx}份证据。 | 平 |" for idx in range(1, 4)],
        "", "【L2.5 坑清单】", "1. 第1章埋设，第9章回收。", "",
    ])
    (project / "L2_outline.md").write_text(incomplete, encoding="utf-8")

    blocked = engine_call("gate_override", project, {"note": "should fail"}, env=env)
    if blocked.get("ok") is not False or "不完整" not in blocked.get("error", ""):
        fail(f"incomplete outline should not be manually overridden: {blocked}")

    first = engine_call("gen_outline", project, {"batch_size": 2}, env=env)
    if first.get("ok") is not True or first.get("partial") is not True:
        fail(f"outline first continuation should be partial: {first}")
    if first.get("completed_chapters") != 7 or first.get("remaining_chapters") != 2:
        fail(f"outline first continuation progress wrong: {first}")

    second = engine_call("gen_outline", project, {"batch_size": 2}, env=env)
    if second.get("ok") is not True or second.get("partial") is not False:
        fail(f"outline second continuation should complete: {second}")
    final_text = second.get("text") or ""
    if any(f"| {idx} |" not in final_text for idx in range(1, 10)):
        fail(f"completed outline is missing chapter rows: {final_text}")
    (project / "L2_outline.md").write_text(final_text, encoding="utf-8")
    gate = engine_call("gate_override", project, {"note": "complete outline"}, env=env)
    if gate.get("ok") is not True:
        fail(f"complete outline should pass deterministic coverage before override: {gate}")
    ok("outline resumes missing rows and incomplete maps cannot pass gate override")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="adnf-local-regression-") as raw:
        tmp = pathlib.Path(raw)
        test_action_contract()
        test_topic_research_metadata_boundary(tmp)
        test_topic_candidate_regression(tmp)
        test_terminal_failed_batch_requires_manual_resume()
        test_l5_reaudit_uses_current_chapter_state()
        test_gate_blocks_chapter_generation(tmp)
        test_export_requires_l6(tmp)
        test_export_finished_txt_success(tmp)
        test_project_index_migrates_legacy_and_scans(tmp)
        test_provider_surface_is_constrained(tmp)
        test_missing_provider_key_does_not_expose_credential_identifiers(tmp)
        test_multi_northdipper_config_serializes(tmp)
        test_outline_batches_and_blocks_incomplete_gate(tmp)
        test_gen_beats_resumes_partial_batches(tmp)
        test_beat_numeric_fact_guard()
        test_provider_fallback_stays_in_scope()
        test_remote_provider_requires_https_and_same_origin_redirects()
        test_outline_beat_compiler_preserves_order()
        test_l3_local_contract_guard(tmp)
        test_l5_blocks_previous_chapter_duplicate(tmp)
        test_l5_forbidden_terms_ignore_generic_fragments()
        test_l5_forbidden_repair_is_bounded_and_explicit(tmp)
        test_l5_underflow_repair_appends_without_rewriting(tmp)
        test_l6_underflow_repair_appends_without_rewriting(tmp)
        test_truth_merge_is_retry_idempotent(tmp)
        test_l25_list_parser_replaces_legacy_false_hooks(tmp)
    ok("all local regressions passed")


if __name__ == "__main__":
    main()
