# Grafana Alloy

Alloy scrapes Stacks metrics, collects logs, and forwards them to storage. The
files in this directory are examples; review endpoints and credentials before
deployment.

## Choose a configuration

| File | Use |
|---|---|
| `examples/node-vm-complete.alloy` | Node agent: Core, signer, Bitcoin, PoX-5, system metrics, and logs |
| `examples/monitoring-hub-complete.alloy` | Optional log receiver and structured log parser |
| `snippets/stacks-node-scrape.alloy` | Core, signer, and Bitcoin scrape blocks |
| `snippets/pox-exporter-scrape.alloy` | PoX-5 scrape |
| `snippets/stacks-block-exporter-scrape.alloy` | Optional public-height scrape |
| `snippets/stacks-log-collection.alloy` | Journal and file sources |
| `snippets/stacks-level-extraction.alloy` | Log-level extraction |
| `snippets/stacks-log-parsing.alloy` | Structured Stacks log parsing |

The complete node example includes PoX-5 scraping. It does not include the
public-height exporter; add that snippet only after explicitly enabling the
exporter. Snippets expect metric output at
`prometheus.remote_write.default.receiver` and log output at
`loki.write.default.receiver`.

## Node-agent variables

| Variable | Default |
|---|---|
| `HOST_LABEL` | `stacks-node` |
| `METRICS_TARGET_URL` | `http://localhost:9090/api/v1/write` |
| `LOGS_TARGET_URL` | `http://localhost:3100/loki/api/v1/push` |
| `STACKS_NODE_METRICS` | `127.0.0.1:9153` |
| `STACKS_SIGNER_METRICS` | `127.0.0.1:30001` |
| `BITCOIN_METRICS` | `127.0.0.1:9332` |
| `POX_EXPORTER_METRICS` | `127.0.0.1:9816` |
| `STACKS_BLOCK_EXPORTER_METRICS` | `127.0.0.1:9817`; optional snippet only |

The Docker example also sets `HOST_PROC_PATH`, `HOST_ROOT_PATH`,
`HOST_SYS_PATH`, and `JOURNAL_PATH`; native installations use Alloy defaults.

Set `HOST_LABEL` to the same stable value for all services on one node.
Prometheus accepts remote write only when started with
`--web.enable-remote-write-receiver`; VictoriaMetrics accepts the documented
write endpoint by default.

## Deploy

Run file commands from `alloy/`.

Install Alloy using the
[official Linux instructions](https://grafana.com/docs/alloy/latest/set-up/install/linux/)
or use [`../docker/README.md`](../docker/README.md).

For the packaged Linux service:

```bash
sudo install -o root -g alloy -m 0640 \
  examples/node-vm-complete.alloy /etc/alloy/config.alloy
sudoedit /etc/default/alloy
sudo -u alloy alloy validate /etc/alloy/config.alloy
sudo systemctl reload alloy
curl -fsS http://127.0.0.1:12345/-/ready
curl -fsS http://127.0.0.1:12345/-/healthy
```

Use [`../systemd/README.md`](../systemd/README.md) when installing the supplied
standalone service instead of Grafana's package service.

## Log parsing

The node example extracts only `level` and stable service labels. The optional
hub parser can promote fields such as transaction IDs, block IDs, public keys,
and peer addresses. These fields are high-cardinality; remove them from
`stage.labels` unless they are required for queries.

For VictoriaLogs, configure only stable stream fields:

```text
?_stream_fields=job,host,service,level
```

## Verify

```bash
alloy validate /etc/alloy/config.alloy
systemctl status alloy
journalctl -u alloy -n 100 --no-pager
curl -fsS http://127.0.0.1:12345/-/ready
curl -fsS http://127.0.0.1:12345/-/healthy
```
