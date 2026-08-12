# Stacks PoX-5 exporter

Prometheus exporter for PoX-5 cycle, signer-manager, and signer-set
eligibility. It reads local Stacks Core RPC and uses only the Python standard
library.

## Snapshot model

The exporter gets a canonical tip from `/v3/tenures/info`, pins `/v2/pox` and
every PoX-5 read-only call to that tip, then verifies the burn tip and chain
identity. Normal Stacks-tip progress is accepted because stateful reads share
one anchor. Hiro's extended API is not used.

## Quick start

Run these commands from `exporters/pox-exporter/`.

### Docker

```bash
cp .env.example .env
chmod 600 .env
# Set SIGNER_MANAGER_PRINCIPAL and SIGNER_PUBLIC_KEY in .env.
docker compose up -d
curl -fsS http://127.0.0.1:9816/metrics \
  | grep -E '^(stacks_pox_(node_info_up|up)|stacks_pox5_(configured|active_contract|contract_up)) '
```

The Compose default reaches Core through `host.docker.internal:20443`. If Core
runs in another container, attach both projects to a private network and use
its container DNS name. For the supplied Docker Alloy agent, follow the exact
shared-network commands in [`docker/README.md`](../../docker/README.md).

### Systemd

```bash
sudo install -d -o root -g root -m 0755 /opt/pox-exporter
sudo install -o root -g root -m 0755 pox-exporter.py /opt/pox-exporter/pox-exporter.py
sudo install -o root -g root -m 0644 systemd/pox-exporter.service /etc/systemd/system/pox-exporter.service
sudo install -o root -g root -m 0600 systemd/pox-exporter.env /etc/default/pox-exporter
sudoedit /etc/default/pox-exporter
sudo systemctl daemon-reload
sudo systemctl enable --now pox-exporter
```

### Manual

```bash
export STACKS_NODE_URL=http://localhost:20443
export SIGNER_MANAGER_PRINCIPAL=SP123....signer-manager
export SIGNER_PUBLIC_KEY=03abcdef...
python3 pox-exporter.py
```

## Configuration

| Environment variable | Default | Description |
|---|---|---|
| `STACKS_NODE_URL` | `http://localhost:20443` | Local Stacks Core RPC endpoint |
| `POX_EXPORTER_PORT` | `9816` | Metrics listen port |
| `POX_EXPORTER_LISTEN_ADDRESS` | `0.0.0.0` | Metrics listen address |
| `POX5_CONTRACT_ADDRESS` | `SP000000000000000000002Q6VF78` | Mainnet PoX boot address |
| `POX5_CONTRACT_NAME` | `pox-5` | PoX-5 contract name |
| `SIGNER_MANAGER_PRINCIPAL` | empty | Signer-manager contract principal |
| `SIGNER_PUBLIC_KEY` | empty | Compressed signer public key as 66 hex characters |
| `EXPECTED_CHAIN_ID` | `0x00000001` | Expected Stacks mainnet chain ID |

Cycle metrics remain available when signer-manager configuration is omitted.
`stacks_pox5_configured` reports only whether both inputs are nonempty. Invalid
values fail later validation, set contract health to `0`, and withhold signer
metrics.

## Metrics

The canonical metric and label catalog is
[`docs/METRICS.md`](../../docs/METRICS.md). Important semantics:

- `stacks_pox_blocks_until_prepare_phase` becomes negative after the prepare
  phase starts.
- `current` and `next` are anchored to `/v2/pox`; `reward_cycle` preserves the
  absolute cycle ID.
- eligibility requires registration, signer-key equality, sufficient
  delegation, and on-chain membership.
- grant validity is separate: revocation blocks future registration calls but
  does not remove an existing registration.

## Failure behavior

`/metrics` fails closed while retaining enough stage metrics to identify the
source:

| Condition | Result |
|---|---|
| Anchor, burn tip, or network snapshot invalid | Node, PoX, and contract health are `0`; derived metrics are withheld |
| Anchor valid; `/v2/pox` invalid | Node metadata remains; PoX and contract health are `0` |
| Unconfigured, inactive contract, invalid input, or contract-call failure | Cycle metrics remain; contract health is `0`; signer metrics are withheld |
| Healthy configured scrape | All metrics are emitted |

`stacks_pox5_contract_up` is `1` only when both signer inputs are present, the
configured contract is active, and all required calls and decoding succeed.
Only anchor, burn-tip, or network instability retries the snapshot; contract
call and decoding failures do not.

## Alerts

The complete alert contract is
[`prometheus/alerts/pox.rules.yml`](../../prometheus/alerts/pox.rules.yml).

`StacksPoX5MonitoringNotConfigured` fires when either signer-manager input is
absent. Disable it only for intentional cycle-only monitoring. Registration,
key, threshold, or membership failures can also trigger eligibility alerts;
use alert inhibition if that fanout is unwanted.

## Endpoints

| Path | Description |
|---|---|
| `/metrics` | Prometheus exposition format |
| `/health` | Process health response |

`/health` is liveness only. `/metrics` returns HTTP 200 when a source stage
fails; stage health becomes `0` and dependent metrics are withheld. Expected
failures are represented in metrics rather than application logs.

The server is single-threaded and one scrape performs sequential Core calls.
The supplied 30-second collector timeout covers normally fast local RPC; it is
not a worst-case exporter runtime bound. Alert on Prometheus `up` and the stage
health metrics.

## Requirements

- Python 3.9 or newer
- Access to a mainnet Stacks Core RPC endpoint
- PoX-5 active on the monitored chain for contract-derived metrics
