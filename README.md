# Stacks Monitoring

Monitoring assets for a Stacks Core node, Stacks Signer, Bitcoin node, and
PoX-5 signer-manager. This documentation targets release `v2.x`.

## Try it with an agent

```text
Read AGENTS.md in https://github.com/alexlmiller/stacks-monitoring first.
Run the PoX exporter tests and show how they distinguish an eligible signer from a missing grant. Leave live monitoring untouched.
```

## Included

| Component | Purpose |
|---|---|
| Grafana dashboard | Node, signer, Bitcoin, PoX-5, logs, and optional public-height comparison |
| Prometheus and Grafana rules | Metric alerts for node, signer, Bitcoin, PoX-5, and the optional height reference |
| Grafana Alloy examples | Scrape metrics, collect logs, and forward telemetry |
| PoX-5 exporter | Read cycle and signer-manager eligibility from local Stacks Core |
| Public-height exporter | Optionally compare local height with a public reference API |

Supported metrics backends are Prometheus and VictoriaMetrics. Alloy can write
logs to Loki or VictoriaLogs. The supplied dashboard log panels use LogQL and
therefore require Loki. VictoriaLogs uses LogsQL through its Grafana plugin;
the repository supplies separate VictoriaLogs alert examples.

## Requirements

- Grafana 10 or newer
- Prometheus or VictoriaMetrics
- Stacks Core metrics on port `9153`
- Stacks Signer metrics on port `30001`
- A Bitcoin exporter on port `9332` for Bitcoin panels and alerts
- Grafana Alloy plus Loki for the supplied log panels, or VictoriaLogs for the
  supplied log-alert examples

## Install

### 1. Collect metrics

Choose one collector:

- Prometheus: copy and edit
  [`prometheus/scrape-configs.yml.example`](prometheus/scrape-configs.yml.example).
- Alloy: start with
  [`alloy/examples/node-vm-complete.alloy`](alloy/examples/node-vm-complete.alloy)
  and set `HOST_LABEL`, `METRICS_TARGET_URL`, and `LOGS_TARGET_URL`.

Use one stable `host` value for every service on the same node. See
[`docs/LABELS.md`](docs/LABELS.md).

### 2. Run the PoX-5 exporter

Required for PoX-5 readiness panels and alerts:

```bash
(
  cd exporters/pox-exporter
  cp .env.example .env
  chmod 600 .env
  # Set SIGNER_MANAGER_PRINCIPAL and SIGNER_PUBLIC_KEY in .env.
  docker compose up -d
)
curl -fsS http://127.0.0.1:9816/metrics \
  | grep -E '^(stacks_pox_(node_info_up|up)|stacks_pox5_(configured|active_contract|contract_up)) '
```

Scrape it every 60 seconds with a 30-second timeout and
`service="stacks-pox"`. The complete Alloy node example already includes this
target. For custom collectors, use the supplied Prometheus job or
[`alloy/snippets/pox-exporter-scrape.alloy`](alloy/snippets/pox-exporter-scrape.alloy),
not both.
Native installation is documented in
[`exporters/pox-exporter/README.md`](exporters/pox-exporter/README.md).

### 3. Add the optional public-height reference

Skip this step if local-only monitoring is preferred.
When using the Prometheus example, also remove or comment its
`stacks-block-stats` job; otherwise the configured but absent target alerts.

```bash
(
  cd exporters/stacks-block-exporter
  cp .env.example .env
  chmod 600 .env
  docker compose up -d
)
curl -fsS http://127.0.0.1:9817/health
```

Scrape it every 60 seconds with `service="stacks-block-stats"` and the same
`host` label as the local node. Enabling it sends requests to the configured
public API. See
[`exporters/stacks-block-exporter/README.md`](exporters/stacks-block-exporter/README.md).

### 4. Import Grafana assets

1. Import
   [`grafana/dashboards/stacks-signer-overview.json`](grafana/dashboards/stacks-signer-overview.json).
2. Select a Prometheus-compatible metrics datasource and a Loki datasource.
3. Install either the Prometheus rules or the Grafana-provisioned metric
   rules. Do not evaluate both copies.
4. Optionally install the VictoriaLogs log-alert example.

Exact commands and datasource requirements are in
[`grafana/README.md`](grafana/README.md) and
[`prometheus/README.md`](prometheus/README.md).

## Label contract

Use the required `job`, `host`, and `service` values in
[`docs/LABELS.md`](docs/LABELS.md). Dashboard joins and alerts depend on them.

## Documentation

| Document | Scope |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Data flow, ports, and deployment layouts |
| [`docs/LABELS.md`](docs/LABELS.md) | Canonical metric and log labels |
| [`docs/METRICS.md`](docs/METRICS.md) | Metric names and semantics |
| [`docs/LOG_ALERTING.md`](docs/LOG_ALERTING.md) | VictoriaLogs provisioning and Loki equivalents |
| [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) | Ordered diagnostics and PoX-5 runbook |
| [`alloy/README.md`](alloy/README.md) | Alloy examples and snippets |
| [`docker/README.md`](docker/README.md) | Docker Compose deployment |
| [`systemd/README.md`](systemd/README.md) | Native Alloy deployment |
| [`CHANGELOG.md`](CHANGELOG.md) | Release and v2 migration notes |

## License

[MIT](LICENSE)
