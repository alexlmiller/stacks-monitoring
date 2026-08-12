# Grafana

## Dashboard

Run file commands from `grafana/`.

### Import in the UI

1. Open **Dashboards > Import**.
2. Upload `dashboards/stacks-signer-overview.json`.
3. Select a Prometheus-compatible datasource for metrics and a Loki datasource
   for logs.

The dashboard log panels use LogQL and require Loki. VictoriaLogs uses LogsQL
through its Grafana datasource plugin; use the supplied VictoriaLogs alert
example or adapt the dashboard queries before selecting that backend.

### Provision from files

File provisioning does not process dashboard import inputs. Create a
provisioning copy and replace both datasource placeholders with real Grafana
datasource UIDs before installation:

```bash
cp dashboards/stacks-signer-overview.json /tmp/stacks-signer-overview.json
# Replace METRICS_UID and LOGS_UID before running these commands.
sed -i \
  -e 's/${DS_PROMETHEUS}/METRICS_UID/g' \
  -e 's/${DS_LOKI}/LOGS_UID/g' \
  /tmp/stacks-signer-overview.json
test "$(grep -Ec '\$\{DS_(PROMETHEUS|LOKI)\}' /tmp/stacks-signer-overview.json)" -eq 0
sudo install -d /var/lib/grafana/dashboards
sudo install -m 0644 /tmp/stacks-signer-overview.json \
  /var/lib/grafana/dashboards/stacks-signer-overview.json
sudo install -m 0644 provisioning/dashboards.yml.example \
  /etc/grafana/provisioning/dashboards/stacks.yml
sudo systemctl restart grafana-server
```

## Metric alerts

Choose one evaluator:

- Prometheus or vmalert: use `../prometheus/alerts/*.rules.yml`.
- Grafana Alerting: use `alerts/stacks-alerts.yaml`.

Do not evaluate both copies unless duplicate notifications are intended.

For Grafana provisioning:

```bash
cp alerts/stacks-alerts.yaml /tmp/stacks-alerts.yaml
# Replace METRICS_UID before running this command.
sed -i 's/PROMETHEUS_DATASOURCE_UID/METRICS_UID/g' /tmp/stacks-alerts.yaml
test "$(grep -c PROMETHEUS_DATASOURCE_UID /tmp/stacks-alerts.yaml)" -eq 0
sudo install -m 0644 /tmp/stacks-alerts.yaml \
  /etc/grafana/provisioning/alerting/stacks-alerts.yaml
sudo systemctl restart grafana-server
```

The Prometheus and Grafana files cover the same systems but are separate rule
implementations; thresholds and grouping are not guaranteed to be identical.
Treat the selected file as the alert contract for that deployment.

## Log alerts

`alerts/log-alerts-victorialogs.yaml.example` contains service-silence and
exact PoX-5 boundary-message alerts. Before provisioning it:

1. Replace every `VICTORIALOGS_DATASOURCE_UID`.
2. Verify logs use the label contract in `../docs/LABELS.md`.
3. Install the file and restart Grafana.

Loki equivalents are in [`../docs/LOG_ALERTING.md`](../docs/LOG_ALERTING.md).

## Dashboard data contract

- labels defined in [`../docs/LABELS.md`](../docs/LABELS.md)
- Grafana 10 or newer
- a Prometheus-compatible metrics datasource
- a Loki datasource for log panels

The public-height series is optional. Without it, local node and signer heights
remain visible. The reference is hidden while
`stacks_block_exporter_up != 1`.

PoX-5 detail panels show `N/A` when the scrape or required stage is unhealthy.
Distinguish missing configuration, an inactive contract, and invalid reads with
`stacks_pox5_configured`, `stacks_pox5_active_contract`, and
`stacks_pox5_contract_up`.

The dashboard has one variable: `host`. To change job or service labels, update
the dashboard queries and alert selectors together.
