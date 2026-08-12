# Prometheus Configuration

This directory contains Prometheus alert rules and scrape configuration examples for Stacks monitoring.

## Alert Rules

Copy `alerts/stacks.rules.yml` to your Prometheus rules directory:

```bash
# For Prometheus
cp alerts/stacks.rules.yml /etc/prometheus/rules/
cp alerts/pox.rules.yml /etc/prometheus/rules/

# Verify syntax
promtool check rules \
  /etc/prometheus/rules/stacks.rules.yml \
  /etc/prometheus/rules/pox.rules.yml

# Reload Prometheus
curl -X POST http://localhost:9090/-/reload
# OR
systemctl reload prometheus
```

### Alert Summary

| Alert | Severity | Condition |
|-------|----------|-----------|
| **StacksSignerDown** | Critical | Signer metrics unreachable for 3m |
| **StacksNodeDown** | Critical | Node metrics unreachable for 3m |
| **BitcoinNodeDown** | Critical | Bitcoin metrics unreachable for 3m |
| **StacksSignerHighRejection** | Warning | Block rejection rate > 50% |
| **StacksSignerStateConflicts** | Warning | State machine conflicts detected |
| **StacksSignerSlowResponse** | Warning | 95th percentile latency > 60s |
| **StacksNodeLowPeers** | Warning | Peer count < 10 |
| **StacksBlockExporterDown** | Warning | Optional reference exporter unreachable for 5m |
| **StacksBlockReferenceApiUnavailable** | Warning | Public latest-block response invalid for 5m |
| **StacksNodeBehindReference** | Warning | Local node >10 blocks behind a healthy reference for 5m |
| **StacksPoXWrongChain** | Critical | Exporter is not connected to mainnet |
| **StacksPoX5ContractNotActive** | Critical | Configured PoX-5 contract is not active |
| **StacksPoX5ContractReadFailed** | Warning | Required PoX-5 contract reads fail |
| **StacksPoX5ContractCycleMismatch** | Warning | Core and PoX-5 contract cycles disagree |
| **StacksPoX5ManagerNotRegistered** | Critical | Signer-manager is not registered |
| **StacksPoX5SignerKeyMismatch** | Critical | Registered and configured signer keys differ |
| **StacksPoX5SignerGrantInvalid** | Warning | Signer-key grant is missing or revoked |
| **StacksPoX5EligibilityStateMismatch** | Warning | Delegation threshold and signer-set membership disagree |
| **StacksPoX5CurrentCycleIneligible** | Critical | Current-cycle requirements are unmet |
| **StacksPoX5NextCycleEligibilityWarning** | Warning | Next-cycle requirements are unmet near prepare phase |
| **StacksPoX5NextCycleEligibilityUrgent** | Critical | Next-cycle requirements are unmet at or after the deadline |

Log-silence alerts require a log backend such as Loki or VictoriaLogs, or a log-derived metric. They are intentionally not included in these Prometheus-only rule files.

## Scrape Configuration

Add these jobs to your `prometheus.yml`:

```yaml
scrape_configs:
  # Stacks Node metrics
  - job_name: 'stacks-node'
    static_configs:
      - targets: ['your-node:9153']
        labels:
          host: 'stacks-node'
          service: 'stacks-node'

  # Stacks Signer metrics
  - job_name: 'stacks-signer'
    static_configs:
      - targets: ['your-node:30001']
        labels:
          host: 'stacks-node'
          service: 'stacks-signer'

  # PoX-5 signer-manager exporter
  - job_name: 'stacks-pox'
    scrape_interval: 60s
    scrape_timeout: 30s
    static_configs:
      - targets: ['your-node:9816']
        labels:
          host: 'stacks-node'
          service: 'stacks-pox'

  # Optional public block-height reference
  - job_name: 'stacks-block-stats'
    scrape_interval: 60s
    scrape_timeout: 15s
    static_configs:
      - targets: ['your-node:9817']
        labels:
          # Must match the corresponding node and signer host label.
          host: 'stacks-node'
          service: 'stacks-block-stats'

  # Bitcoin exporter metrics
  - job_name: 'bitcoin-node'
    static_configs:
      - targets: ['your-node:9332']
        labels:
          host: 'stacks-node'
          service: 'bitcoin-node'
```

### Using Alloy Instead

If you're using Grafana Alloy for metric collection (recommended), you don't need these scrape configs in Prometheus. Alloy will scrape and forward metrics directly.

See the [`../alloy`](../alloy) directory for Alloy configurations.

The public reference job is opt-in. Start
[`../exporters/stacks-block-exporter`](../exporters/stacks-block-exporter)
before adding it. Its rules produce no alert when the target was never
configured; Grafana equivalents use `noDataState: OK`.

## VictoriaMetrics

These alert rules are compatible with VictoriaMetrics and vmalert. To use with vmalert:

```bash
# Copy rules
cp alerts/stacks.rules.yml /etc/vmalert/rules/

# Start vmalert with rules
vmalert -rule="/etc/vmalert/rules/*.yml" \
        -datasource.url="http://victoriametrics:8428" \
        -notifier.url="http://alertmanager:9093"
```

## Alertmanager Configuration

Example Alertmanager route for Stacks alerts:

```yaml
route:
  receiver: 'default'
  routes:
    - match:
        severity: critical
      receiver: 'pagerduty-critical'
      continue: true
    - match_re:
        service: 'stacks.*|bitcoin.*'
      receiver: 'stacks-alerts'
      group_by: ['alertname', 'host']
      group_wait: 30s
      group_interval: 5m
      repeat_interval: 4h

receivers:
  - name: 'stacks-alerts'
    slack_configs:
      - channel: '#stacks-alerts'
        title: '{{ .Status | toUpper }}: {{ .CommonLabels.alertname }}'
        text: '{{ .CommonAnnotations.description }}'
```
