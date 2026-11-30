"""Struktur der GitHub-Workflows (SPEC 7). YAML-Bibliothek erforderlich, sonst Skip."""

from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="PyYAML nicht installiert - Workflow-Struktur wird nicht geprueft")

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def load(name: str) -> dict:
    data = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
    if True in data and "on" not in data:        # YAML 1.1: `on` wird zu True
        data["on"] = data.pop(True)
    return data


def test_sync_triggers_and_cron() -> None:
    wf = load("sync.yml")
    crons = [c["cron"] for c in wf["on"]["schedule"]]
    assert crons == ["41 5,7,10,14,18,22 * * *"]
    minute, hours, *rest = crons[0].split()
    assert minute == "41" and rest == ["*", "*", "*"]
    assert len(hours.split(",")) == 6 and len(hours.split(",")) >= 4
    assert "5" in hours.split(",")                                   # 6:41 MEZ / 7:41 MESZ: Recovery morgens
    inputs = wf["on"]["workflow_dispatch"]["inputs"]
    assert inputs["mode"]["options"] == ["sync", "backfill", "rescore", "reparse", "probe", "check"]
    assert inputs["mode"]["default"] == "sync" and inputs["probe_date"]["required"] is False


def test_sync_concurrency_permissions_timeout() -> None:
    wf = load("sync.yml")
    assert wf["concurrency"] == {"group": "garmin-sync", "cancel-in-progress": False}
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["sync"]
    assert "permissions" not in job
    assert job["timeout-minutes"] == 30 and job["runs-on"] == "ubuntu-latest"


def test_sync_steps_use_python_312_and_pinned_requirements() -> None:
    steps = load("sync.yml")["jobs"]["sync"]["steps"]
    uses = [s.get("uses", "") for s in steps]
    assert "actions/checkout@v4" in uses and "actions/setup-python@v5" in uses
    py = next(s for s in steps if s.get("uses", "").startswith("actions/setup-python"))
    assert str(py["with"]["python-version"]) == "3.12"
    assert py["with"]["cache-dependency-path"] == "sync/requirements.txt"
    assert any("pip install -r sync/requirements.txt" in s.get("run", "") for s in steps)


def test_sync_secrets_only_via_secrets_context() -> None:
    steps = load("sync.yml")["jobs"]["sync"]["steps"]
    run = next(s for s in steps if "sync.main" in s.get("run", ""))
    env = run["env"]
    for name in ("GARMIN_PERSONAL_API_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "OWNER_USER_ID"):
        assert env[name] == "${{ secrets.%s }}" % name
    text = (WF / "sync.yml").read_text(encoding="utf-8")
    assert "echo" not in text.lower().replace("keepalive", "")      # nichts wird ausgegeben
    assert "set -x" not in text and "ACTIONS_STEP_DEBUG" not in text


def test_sync_has_no_expression_injection_in_shell() -> None:
    """Workflow-Eingaben (inputs.*) duerfen nicht direkt in `run:` interpoliert werden, nur ueber env."""
    for step in load("sync.yml")["jobs"]["sync"]["steps"]:
        script = step.get("run", "")
        assert "${{" not in script, f"Ausdruck im run-Skript: {script!r}"
    run = next(s for s in load("sync.yml")["jobs"]["sync"]["steps"] if "sync.main" in s.get("run", ""))
    assert run["env"]["MODE"] == "${{ inputs.mode || 'sync' }}"
    assert run["env"]["PROBE_DATE"] == "${{ inputs.probe_date }}"
    assert "--mode" in run["run"] and "--date" in run["run"]


def test_sync_keepalive_is_separate_job_with_write_permission() -> None:
    wf = load("sync.yml")
    assert not any(s.get("name") == "Keepalive" for s in wf["jobs"]["sync"]["steps"])
    job = wf["jobs"]["keepalive"]
    assert job["needs"] == "sync"
    assert job["if"] == "always() && github.event_name == 'schedule'"
    assert job["permissions"] == {"contents": "write"}
    ka = next(s for s in job["steps"] if s.get("name") == "Keepalive")
    assert "45*86400" in ka["run"] and "--allow-empty" in ka["run"] and "git push" in ka["run"]
    assert ka is job["steps"][-1]


def test_deploy_workflow() -> None:
    wf = load("deploy.yml")
    push = wf["on"]["push"]
    assert push["branches"] == ["main"]
    assert push["paths"] == ["web/**", ".github/workflows/deploy.yml"]       # Keepalive-Commit loest kein Deploy aus
    assert "workflow_dispatch" in wf["on"]
    assert wf["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    assert wf["concurrency"] == {"group": "pages", "cancel-in-progress": True}
    build = wf["jobs"]["build"]
    assert build["defaults"]["run"]["working-directory"] == "web"
    runs = [s.get("run", "") for s in build["steps"]]
    assert "npm ci" in runs and "npm run typecheck && npm run build" in runs
    env = next(s["env"] for s in build["steps"] if "npm run build" in s.get("run", ""))
    assert env["VITE_BASE"] == "/${{ github.event.repository.name }}/"
    assert env["VITE_SUPABASE_URL"] == "${{ vars.VITE_SUPABASE_URL }}"          # Variablen, keine Secrets
    assert env["VITE_SUPABASE_ANON_KEY"] == "${{ vars.VITE_SUPABASE_ANON_KEY }}"
    assert "secrets." not in (WF / "deploy.yml").read_text(encoding="utf-8")
    assert wf["jobs"]["deploy"]["needs"] == "build"


def test_deploy_scripts_exist_in_package_json() -> None:
    import json
    pkg = json.loads((WF.parents[1] / "web" / "package.json").read_text(encoding="utf-8")) \
        if (WF.parents[1] / "web" / "package.json").exists() else None
    if pkg is None:
        pytest.skip("web/package.json fehlt")
    assert {"typecheck", "build"} <= set(pkg["scripts"])
