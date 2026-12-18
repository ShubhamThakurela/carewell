"""Generate Carewell's interactive development status dashboard and JSON snapshot.

Usage:
    python Project_Docs/build_status_dashboard.py --run-checks
    python Project_Docs/build_status_dashboard.py --skip-checks
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
PROJECT_DOCS_DIR = ROOT_DIR / "Project_Docs"
DEFAULT_JSON_OUT = PROJECT_DOCS_DIR / "dev-status.json"
DEFAULT_HTML_OUT = PROJECT_DOCS_DIR / "dev-status-dashboard.html"

TASK_LINE_RE = re.compile(r"^- \[(?P<mark>[ xX])\] (?P<body>.+)$")
BOLD_TITLE_RE = re.compile(r"^\*\*(?P<title>.+?)\*\*\.?\s*(?P<rest>.*)$")
CODE_TITLE_RE = re.compile(r"^`(?P<title>[^`]+)`\s*(?P<rest>.*)$")
NUMBERED_ITEM_RE = re.compile(r"^\d+\.\s+(?P<body>.+)$")


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _track_meta(h2: str, h3: str) -> tuple[str, str, str]:
    """Map markdown headings in PENDING_TASKS.md to (priority, category, track_label)."""
    if h3.startswith("P0"):
        return ("P0", "roadmap", "P0 · Order Request Blockers")
    if h3.startswith("P1"):
        return ("P1", "roadmap", "P1 · Review-to-Payment")
    if h3.startswith("P2"):
        return ("P2", "roadmap", "P2 · UI & Quality Fixes")
    if h3.startswith("P3"):
        return ("P3", "roadmap", "P3 · Assistant & Retention")
    if "compliance" in h3.lower():
        return ("Compliance", "roadmap", "Compliance & Security")
    if "completed work" in h2.lower():
        return ("Baseline", "baseline", "Verified Baseline")
    if "future data-model" in h2.lower():
        return ("Data Model", "backlog", "Future Data-Model Backlog")
    return ("Other", "roadmap", h3 or h2 or "General")


def _split_task_title(body: str) -> tuple[str, str]:
    """Extract a concise display title and full description from a markdown task item."""
    clean = _normalize_ws(body)
    bold_match = BOLD_TITLE_RE.match(clean)
    if bold_match:
        title = bold_match.group("title").rstrip(".,:")
        rest = bold_match.group("rest").strip()
        return title, rest or title

    code_match = CODE_TITLE_RE.match(clean)
    if code_match and not code_match.group("rest"):
        return code_match.group("title"), clean

    # Fallback: first sentence or clause up to 90 chars
    first_sentence = clean.split(". ", 1)[0].rstrip(".")
    if len(first_sentence) <= 90:
        return first_sentence, clean
    return first_sentence[:87].rstrip() + "...", clean


def parse_pending_tasks(path: Path) -> dict[str, Any]:
    """Parse Project_Docs/PENDING_TASKS.md into structured tasks and track summaries."""
    lines = path.read_text(encoding="utf-8").splitlines()
    h2 = ""
    h3 = ""
    tasks: list[dict[str, Any]] = []
    current_task: dict[str, Any] | None = None

    def flush_current() -> None:
        nonlocal current_task
        if current_task is None:
            return
        raw_body = _normalize_ws(" ".join(current_task.pop("_lines")))
        title, detail = _split_task_title(raw_body)
        current_task["title"] = title
        current_task["detail"] = detail
        current_task["raw"] = raw_body
        tasks.append(current_task)
        current_task = None

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("## "):
            flush_current()
            h2 = stripped[3:].strip()
            h3 = ""
            continue
        if stripped.startswith("### "):
            flush_current()
            h3 = stripped[4:].strip()
            continue

        task_match = TASK_LINE_RE.match(stripped)
        if task_match:
            flush_current()
            priority, category, track_label = _track_meta(h2, h3)
            done = task_match.group("mark").lower() == "x"
            current_task = {
                "id": f"task-{len(tasks) + 1}",
                "done": done,
                "status": "done" if done else "open",
                "priority": priority,
                "category": category,
                "track": track_label,
                "section": h2,
                "subsection": h3 or h2,
                "line": idx,
                "_lines": [task_match.group("body")],
            }
            continue

        if current_task is not None and line.startswith("  ") and stripped:
            current_task["_lines"].append(stripped)
        elif current_task is not None and not stripped:
            flush_current()

    flush_current()

    track_order: list[str] = []
    track_map: dict[str, dict[str, Any]] = {}
    for task in tasks:
        key = task["priority"]
        if key not in track_map:
            track_order.append(key)
            track_map[key] = {
                "priority": key,
                "label": task["track"],
                "category": task["category"],
                "total": 0,
                "done": 0,
                "open": 0,
            }
        entry = track_map[key]
        entry["total"] += 1
        if task["done"]:
            entry["done"] += 1
        else:
            entry["open"] += 1

    tracks = []
    for key in track_order:
        entry = track_map[key]
        entry["pct"] = round((entry["done"] / entry["total"]) * 100) if entry["total"] else 0
        tracks.append(entry)

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t["done"])
    open_tasks = total_tasks - completed_tasks
    roadmap_tasks = [t for t in tasks if t["category"] == "roadmap"]

    return {
        "source": str(path.relative_to(ROOT_DIR)).replace("\\", "/"),
        "tasks": tasks,
        "tracks": tracks,
        "summary": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "open_tasks": open_tasks,
            "completion_pct": round((completed_tasks / total_tasks) * 100) if total_tasks else 0,
            "roadmap_open": sum(1 for t in roadmap_tasks if not t["done"]),
            "p0_open": track_map.get("P0", {}).get("open", 0),
            "p1_open": track_map.get("P1", {}).get("open", 0),
            "p2_open": track_map.get("P2", {}).get("open", 0),
            "p3_open": track_map.get("P3", {}).get("open", 0),
            "compliance_open": track_map.get("Compliance", {}).get("open", 0),
            "data_model_open": track_map.get("Data Model", {}).get("open", 0),
            "baseline_done": track_map.get("Baseline", {}).get("done", 0),
        },
    }


def _collect_numbered_list(lines: list[str], start_idx: int) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for line in lines[start_idx:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        m = NUMBERED_ITEM_RE.match(stripped)
        if m:
            title, detail = _split_task_title(m.group("body"))
            items.append({"title": title, "detail": detail})
    return items


def _collect_bullets(lines: list[str], start_idx: int) -> list[str]:
    items: list[str] = []
    for line in lines[start_idx:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if stripped.startswith("- "):
            items.append(stripped[2:].strip())
    return items


def parse_local_api_results(path: Path) -> dict[str, Any]:
    """Parse Project_Docs/LOCAL_API_TEST_RESULTS.md."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    tested_date = ""
    environment = ""
    suite_result = ""
    live_flows: list[dict[str, str]] = []
    follow_ups: list[dict[str, str]] = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("Tested:"):
            tested_date = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Environment:"):
            environment = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Result:"):
            suite_result = stripped.split(":", 1)[1].strip().replace("**", "")
        elif stripped.startswith("|") and "---" not in stripped and "| Flow |" not in stripped:
            parts = [p.strip() for p in stripped.strip("|").split("|")]
            if len(parts) >= 2:
                live_flows.append({"flow": parts[0], "result": parts[1]})
        elif stripped == "## Incomplete / Needs Follow-up":
            follow_ups = _collect_numbered_list(lines, idx + 1)

    return {
        "source": str(path.relative_to(ROOT_DIR)).replace("\\", "/"),
        "tested_date": tested_date,
        "environment": environment,
        "suite_result": suite_result,
        "live_flows": live_flows,
        "follow_ups": follow_ups,
    }


def parse_mobile_ui_errors(path: Path) -> dict[str, Any]:
    """Parse Project_Docs/mobile-ui-errors.md."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    meta: dict[str, str] = {}
    confirmed_issues: list[dict[str, str]] = []
    flows_checked: list[str] = []
    not_verified: list[str] = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("- Date:"):
            meta["date"] = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("- Environment:"):
            meta["environment"] = stripped.split(":", 1)[1].strip()
        elif stripped == "## Confirmed failures and concerns":
            confirmed_issues = _collect_numbered_list(lines, idx + 1)
        elif stripped == "## Flows checked":
            flows_checked = _collect_bullets(lines, idx + 1)
        elif stripped == "## Not verified":
            not_verified = _collect_bullets(lines, idx + 1)

    return {
        "source": str(path.relative_to(ROOT_DIR)).replace("\\", "/"),
        "meta": meta,
        "confirmed_issues": confirmed_issues,
        "flows_checked": flows_checked,
        "not_verified": not_verified,
    }


def parse_agents_guardrails(path: Path) -> dict[str, list[str]]:
    """Extract Done-means and Never-merges-without-a-human checklists from AGENTS.md."""
    if not path.exists():
        return {"done_means": [], "never_merges": []}
    lines = path.read_text(encoding="utf-8").splitlines()
    done_means: list[str] = []
    never_merges: list[str] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "## Done means":
            done_means = _collect_bullets(lines, idx + 1)
        elif stripped == "## Never merges without a human":
            never_merges = _collect_bullets(lines, idx + 1)
    return {"done_means": done_means, "never_merges": never_merges}


def collect_repo_metrics(root: Path) -> dict[str, int]:
    """Count backend modules, tests, and frontend TypeScript/React files."""
    backend_py = [p for p in (root / "backend" / "app").rglob("*.py") if "__pycache__" not in p.parts]
    backend_tests = [p for p in (root / "backend" / "tests").rglob("test_*.py")]
    carewell_ts = [
        p
        for p in (root / "carewell").rglob("*.ts*")
        if "node_modules" not in p.parts and ".expo" not in p.parts
    ]
    return {
        "backend_modules": len(backend_py),
        "backend_test_files": len(backend_tests),
        "carewell_ts_files": len(carewell_ts),
    }


def _run_subprocess(cmd: list[str], cwd: Path) -> dict[str, Any]:
    started = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    duration_s = round(time.perf_counter() - started, 2)
    combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part).strip()
    lines = [ln for ln in combined.splitlines() if ln.strip()]
    summary = lines[-1] if lines else ("Passed" if proc.returncode == 0 else f"Exited with code {proc.returncode}")
    return {
        "status": "passed" if proc.returncode == 0 else "failed",
        "exit_code": proc.returncode,
        "duration_s": duration_s,
        "command": " ".join(cmd),
        "cwd": str(cwd.relative_to(ROOT_DIR)).replace("\\", "/"),
        "summary": summary,
        "output_tail": "\n".join(lines[-15:]),
        "ran_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _parse_pytest_log(log_path: Path) -> dict[str, Any]:
    """Parse captured pytest output into a check record."""
    text = log_path.read_text(encoding="utf-8", errors="replace").strip()
    lines = [ln for ln in text.splitlines() if ln.strip()]
    summary = lines[-1] if lines else "No pytest output"
    status = "passed" if ("passed" in summary and "failed" not in summary and "error" not in summary.lower()) else "failed"
    duration_match = re.search(r"in\s+([0-9.]+)s", summary)
    duration_s = float(duration_match.group(1)) if duration_match else None
    return {
        "status": status,
        "exit_code": 0 if status == "passed" else 1,
        "duration_s": duration_s,
        "command": "python -m pytest -v -s",
        "cwd": "backend",
        "summary": summary.strip("= "),
        "output_tail": "\n".join(lines[-15:]),
        "ran_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def run_tsc_check(root: Path) -> dict[str, Any]:
    """Execute carewell tsc --noEmit."""
    npx_bin = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
    tsc_res = _run_subprocess([npx_bin, "tsc", "--noEmit"], root / "carewell")
    if tsc_res["status"] == "passed" and not tsc_res["output_tail"]:
        tsc_res["summary"] = "0 TypeScript errors"
    return tsc_res


def run_verification_checks(root: Path) -> dict[str, Any]:
    """Execute backend pytest and carewell tsc --noEmit."""
    venv_python = root / "backend" / ".venv" / "Scripts" / "python.exe"
    py_exe = str(venv_python) if venv_python.exists() else sys.executable
    pytest_res = _run_subprocess([py_exe, "-m", "pytest", "-q"], root / "backend")
    return {
        "backend_pytest": pytest_res,
        "frontend_tsc": run_tsc_check(root),
    }


def load_previous_checks(json_path: Path) -> dict[str, Any]:
    """Fallback checks state when --skip-checks is used."""
    if json_path.exists():
        try:
            prev = json.loads(json_path.read_text(encoding="utf-8"))
            if isinstance(prev.get("checks"), dict):
                return prev["checks"]
        except json.JSONDecodeError:
            pass
    not_run = {
        "status": "not_run",
        "exit_code": None,
        "duration_s": None,
        "command": "",
        "cwd": "",
        "summary": "Skipped (--skip-checks); run with --run-checks to refresh",
        "output_tail": "",
        "ran_at": None,
    }
    return {"backend_pytest": dict(not_run), "frontend_tsc": dict(not_run)}


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Carewell · Development Status Dashboard</title>
  <style>
    :root {
      --bg: #f4f9f8;
      --surface: #ffffff;
      --surface-alt: #ebf4f2;
      --text: #102a2a;
      --muted: #4b6868;
      --border: #cfe2de;
      --accent: #0f766e;
      --accent-soft: #ccfbf1;
      --ok: #15803d;
      --ok-bg: #dcfce7;
      --warn: #b45309;
      --warn-bg: #fef3c7;
      --danger: #b91c1c;
      --danger-bg: #fee2e2;
      --info: #1d4ed8;
      --info-bg: #dbeafe;
      --shadow: 0 8px 24px rgba(16, 42, 42, 0.06);
    }
    [data-theme="dark"] {
      --bg: #0b1617;
      --surface: #112224;
      --surface-alt: #162c2e;
      --text: #e6f4f3;
      --muted: #93b5b3;
      --border: #234245;
      --accent: #2dd4bf;
      --accent-soft: #134e4a;
      --ok: #4ade80;
      --ok-bg: #052e16;
      --warn: #fbbf24;
      --warn-bg: #451a03;
      --danger: #f87171;
      --danger-bg: #450a0a;
      --info: #60a5fa;
      --info-bg: #172554;
      --shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container { max-width: 1220px; margin: 0 auto; padding: 24px 18px 56px; }
    header {
      display: flex; flex-wrap: wrap; gap: 16px;
      align-items: center; justify-content: space-between;
      margin-bottom: 18px;
    }
    .brand h1 { margin: 0; font-size: 1.65rem; letter-spacing: -0.02em; }
    .brand p { margin: 4px 0 0; color: var(--muted); font-size: 0.92rem; }
    .header-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
    button, .chip {
      font: inherit; cursor: pointer; border-radius: 10px;
      border: 1px solid var(--border); background: var(--surface);
      color: var(--text); padding: 8px 14px; font-size: 0.88rem; font-weight: 600;
      transition: transform 0.1s ease, border-color 0.15s ease, background 0.15s ease;
    }
    button:hover, .chip:hover { border-color: var(--accent); }
    .btn-primary { background: var(--accent); color: #ffffff; border-color: var(--accent); }
    [data-theme="dark"] .btn-primary { color: #042f2e; }
    .safety-banner {
      background: var(--warn-bg); color: var(--warn);
      border: 1px solid color-mix(in srgb, var(--warn) 35%, transparent);
      border-radius: 12px; padding: 12px 16px; font-size: 0.9rem; margin-bottom: 20px;
    }
    .kpi-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px; margin-bottom: 22px;
    }
    .card {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 16px 18px; box-shadow: var(--shadow);
    }
    .kpi-label { font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 700; }
    .kpi-value { font-size: 1.85rem; font-weight: 800; margin: 6px 0 4px; }
    .kpi-sub { font-size: 0.85rem; color: var(--muted); }
    .badge {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 0.75rem; font-weight: 700; padding: 3px 9px; border-radius: 999px;
      text-transform: uppercase; letter-spacing: 0.03em;
    }
    .badge-ok { background: var(--ok-bg); color: var(--ok); }
    .badge-warn { background: var(--warn-bg); color: var(--warn); }
    .badge-danger { background: var(--danger-bg); color: var(--danger); }
    .badge-info { background: var(--info-bg); color: var(--info); }
    .badge-muted { background: var(--surface-alt); color: var(--muted); }
    .section-title { margin: 26px 0 12px; font-size: 1.15rem; font-weight: 700; }
    .tracks-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px; margin-bottom: 22px;
    }
    .track-card { cursor: pointer; transition: border-color 0.15s ease, transform 0.1s ease; }
    .track-card:hover { border-color: var(--accent); transform: translateY(-1px); }
    .track-card.active { border-color: var(--accent); box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 28%, transparent); }
    .track-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
    .track-name { font-weight: 700; font-size: 0.95rem; }
    .progress-bar { height: 8px; background: var(--surface-alt); border-radius: 999px; overflow: hidden; margin: 8px 0; }
    .progress-fill { height: 100%; background: var(--accent); border-radius: 999px; transition: width 0.25s ease; }
    .toolbar {
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
      justify-content: space-between; margin-bottom: 14px;
    }
    .filter-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
    .chip { padding: 6px 11px; font-size: 0.82rem; border-radius: 999px; }
    .chip.active { background: var(--accent); color: #ffffff; border-color: var(--accent); }
    [data-theme="dark"] .chip.active { color: #042f2e; }
    .search-input {
      min-width: 240px; flex: 1; max-width: 340px; padding: 8px 12px;
      border-radius: 10px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); font: inherit; font-size: 0.9rem;
    }
    .task-list { display: flex; flex-direction: column; gap: 10px; }
    .task-item {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 12px; padding: 13px 16px;
    }
    .task-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; justify-content: space-between; }
    .task-left { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 220px; }
    .task-state {
      width: 22px; height: 22px; border-radius: 6px; display: inline-flex;
      align-items: center; justify-content: center; font-weight: 800; font-size: 0.82rem; flex-shrink: 0;
    }
    .task-state.done { background: var(--ok-bg); color: var(--ok); }
    .task-state.open { background: var(--warn-bg); color: var(--warn); }
    .task-title { font-weight: 700; font-size: 0.96rem; }
    .task-detail { margin: 8px 0 0 32px; color: var(--muted); font-size: 0.89rem; }
    .task-meta { margin: 6px 0 0 32px; font-size: 0.78rem; color: var(--muted); }
    .tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
    th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }
    th { color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }
    pre {
      background: var(--surface-alt); padding: 12px; border-radius: 10px;
      overflow-x: auto; font-size: 0.8rem; border: 1px solid var(--border);
    }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
    ul.clean { margin: 8px 0 0; padding-left: 18px; }
    ul.clean li { margin-bottom: 6px; font-size: 0.9rem; }
    .empty { text-align: center; padding: 32px; color: var(--muted); }
    .toast { font-size: 0.82rem; color: var(--ok); font-weight: 600; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>Carewell · Development Status Dashboard</h1>
        <p id="generated-meta"></p>
      </div>
      <div class="header-actions">
        <span id="copy-toast" class="toast" aria-live="polite"></span>
        <button id="copy-md-btn" type="button">Copy Filtered Markdown</button>
        <button id="theme-toggle-btn" type="button">Toggle Theme</button>
      </div>
    </header>

    <div class="safety-banner">
      <strong>Operational &amp; Catalog Guardrail:</strong> The catalog holds reference medicine data (not verified Carewell inventory, batch/expiry, or final selling prices). Checkout creates a non-binding request gated on pharmacist review before payment.
    </div>

    <section class="kpi-grid" id="kpi-grid"></section>

    <h2 class="section-title">Milestone &amp; Track Progress</h2>
    <section class="tracks-grid" id="tracks-grid"></section>

    <h2 class="section-title">Task Explorer</h2>
    <section class="card">
      <div class="toolbar">
        <div class="filter-row" id="status-filters"></div>
        <input id="search-input" class="search-input" type="search" placeholder="Filter tasks by keyword, module, or blocker..." />
      </div>
      <div class="filter-row" id="priority-filters" style="margin-bottom: 14px;"></div>
      <div id="task-list" class="task-list"></div>
    </section>

    <h2 class="section-title">Verification &amp; Quality Evidence</h2>
    <section class="card">
      <div class="tabs" id="evidence-tabs"></div>
      <div id="evidence-panel"></div>
    </section>

    <h2 class="section-title">Human-Review &amp; Merge Gates (AGENTS.md)</h2>
    <section class="two-col" id="guardrails-panel"></section>
  </div>

  <script id="status-data" type="application/json">__EMBEDDED_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("status-data").textContent);
    const state = {
      statusFilter: "all",
      priorityFilter: "all",
      search: "",
      activeTab: "checks",
    };

    function escapeHtml(str) {
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function applyTheme(theme) {
      document.documentElement.setAttribute("data-theme", theme);
      localStorage.setItem("carewell_status_theme", theme);
      document.getElementById("theme-toggle-btn").textContent =
        theme === "dark" ? "Light Theme" : "Dark Theme";
    }

    const savedTheme = localStorage.getItem("carewell_status_theme") || "light";
    applyTheme(savedTheme);
    document.getElementById("theme-toggle-btn").addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
    });

    function badgeClassForPriority(priority) {
      if (priority === "P0") return "badge-danger";
      if (priority === "P1" || priority === "Compliance") return "badge-warn";
      if (priority === "Baseline") return "badge-ok";
      if (priority === "P2") return "badge-info";
      return "badge-muted";
    }

    function checkBadge(check) {
      if (!check) return '<span class="badge badge-muted">unknown</span>';
      if (check.status === "passed") return '<span class="badge badge-ok">passed</span>';
      if (check.status === "failed") return '<span class="badge badge-danger">failed</span>';
      return '<span class="badge badge-warn">not run</span>';
    }

    function renderHeaderAndKpis() {
      const s = DATA.summary;
      const m = DATA.repo_metrics;
      const pytestCheck = DATA.checks.backend_pytest;
      const tscCheck = DATA.checks.frontend_tsc;

      document.getElementById("generated-meta").textContent =
        `Generated ${DATA.generated_at} · Source: ${DATA.source} · ${m.backend_modules} backend modules, ${m.backend_test_files} test files, ${m.carewell_ts_files} TypeScript files`;

      const kpis = [
        {
          label: "Overall Board Progress",
          value: `${s.completion_pct}%`,
          sub: `${s.completed_tasks} done · ${s.open_tasks} open (${s.total_tasks} total)`,
          badge: `<span class="badge badge-info">${s.baseline_done} baseline verified</span>`,
        },
        {
          label: "P0 Hard Blockers",
          value: `${s.p0_open}`,
          sub: `${s.roadmap_open} open roadmap tasks (P0–P3 + Compliance)`,
          badge: s.p0_open > 0 ? '<span class="badge badge-danger">action required</span>' : '<span class="badge badge-ok">clear</span>',
        },
        {
          label: "Backend pytest",
          value: pytestCheck.status === "passed" ? "PASS" : pytestCheck.status.toUpperCase(),
          sub: escapeHtml(pytestCheck.summary),
          badge: checkBadge(pytestCheck),
        },
        {
          label: "Frontend tsc --noEmit",
          value: tscCheck.status === "passed" ? "PASS" : tscCheck.status.toUpperCase(),
          sub: escapeHtml(tscCheck.summary),
          badge: checkBadge(tscCheck),
        },
      ];

      document.getElementById("kpi-grid").innerHTML = kpis.map((k) => `
        <div class="card">
          <div class="kpi-label">${k.label}</div>
          <div class="kpi-value">${escapeHtml(k.value)}</div>
          <div style="margin-bottom:6px">${k.badge}</div>
          <div class="kpi-sub">${k.sub}</div>
        </div>
      `).join("");
    }

    function renderTracks() {
      const el = document.getElementById("tracks-grid");
      el.innerHTML = DATA.tracks.map((tr) => `
        <div class="card track-card ${state.priorityFilter === tr.priority ? "active" : ""}" data-priority="${escapeHtml(tr.priority)}">
          <div class="track-head">
            <span class="track-name">${escapeHtml(tr.label)}</span>
            <span class="badge ${badgeClassForPriority(tr.priority)}">${tr.done}/${tr.total}</span>
          </div>
          <div class="progress-bar"><div class="progress-fill" style="width:${tr.pct}%"></div></div>
          <div class="kpi-sub">${tr.pct}% complete · ${tr.open} open</div>
        </div>
      `).join("");

      el.querySelectorAll(".track-card").forEach((card) => {
        card.addEventListener("click", () => {
          const p = card.getAttribute("data-priority");
          state.priorityFilter = state.priorityFilter === p ? "all" : p;
          renderAllFiltersAndTasks();
        });
      });
    }

    function filteredTasks() {
      const q = state.search.trim().toLowerCase();
      return DATA.tasks.filter((t) => {
        if (state.statusFilter !== "all" && t.status !== state.statusFilter) return false;
        if (state.priorityFilter !== "all" && t.priority !== state.priorityFilter) return false;
        if (q) {
          const hay = `${t.title} ${t.detail} ${t.track} ${t.subsection}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    }

    function renderFilters() {
      const statusOptions = [
        { id: "all", label: `All (${DATA.tasks.length})` },
        { id: "open", label: `Open (${DATA.summary.open_tasks})` },
        { id: "done", label: `Done (${DATA.summary.completed_tasks})` },
      ];
      document.getElementById("status-filters").innerHTML = statusOptions.map((opt) => `
        <button type="button" class="chip ${state.statusFilter === opt.id ? "active" : ""}" data-status="${opt.id}">
          ${escapeHtml(opt.label)}
        </button>
      `).join("");

      document.querySelectorAll("#status-filters .chip").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.statusFilter = btn.getAttribute("data-status");
          renderAllFiltersAndTasks();
        });
      });

      const priorities = ["all", ...DATA.tracks.map((tr) => tr.priority)];
      document.getElementById("priority-filters").innerHTML = priorities.map((p) => `
        <button type="button" class="chip ${state.priorityFilter === p ? "active" : ""}" data-prio="${escapeHtml(p)}">
          ${p === "all" ? "All Tracks" : escapeHtml(p)}
        </button>
      `).join("");

      document.querySelectorAll("#priority-filters .chip").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.priorityFilter = btn.getAttribute("data-prio");
          renderAllFiltersAndTasks();
        });
      });
    }

    function renderTasks() {
      const items = filteredTasks();
      const container = document.getElementById("task-list");
      if (!items.length) {
        container.innerHTML = '<div class="empty">No tasks match the current filters.</div>';
        return;
      }
      container.innerHTML = items.map((t) => `
        <div class="task-item">
          <div class="task-top">
            <div class="task-left">
              <span class="task-state ${t.done ? "done" : "open"}" aria-label="${t.done ? "Completed" : "Open"}">${t.done ? "✓" : "•"}</span>
              <span class="task-title">${escapeHtml(t.title)}</span>
            </div>
            <span class="badge ${badgeClassForPriority(t.priority)}">${escapeHtml(t.priority)}</span>
          </div>
          ${t.detail && t.detail !== t.title ? `<div class="task-detail">${escapeHtml(t.detail)}</div>` : ""}
          <div class="task-meta">${escapeHtml(t.subsection)} · PENDING_TASKS.md:${t.line}</div>
        </div>
      `).join("");
    }

    function renderEvidence() {
      const tabs = [
        { id: "checks", label: "Automated Checks" },
        { id: "api", label: "Live API Run" },
        { id: "ui", label: "Mobile / Web UI Audit" },
      ];
      document.getElementById("evidence-tabs").innerHTML = tabs.map((tab) => `
        <button type="button" class="chip ${state.activeTab === tab.id ? "active" : ""}" data-tab="${tab.id}">
          ${escapeHtml(tab.label)}
        </button>
      `).join("");

      document.querySelectorAll("#evidence-tabs .chip").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.activeTab = btn.getAttribute("data-tab");
          renderEvidence();
        });
      });

      const panel = document.getElementById("evidence-panel");
      if (state.activeTab === "checks") {
        const py = DATA.checks.backend_pytest;
        const ts = DATA.checks.frontend_tsc;
        panel.innerHTML = `
          <div class="two-col">
            <div>
              <h3>Backend pytest ${checkBadge(py)}</h3>
              <p class="kpi-sub">Command: <code>${escapeHtml(py.command || "pytest")}</code> · Duration: ${py.duration_s ?? "—"}s</p>
              <pre>${escapeHtml(py.output_tail || py.summary)}</pre>
            </div>
            <div>
              <h3>Frontend TypeScript ${checkBadge(ts)}</h3>
              <p class="kpi-sub">Command: <code>${escapeHtml(ts.command || "npx tsc --noEmit")}</code> · Duration: ${ts.duration_s ?? "—"}s</p>
              <pre>${escapeHtml(ts.output_tail || ts.summary)}</pre>
            </div>
          </div>
        `;
      } else if (state.activeTab === "api") {
        const api = DATA.evidence.local_api || {};
        const flows = api.live_flows || [];
        const followUps = api.follow_ups || [];
        panel.innerHTML = `
          <p class="kpi-sub">Source: <code>${escapeHtml(api.source || "")}</code> · Tested: ${escapeHtml(api.tested_date || "—")} · Suite record: ${escapeHtml(api.suite_result || "—")}</p>
          <table>
            <thead><tr><th>Flow</th><th>Result</th></tr></thead>
            <tbody>
              ${flows.map((f) => `<tr><td>${escapeHtml(f.flow)}</td><td>${escapeHtml(f.result)}</td></tr>`).join("")}
            </tbody>
          </table>
          ${followUps.length ? `<h4 style="margin-top:16px">Incomplete / Needs Follow-up</h4><ul class="clean">${followUps.map((f) => `<li><strong>${escapeHtml(f.title)}:</strong> ${escapeHtml(f.detail)}</li>`).join("")}</ul>` : ""}
        `;
      } else {
        const ui = DATA.evidence.mobile_ui || {};
        const meta = ui.meta || {};
        const issues = ui.confirmed_issues || [];
        const checked = ui.flows_checked || [];
        const unverified = ui.not_verified || [];
        panel.innerHTML = `
          <p class="kpi-sub">Source: <code>${escapeHtml(ui.source || "")}</code> · Date: ${escapeHtml(meta.date || "—")} · ${escapeHtml(meta.environment || "")}</p>
          <div class="two-col">
            <div>
              <h4>Confirmed Failures &amp; Concerns (${issues.length})</h4>
              <ul class="clean">${issues.map((i) => `<li><strong>${escapeHtml(i.title)}:</strong> ${escapeHtml(i.detail)}</li>`).join("")}</ul>
            </div>
            <div>
              <h4>Flows Checked (${checked.length})</h4>
              <ul class="clean">${checked.map((c) => `<li>${escapeHtml(c)}</li>`).join("")}</ul>
              <h4>Not Verified (${unverified.length})</h4>
              <ul class="clean">${unverified.map((u) => `<li>${escapeHtml(u)}</li>`).join("")}</ul>
            </div>
          </div>
        `;
      }
    }

    function renderGuardrails() {
      const g = DATA.guardrails || { done_means: [], never_merges: [] };
      document.getElementById("guardrails-panel").innerHTML = `
        <div class="card">
          <h3 style="margin-top:0">Done Means</h3>
          <ul class="clean">${(g.done_means || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
        </div>
        <div class="card">
          <h3 style="margin-top:0">Never Merges Without a Human</h3>
          <ul class="clean">${(g.never_merges || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
        </div>
      `;
    }

    function renderAllFiltersAndTasks() {
      renderTracks();
      renderFilters();
      renderTasks();
    }

    document.getElementById("search-input").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderTasks();
    });

    document.getElementById("copy-md-btn").addEventListener("click", async () => {
      const items = filteredTasks();
      const lines = [
        `# Carewell Development Status (${DATA.generated_at})`,
        `Filter: status=${state.statusFilter}, track=${state.priorityFilter}`,
        "",
        ...items.map((t) => `- [${t.done ? "x" : " "}] **${t.priority}** — ${t.title}`),
      ];
      try {
        await navigator.clipboard.writeText(lines.join("\n"));
        const toast = document.getElementById("copy-toast");
        toast.textContent = `Copied ${items.length} items`;
        setTimeout(() => { toast.textContent = ""; }, 2200);
      } catch {
        // Clipboard permission unavailable in restricted contexts
      }
    });

    renderHeaderAndKpis();
    renderAllFiltersAndTasks();
    renderEvidence();
    renderGuardrails();
  </script>
</body>
</html>
"""


def build_status_payload(
    run_checks: bool,
    json_out: Path,
    pytest_log: Path | None = None,
) -> dict[str, Any]:
    """Assemble the full development status payload."""
    pending = parse_pending_tasks(PROJECT_DOCS_DIR / "PENDING_TASKS.md")
    if pytest_log is not None:
        checks = {
            "backend_pytest": _parse_pytest_log(pytest_log),
            "frontend_tsc": run_tsc_check(ROOT_DIR),
        }
    elif run_checks:
        checks = run_verification_checks(ROOT_DIR)
    else:
        checks = load_previous_checks(json_out)
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": pending["source"],
        "summary": pending["summary"],
        "tracks": pending["tracks"],
        "tasks": pending["tasks"],
        "checks": checks,
        "repo_metrics": collect_repo_metrics(ROOT_DIR),
        "evidence": {
            "local_api": parse_local_api_results(PROJECT_DOCS_DIR / "LOCAL_API_TEST_RESULTS.md"),
            "mobile_ui": parse_mobile_ui_errors(PROJECT_DOCS_DIR / "mobile-ui-errors.md"),
        },
        "guardrails": parse_agents_guardrails(ROOT_DIR / "AGENTS.md"),
    }


def render_dashboard_html(payload: dict[str, Any]) -> str:
    """Embed serialized status JSON into the standalone HTML dashboard."""
    embedded = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return HTML_TEMPLATE.replace("__EMBEDDED_JSON__", embedded)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Carewell development status dashboard.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--run-checks", action="store_true", help="Run pytest and tsc --noEmit.")
    group.add_argument("--skip-checks", action="store_true", help="Skip running tests/typecheck.")
    group.add_argument(
        "--pytest-log",
        type=Path,
        default=None,
        help="Read captured pytest output from a log file and run tsc --noEmit.",
    )
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument("--html-out", type=Path, default=DEFAULT_HTML_OUT)
    args = parser.parse_args(argv)

    run_checks = args.run_checks or (not args.skip_checks and args.pytest_log is None)
    payload = build_status_payload(
        run_checks=run_checks,
        json_out=args.json_out,
        pytest_log=args.pytest_log,
    )

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.html_out.write_text(render_dashboard_html(payload), encoding="utf-8")

    print(
        f"Wrote {args.json_out} and {args.html_out} "
        f"({payload['summary']['completed_tasks']}/{payload['summary']['total_tasks']} tasks done, "
        f"pytest={payload['checks']['backend_pytest']['status']}, "
        f"tsc={payload['checks']['frontend_tsc']['status']})"
    )
    if (
        payload["checks"]["backend_pytest"]["status"] == "failed"
        or payload["checks"]["frontend_tsc"]["status"] == "failed"
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
