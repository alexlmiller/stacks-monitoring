"""Render dashboard PromQL as temporary recording rules for promtool."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "grafana" / "dashboards" / "stacks-signer-overview.json"


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


def expressions():
    dashboard = json.loads(DASHBOARD.read_text())
    for value in objects(dashboard):
        if value.get("datasource", {}).get("type") != "prometheus":
            continue
        expression = value.get("expr")
        if not expression:
            continue
        yield (
            expression.replace("$__rate_interval", "5m")
            .replace("$__interval", "5m")
            .replace("$host", "validation-host")
        )


def main():
    print("groups:")
    print("  - name: dashboard-promql-validation")
    print("    rules:")
    for index, expression in enumerate(expressions()):
        print(f"      - record: dashboard_validation_query_{index}")
        print("        expr: |")
        print(f"          {expression}")


if __name__ == "__main__":
    main()
