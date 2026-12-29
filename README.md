# Stacks Monitoring

Use the [Grafana dashboard](grafana/README.md) to check whether your Stacks node is keeping up, track Bitcoin block height and inspect signer eligibility and logs. This guide covers v2.x.

## Try it with an agent

```text
Read AGENTS.md in https://github.com/alexlmiller/stacks-monitoring.
Run the offline tests. Show me which values change when a registered
signer loses its grant and whether it stays eligible this cycle.
Leave live monitoring alone.
```

## Try it locally

From the repo root with Python 3.11, run `python3 -m unittest discover -s tests -v`. The [PoX tests](tests/test_pox_exporter.py) use recorded responses, so you can check eligibility without a node. Look for `OK`.

## Install

1. Check the [ports and network layout](docs/ARCHITECTURE.md). Use Grafana 10+, Prometheus or VictoriaMetrics, and a Bitcoin exporter for Bitcoin panels.
2. Collect metrics with [Prometheus](prometheus/README.md) or [Alloy](alloy/README.md). Keep the required [job, host and service labels](docs/LABELS.md) so dashboards and alerts match. Use one host value per node. Choose [Docker](docker/README.md) or [systemd](systemd/README.md) for Alloy.
3. Run the [PoX-5 exporter](exporters/pox-exporter/README.md#quick-start) for readiness panels and alerts. Use one scrape job. The full Alloy node example already does this. The [public-height exporter](exporters/stacks-block-exporter/README.md) contacts an external API. If you skip it, remove the `stacks-block-stats` job from the [sample scrape config](prometheus/scrape-configs.yml.example) to avoid false alerts.
4. [Import the dashboard](grafana/README.md#dashboard). Its log panels need Loki. For VictoriaLogs, use the [log alerts](docs/LOG_ALERTING.md). Enable metric rules in either Prometheus or Grafana to avoid duplicate alerts.

See [metric definitions](docs/METRICS.md), [troubleshooting](docs/TROUBLESHOOTING.md) and [v2 migration notes](CHANGELOG.md).

[MIT](LICENSE)
