# Architecture

## Data flow

```text
Stacks Core :9153 ─────┐
Stacks Signer :30001 ──┤
Bitcoin exporter :9332 ┤
PoX-5 exporter :9816 ──┼─> Alloy or Prometheus ─> Prometheus/VictoriaMetrics ─> Grafana
Public-height exporter :9817 ──┘  optional

systemd journal / files ─> Alloy ─> Loki/VictoriaLogs ─> Grafana
                                    ^
                                    └─ optional Alloy log hub
```

The PoX-5 exporter reads local Stacks Core RPC on port `20443`. The optional
public-height exporter reads a configured HTTPS endpoint. Neither is in the
request path of Stacks Core or the signer.

## Components

| Component | Default port | Role |
|---|---:|---|
| Stacks Core RPC | `20443` | Source for PoX-5 exporter reads |
| Stacks Core metrics | `9153` | Node metrics |
| Stacks Signer metrics | `30001` | Signer metrics |
| Bitcoin exporter | `9332` | Bitcoin metrics |
| PoX-5 exporter | `9816` | Local cycle and signer-manager metrics |
| Public-height exporter | `9817` | Optional public-height reference |
| Alloy HTTP server | `12345` | Health, component state, and debug UI |
| Alloy log receiver | `3500` | Optional remote-agent log ingestion |
| VictoriaMetrics | `8428` | Metrics storage and query |
| VictoriaLogs | `9428` | Log storage and query |
| Loki | `3100` | Alternative log storage and query |
| Grafana | `3000` | Dashboard and alerting |

The supplied Alloy node example remote-writes metrics directly to the configured
metrics backend. The optional Alloy hub example receives and parses logs; it
does not receive metrics unless its commented `prometheus.receive_http` block
is enabled and agents are pointed at it.

## Collection intervals

| Target | Supplied interval | Timeout |
|---|---:|---:|
| Stacks Core and signer | `10s` | Collector default |
| Bitcoin exporter | `10s` in Alloy; `30s` in Prometheus example | Collector default |
| PoX-5 exporter | `60s` | `30s` |
| Public-height exporter | `60s` | `15s` |

The PoX-5 exporter performs sequential, tip-pinned local RPC reads. Its
30-second collector timeout is sized for normally fast local RPC, not the
exporter's worst-case runtime. The public-height exporter performs one external
request per scrape; keep its 60-second interval to limit API traffic.

## Deployment layouts

### Direct

Run Alloy on the node host. Remote-write metrics and logs directly to the
storage backends. Use
[`alloy/examples/node-vm-complete.alloy`](../alloy/examples/node-vm-complete.alloy).

### Separate monitoring host

Run the same node agent and place Grafana, metrics storage, and log storage on a
separate host. Metrics still remote-write directly to the metrics backend. For
central log parsing, run
[`alloy/examples/monitoring-hub-complete.alloy`](../alloy/examples/monitoring-hub-complete.alloy)
on the monitoring host and point node log writes at port `3500`.

### Multiple nodes

Use one stable, unique `host` label per node. Keep the same `host` value across
that node's Core, signer, Bitcoin, PoX-5, system, and optional public-reference
targets. See [`LABELS.md`](LABELS.md).

## Optional public reference

The public-height exporter is advisory and isolated from local health checks.
It can be omitted without affecting node, signer, Bitcoin, or PoX-5 monitoring.
When enabled, its API provider can observe the source IP and request timing.
Dashboard and alert queries compare its height only while
`stacks_block_exporter_up == 1`.

## Network policy

- Keep Core RPC and exporter endpoints private.
- Bind native exporters to loopback when the collector is local.
- Restrict Alloy's debug UI to trusted networks.
- Authenticate and encrypt remote-write and log-ingestion traffic across
  untrusted networks.
- Expose only the backend and Grafana ports required by the deployment.
