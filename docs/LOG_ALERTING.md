# Log-Based Alerting

Prometheus rules can only alert on metrics. Log-silence and log-content alerts require a log backend such as VictoriaLogs or Loki, or a recording rule that turns log counts into metrics.

## VictoriaLogs Provisioning

Use [`grafana/alerts/log-alerts-victorialogs.yaml.example`](../grafana/alerts/log-alerts-victorialogs.yaml.example) when Grafana has a VictoriaLogs datasource installed.

1. Copy the file into Grafana's alert provisioning directory.
2. Replace `VICTORIALOGS_DATASOURCE_UID` with your datasource UID.
3. Restart Grafana or reload provisioning.

The example queries aggregate all matching streams. For multi-node deployments,
copy the rules per host and add an exact `host="..."` matcher. Otherwise silence
alerts detect fleet-wide silence and content counts combine nodes.

The example includes:

| Alert | Window | Purpose |
|-------|--------|---------|
| `stacks-node-log-silence` | 3m + 3m for | Detects node service or log pipeline silence |
| `stacks-signer-log-silence` | 5m + 5m for | Detects signer service or log pipeline silence |
| `bitcoin-node-log-silence` | 10m + 10m for | Detects Bitcoin service or log pipeline silence |
| `stacks-signer-tenure-conflict` | 3m + 1m for | Detects repeated signer tenure warnings |
| `stacks-signer-protocol-version-consensus-failure` | 3m + 1m for | Detects repeated signer rejections when the network cannot agree on a signer protocol version |
| `stacks-node-pox5-prepare-ancestor-failure` | 3m + 1m for | Detects repeated reward-set failures at a PoX-5 cycle boundary |

## Query contract

Use the labels in [`LABELS.md`](LABELS.md). Log queries additionally expect an
uppercase `level` when the source provides one.

For VictoriaLogs, configure stream fields for efficient filtering:

```text
?_stream_fields=job,host,service,level
```

## Loki Equivalent Queries

If you use Loki alerting instead of VictoriaLogs, the same concepts map to LogQL:

```logql
absent_over_time({service="stacks-node"}[3m])
absent_over_time({service="stacks-signer"}[5m])
absent_over_time({service="bitcoin-node"}[10m])
sum(count_over_time({service="stacks-signer", level="WARN"} |~ "tenure" [3m])) > 5
sum(count_over_time({service="stacks-signer"} |= "No consensus on signer protocol version" [3m])) > 2
sum(count_over_time({service="stacks-node"} |= "Could not find prepare phase start ancestor while fetching reward set" [3m])) > 2
```

Use `absent_over_time` for silence detection. A bare `sum(count_over_time(...)) < 1` expression may produce no series when logs are absent, which prevents the alert from firing.

Keep these alerts separate from Prometheus rule files unless you first create log-derived metrics.

## PoX-5 boundary signals

The two PoX-5 boundary alerts intentionally match exact Core and Signer messages rather than broad error levels. A few isolated messages can occur while peers converge, so the examples require repeated failures. When either alert fires:

1. Compare local Stacks and Bitcoin heights with another mainnet source.
2. Check whether `/v2/pox` and the PoX-5 `get-pox-info` read-only call report the same reward cycle.
3. Confirm the node and signer releases are compatible with the active protocol epoch.
4. Look for the paired node and signer messages across multiple operators before treating the problem as host-local.

Repeated service restarts do not repair a network-wide activation or reward-set consensus failure and can obscure the original evidence.
