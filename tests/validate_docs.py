"""Validate documentation contracts that otherwise drift silently."""

import importlib.util
import json
import re
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = list(ROOT.rglob("*.md"))


def slugify_heading(heading):
    slug = heading.strip().lower()
    slug = re.sub(r"[^a-z0-9 _-]", "", slug)
    return re.sub(r"[ _]+", "-", slug)


def anchors(path):
    result = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if match:
            result.add(slugify_heading(match.group(1)))
        explicit = re.match(r'^<a\s+id="([a-z0-9_-]+)"></a>$', line)
        if explicit:
            result.add(explicit.group(1))
    return result


def local_links(path):
    for target in re.findall(r"\[[^]]*\]\(([^)]+)\)", path.read_text()):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = target.split("#", 1)[0]
        if target:
            yield target


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metric_headers(exposition):
    return set(re.findall(r"^# HELP ([a-zA-Z_:][a-zA-Z0-9_:]*) ", exposition, re.M))


def test_local_links():
    missing = []
    for path in DOCS:
        for target in local_links(path):
            if not (path.parent / target).resolve().exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    assert not missing, "missing local links:\n" + "\n".join(missing)


def test_runbook_anchors():
    available = anchors(ROOT / "docs" / "TROUBLESHOOTING.md")
    missing = []
    for rules_path in (
        ROOT / "prometheus" / "alerts" / "stacks.rules.yml",
        ROOT / "prometheus" / "alerts" / "pox.rules.yml",
    ):
        text = rules_path.read_text()
        for url in re.findall(r'runbook_url:\s*["\']([^"\']+)', text):
            if "#" in url and url.rsplit("#", 1)[1] not in available:
                missing.append(url)
    assert not missing, "missing runbook anchors:\n" + "\n".join(missing)


def test_exporter_metrics_documented():
    pox = load_module(
        "pox_exporter_docs",
        ROOT / "exporters" / "pox-exporter" / "pox-exporter.py",
    )
    block = load_module(
        "block_exporter_docs",
        ROOT / "exporters" / "stacks-block-exporter" / "stacks-block-exporter.py",
    )
    pox_lines = []
    pox._append_metric_headers(pox_lines)
    with mock.patch.object(block, "fetch_latest_block_height", return_value=1):
        block_metrics = block.generate_metrics(now=1)
    emitted = metric_headers("\n".join(pox_lines)) | metric_headers(block_metrics)
    docs = (ROOT / "docs" / "METRICS.md").read_text()
    missing = sorted(metric for metric in emitted if f"`{metric}`" not in docs)
    assert not missing, "undocumented exporter metrics: " + ", ".join(missing)


def test_v2_and_alloy_contracts():
    current_docs = "\n".join(
        path.read_text(encoding="utf-8") for path in DOCS if path.name != "CHANGELOG.md"
    )
    for removed in (
        "STACKER_ADDRESSES",
        "STACKER_API_URL",
        "stacks_pox_registered_next_cycle",
        "docs/INSTALLATION.md",
    ):
        assert removed not in current_docs, f"stale v1 reference: {removed}"

    alloy = "\n".join(path.read_text() for path in (ROOT / "alloy").rglob("*.alloy"))
    assert not re.search(r"(?<!sys\.)\benv\(", alloy), "deprecated Alloy env() call"


def test_dashboard_pox_queries_fail_closed():
    dashboard = json.loads(
        (ROOT / "grafana" / "dashboards" / "stacks-signer-overview.json").read_text()
    )
    panels = {panel["id"]: panel for panel in dashboard["panels"]}

    countdown = panels[706]
    assert countdown["fieldConfig"]["defaults"]["thresholds"]["steps"] == [
        {"color": "red", "value": None},
        {"color": "yellow", "value": 145},
        {"color": "green", "value": 720},
    ]
    assert "stacks_pox_up" in countdown["targets"][0]["expr"]

    for panel_id in (707, 708, 709, 710, 711, 712):
        expression = panels[panel_id]["targets"][0]["expr"]
        assert "stacks_pox5_contract_up" in expression, panel_id
        assert 'up{job="stacks", service="stacks-pox"' in expression, panel_id

    for panel_id in (709, 710):
        expression = panels[panel_id]["targets"][0]["expr"]
        assert "min by (host, cycle)" in expression
        assert "reward_cycle" not in expression.split(" and on(host)", 1)[0]


if __name__ == "__main__":
    tests = [
        value for name, value in globals().copy().items() if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"documentation contracts: {len(tests)} passed")
