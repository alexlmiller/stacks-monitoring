# Docker deployment

## Files

| File | Purpose |
|---|---|
| `docker-compose.node.yml` | Alloy node agent |
| `docker-compose.exporter-network.yml` | Shared private exporter network |
| `docker-compose.public-height.yml` | Optional public-height scrape |
| `docker-compose.yml` | Alloy log hub, VictoriaMetrics, VictoriaLogs, and Grafana |
| `.env.example` | Shared variables |

The exporters are separate Compose projects under `exporters/`.

## Node agent

Run from this directory:

```bash
cp .env.example .env
chmod 600 .env
# Set HOST_LABEL, METRICS_TARGET_URL, and LOGS_TARGET_URL.
# Set JOURNAL_PATH=/run/log/journal if the host has no /var/log/journal.
docker compose -f docker-compose.node.yml config
docker compose -f docker-compose.node.yml up -d
docker compose -f docker-compose.node.yml logs --tail 100 alloy
curl -fsS http://127.0.0.1:12345/-/ready
curl -fsS http://127.0.0.1:12345/-/healthy
```

The Linux container mounts host `/proc`, `/sys`, root filesystem, and the
configured journal path for host telemetry. It reaches host services through
`host.docker.internal`; the Compose file supplies Linux's `host-gateway`
mapping. A container cannot reach any host service bound only to loopback. Bind
Core, signer, or Bitcoin metrics to a protected reachable interface when
needed. For Docker exporters, use the shared-network commands below or run
Alloy on the host.

### Docker exporter network

Configure the PoX exporter `.env` as described in its
[`README`](../exporters/pox-exporter/README.md). Create the network once, then
start both projects with their supplied override:

```bash
docker network inspect stacks-monitoring-exporters >/dev/null 2>&1 \
  || docker network create stacks-monitoring-exporters

(
  cd ../exporters/pox-exporter
  docker compose \
    -f docker-compose.yml \
    -f docker-compose.collector-network.yml \
    up -d
)

POX_EXPORTER_METRICS=pox-exporter:9816 \
  docker compose \
    -f docker-compose.node.yml \
    -f docker-compose.exporter-network.yml \
    up -d
```

To add the optional public-height reference, configure its `.env`, start it on
the same network, and load its Alloy snippet through the supplied override:

```bash
(
  cd ../exporters/stacks-block-exporter
  cp .env.example .env
  chmod 600 .env
  docker compose \
    -f docker-compose.yml \
    -f docker-compose.collector-network.yml \
    up -d
)

POX_EXPORTER_METRICS=pox-exporter:9816 \
STACKS_BLOCK_EXPORTER_METRICS=stacks-block-exporter:9817 \
docker compose \
  -f docker-compose.node.yml \
  -f docker-compose.exporter-network.yml \
  -f docker-compose.public-height.yml \
  up -d
```

Alloy accepts a configuration directory, so the override loads the complete
node configuration and the optional snippet without duplicating either file.

## Monitoring stack

```bash
cp .env.example .env
chmod 600 .env
# Set a non-default GF_SECURITY_ADMIN_PASSWORD.
docker compose config
docker compose up -d
```

Open Grafana at `http://127.0.0.1:3000`. This is a reference stack: images use
moving tags and the stack does not provision
datasources or metric alert rules automatically; follow
[`../grafana/README.md`](../grafana/README.md).

This stack stores logs in VictoriaLogs. The supplied dashboard's log panels use
Loki/LogQL and must be adapted to VictoriaLogs/LogsQL or omitted; the supplied
VictoriaLogs alert example works with the installed datasource plugin.

The Alloy hub listens for logs on port `3500`. Its metrics receiver block is
commented out, so node agents must remote-write metrics directly to
VictoriaMetrics at `http://<monitoring-host>:8428/api/v1/write` unless that
receiver is explicitly enabled.

## Variables

| Variable | Required | Purpose |
|---|---|---|
| `HOST_LABEL` | Node agent | Stable node label |
| `METRICS_TARGET_URL` | Node agent | Prometheus/VictoriaMetrics remote-write URL |
| `LOGS_TARGET_URL` | Node agent | Loki/VictoriaLogs push URL |
| `STACKS_NODE_METRICS` | No | Core metrics endpoint |
| `STACKS_SIGNER_METRICS` | No | Signer metrics endpoint |
| `BITCOIN_METRICS` | No | Bitcoin exporter endpoint |
| `POX_EXPORTER_METRICS` | No | PoX-5 exporter endpoint |
| `STACKS_BLOCK_EXPORTER_METRICS` | Public height | Public-height exporter endpoint |
| `GF_SECURITY_ADMIN_PASSWORD` | Monitoring stack | Grafana administrator password |
| `PROMETHEUS_RETENTION` | No | VictoriaMetrics retention period |
| `VICTORIALOGS_RETENTION` | No | VictoriaLogs retention period |

## Verify

```bash
docker compose -f docker-compose.node.yml ps
curl -fsS http://127.0.0.1:12345/-/ready
curl -fsS http://127.0.0.1:12345/-/healthy
curl -fsS http://127.0.0.1:9428/health
```

The official Alloy image does not include an HTTP client, so verification runs
from the host rather than a Compose healthcheck.

Inspect the Alloy component graph at `http://127.0.0.1:12345` only from a
trusted host. The node-agent example binds this port to host loopback.

The full-stack example publishes Grafana and backend ingestion/query ports on
all host interfaces. Restrict them with firewall rules, private networking, or
loopback bindings; add authentication and TLS before exposing them across an
untrusted network.
