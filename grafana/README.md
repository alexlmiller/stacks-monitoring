# Grafana Configuration

This directory contains the Grafana dashboard and alert configurations for Stacks monitoring.

## Dashboard

### Import via UI

1. Open Grafana
2. Go to **Dashboards** > **Import**
3. Upload `dashboards/stacks-signer-overview.json`
4. Select your Prometheus/VictoriaMetrics datasource and a Loki-compatible logs datasource
5. Click **Import**

### Import via Provisioning

Copy files to your Grafana provisioning directory:

```bash
# Create provisioning directories
mkdir -p /etc/grafana/provisioning/dashboards

# Copy dashboard
cp dashboards/stacks-signer-overview.json /var/lib/grafana/dashboards/

# Copy provisioning config
cp provisioning/dashboards.yml.example /etc/grafana/provisioning/dashboards/stacks.yml

# Restart Grafana
systemctl restart grafana-server
```

## Alerts

### Grafana Provisioned Alerts

If using Grafana's built-in alerting:

```bash
# Create provisioning directory
mkdir -p /etc/grafana/provisioning/alerting

# Copy alert rules
cp alerts/stacks-alerts.yaml /etc/grafana/provisioning/alerting/

# Optional VictoriaLogs log-based alerts
cp alerts/log-alerts-victorialogs.yaml.example /etc/grafana/provisioning/alerting/log-alerts-victorialogs.yaml

# Restart Grafana
systemctl restart grafana-server
```

The log-based alert example requires a VictoriaLogs datasource. Replace `VICTORIALOGS_DATASOURCE_UID` before provisioning it. It includes service-silence checks plus exact PoX-5 boundary signals for signer protocol-version consensus failures and node prepare-ancestor failures.

### Prometheus Alert Rules

If using Prometheus/VictoriaMetrics alerting (recommended for production):

See the [`../prometheus`](../prometheus) directory for Prometheus-format alert rules.

## Dashboard Panels

| Panel | Description | Data Source |
|-------|-------------|-------------|
| **System Gauges** | CPU, Memory, Disk, Load | Prometheus |
| **STX Height** | Current Stacks chain height | Prometheus |
| **BTC Height** | Current Bitcoin block height | Prometheus |
| **Peer Count** | Total inbound and outbound Stacks peer connections | Prometheus |
| **Reward Cycle** | Current PoX reward cycle | Prometheus |
| **To Next Cycle** | Blocks until next PoX prepare phase; requires optional PoX exporter | Prometheus |
| **PoX-5 Manager** | Signer-manager registration state | Prometheus |
| **Signer Key** | Registered key matches exporter configuration | Prometheus |
| **Signer Grant** | Signer-key grant remains valid | Prometheus |
| **Current Cycle** | Current-cycle threshold and on-chain membership eligibility | Prometheus |
| **Next Cycle** | Next-cycle threshold and on-chain membership eligibility | Prometheus |
| **Cycle Alignment** | `/v2/pox` and PoX-5 contract reward cycles agree | Prometheus |
| **Stacks Node Height Comparison** | Local node, signer, optional Hiro API height, and signed node-reference gap | Prometheus |
| **Alert States** | Current status of all alerts | Grafana |
| **Alert Events** | Timeline of alert firing/resolved | Prometheus |
| **Alert History** | Log history of alert events | Loki |
| **Node Log Volume** | Stacks node log activity breakdown | Loki |
| **Signer Log Volume** | Signer activity breakdown | Loki |
| **Node Logs - WARNs** | Warning-level node logs | Loki |
| **Signer Logs** | Live signer log stream | Loki |

## Variables

The dashboard uses these template variables:

| Variable | Description |
|----------|-------------|
| `host` | Filter by host label |

## Datasource Requirements

The dashboard requires two datasources:

1. **Prometheus/VictoriaMetrics** - For metrics (system gauges, heights, alerts)
2. **Loki-compatible logs datasource** - For logs (log volumes, log panels). VictoriaLogs can back these panels when it is exposed through a Loki-compatible query endpoint and configured in Grafana as a Loki datasource.

When importing, you'll be prompted to select these datasources.

The optional VictoriaLogs alert provisioning example uses the VictoriaLogs datasource plugin directly; the dashboard log panels use Grafana's Loki datasource type.

The Hiro API series is optional. Without `stacks-block-exporter`, the height
panel continues to show local node and signer data. When enabled, scrape the
exporter with `service="stacks-block-stats"` and the same `host` label as the
node. The public reference is hidden while exporter health is `0`.

## Customization

### Change Job Label

If your metrics use a different job label than `stacks`, update these in the JSON:

```json
{
  "expr": "{job=\"your-job-label\", service=\"stacks-node\"}"
}
```

### Change PoX Service Label

The `To Next Cycle` panel expects the PoX exporter to use `service="stacks-pox"`. If your scrape config still uses the older `service="pox-exporter"` label, update that panel query to match.

### Add More Hosts

The `host` variable will automatically discover all hosts with matching metrics. No changes needed.

### Change Time Range

Default time range is 1 hour. To change:
1. Set your preferred time range
2. Save dashboard with "Save current time range as dashboard default" checked
