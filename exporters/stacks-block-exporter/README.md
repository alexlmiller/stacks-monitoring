# Stacks Block Exporter

Optional Prometheus exporter for comparing a local Stacks Core node with a
public block-height reference. By default it reads Hiro's mainnet latest-block
endpoint and exposes the validated height on port `9817`.

The exporter is deliberately separate from the PoX-5 exporter. Public API
availability cannot affect local node, signer, or PoX-5 monitoring, and users
who do not enable this exporter make no external requests.

## Privacy and trust model

Enabling the exporter sends periodic HTTPS requests to the configured API. The
API operator can observe your public source IP and request timing. The public
height is an advisory comparison, not a canonical consensus source: indexing
lag, reorg processing, rate limits, and API outages can all make it briefly
disagree with a healthy local node.

Use HTTPS for remote APIs. The exporter accepts any URL supported by Python's
URL client; it validates only that the JSON response contains a non-negative
integer `height`. It does not verify the provider, network, or chain. Do not put
credentials in `STACKS_BLOCK_EXPORTER_API_URL` unless the service manager
protects its environment file. The exporter never writes the URL into metrics
or logs.

## Docker

Run these commands from `exporters/stacks-block-exporter/`.

```bash
cp .env.example .env
chmod 600 .env
docker compose up -d
curl http://127.0.0.1:9817/metrics
```

The Compose example publishes the exporter on host loopback only. Set the
Prometheus or Alloy scrape target to `127.0.0.1:9817` when the collector runs
on the host. If the collector is another container, attach both containers to
a private network with `docker-compose.collector-network.yml` and scrape
`stacks-block-exporter:9817`. See [`docker/README.md`](../../docker/README.md).

## Systemd

```bash
sudo install -d -o root -g root -m 0755 /opt/stacks-block-exporter
sudo install -o root -g root -m 0755 \
  stacks-block-exporter.py \
  /opt/stacks-block-exporter/stacks-block-exporter.py
sudo install -o root -g root -m 0644 \
  systemd/stacks-block-exporter.service \
  /etc/systemd/system/stacks-block-exporter.service
sudo install -o root -g root -m 0600 \
  systemd/stacks-block-exporter.env \
  /etc/default/stacks-block-exporter
sudo systemctl daemon-reload
sudo systemctl enable --now stacks-block-exporter
```

The supplied native service binds to `127.0.0.1`.

## Configuration

| Environment variable | Default | Description |
|---|---|---|
| `STACKS_BLOCK_EXPORTER_API_URL` | `https://api.hiro.so/extended/v2/blocks/latest` | Latest-block JSON endpoint with a non-negative integer `height` field |
| `STACKS_BLOCK_EXPORTER_PORT` | `9817` | Metrics listen port |
| `STACKS_BLOCK_EXPORTER_LISTEN_ADDRESS` | `127.0.0.1` | Metrics listen address; Docker explicitly overrides this inside its isolated container |
| `STACKS_BLOCK_EXPORTER_TIMEOUT_SECONDS` | `10` | Finite, positive external request timeout in seconds |

The collector controls request frequency. The provided Alloy and Prometheus
examples scrape every 60 seconds to limit public API traffic.

## Metrics

The canonical metric and label catalog is
[`docs/METRICS.md`](../../docs/METRICS.md).

On a failed refresh, the exporter sets `stacks_block_exporter_up` to `0` and
preserves its last valid height and timestamp. Supplied comparison queries
require current health, so cached data cannot produce a divergence alert.

The HTTP server handles requests on separate threads, while a refresh lock
serializes concurrent `/metrics` calls and cache updates. `/health` does not
acquire that lock, so process-health checks remain responsive during a slow
external request.

## Scraping

Use `service="stacks-block-stats"`, `job="stacks"`, and the same `host` label
as the local Stacks node. Matching host labels allow the dashboard and alerts
to compare the two sources safely in multi-node installations.

- Alloy: [`../../alloy/snippets/stacks-block-exporter-scrape.alloy`](../../alloy/snippets/stacks-block-exporter-scrape.alloy)
- Prometheus: [`../../prometheus/scrape-configs.yml.example`](../../prometheus/scrape-configs.yml.example)

## Endpoints

| Path | Description |
|---|---|
| `/metrics` | Refresh the reference and return Prometheus metrics |
| `/health` | Exporter process health; external API health is reported by `stacks_block_exporter_up` |
