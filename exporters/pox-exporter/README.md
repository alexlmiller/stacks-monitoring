# Stacks PoX-5 Exporter

Prometheus exporter for PoX-5 mainnet cycle, signer-manager, and signer-set eligibility monitoring. It queries a local Stacks Core RPC endpoint and has no runtime dependencies outside the Python standard library.

## What it monitors

- Current and next PoX reward cycles
- Blocks remaining until prepare and reward phases
- Stacks chain ID and node version
- Signer-manager registration and registered signer key
- Signer-key grant validity
- Current-cycle and next-cycle delegated STX
- Signer-set threshold and derived eligibility

The exporter calls `/v2/info`, `/v2/pox`, and PoX-5 read-only contract functions. It does not require a Hiro extended API.

## Quick start

### Docker

```bash
cp .env.example .env
# Edit .env with the signer-manager principal and signer public key.
export STACKS_NODE_URL=http://stacks-node:20443
export SIGNER_MANAGER_PRINCIPAL=SP123....signer-manager
export SIGNER_PUBLIC_KEY=03abcdef...

docker compose up -d
```

### Systemd

```bash
sudo cp pox-exporter.py /opt/pox-exporter/
sudo cp systemd/pox-exporter.service /etc/systemd/system/
sudo cp systemd/pox-exporter.env /etc/default/pox-exporter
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

Cycle metrics remain available if signer-manager configuration is omitted. `stacks_pox5_configured` is `0` and contract-derived signer metrics are withheld until both signer-manager inputs are provided.

## Metrics

### Cycle and chain

| Metric | Description |
|---|---|
| `stacks_pox_up` | `/v2/pox` RPC health |
| `stacks_pox_node_info_up` | `/v2/info` RPC health |
| `stacks_pox_expected_chain` | Whether the node chain ID matches `EXPECTED_CHAIN_ID` |
| `stacks_pox_chain_id` | Numeric chain ID reported by the node |
| `stacks_pox_node_info` | Chain ID and server version labels |
| `stacks_pox_blocks_until_prepare_phase` | Blocks until the next prepare phase |
| `stacks_pox_blocks_until_reward_phase` | Blocks until the next reward phase |
| `stacks_pox_current_cycle` | Current reward cycle |
| `stacks_pox_next_cycle` | Next reward cycle |
| `stacks_pox_current_burn_height` | Current Bitcoin burn block height |
| `stacks_pox_next_prepare_start_block` | Next prepare-phase start height |
| `stacks_pox_next_reward_start_block` | Next reward-phase start height |
| `stacks_pox_cycle_length` | Cycle length returned by the node |
| `stacks_pox_prepare_length` | Prepare-phase length returned by the node |
| `stacks_pox_reward_length` | Derived reward-phase length |

### PoX-5 signer-manager

| Metric | Description |
|---|---|
| `stacks_pox5_configured` | Whether signer-manager inputs are configured |
| `stacks_pox5_contract_up` | Whether all required contract reads succeeded |
| `stacks_pox5_manager_registered` | Whether the signer-manager is registered |
| `stacks_pox5_signer_key_matches` | Whether the registered key matches `SIGNER_PUBLIC_KEY` |
| `stacks_pox5_signer_grant_valid` | Whether the signer-key grant exists and remains valid |
| `stacks_pox5_signer_set_min_ustx` | Contract-reported signer-set threshold |
| `stacks_pox5_contract_reward_cycle` | Contract-reported current reward cycle |
| `stacks_pox5_delegated_ustx{cycle="current|next"}` | Delegated amount by relative cycle |
| `stacks_pox5_delegation_shortfall_ustx{cycle="current|next"}` | Amount below the signer-set threshold |
| `stacks_pox5_cycle_eligible{cycle="current|next"}` | Derived registration, key, and threshold eligibility |

`stacks_pox5_cycle_eligible` verifies contract registration, signer-key equality, and delegated amount at or above the contract threshold. It does not claim that a signer is already present in a finalized reward set.

Grant validity is reported separately because revoking a grant prevents future registration calls but does not by itself remove an existing signer registration.

## Alerts

The supplied rules cover:

- exporter and Core RPC availability
- wrong-chain detection
- missing PoX-5 configuration
- contract read failures
- signer-manager registration and signer-key mismatch
- missing or revoked signer-key grant
- current-cycle ineligibility
- next-cycle eligibility warnings before the prepare phase

See [prometheus/alerts/pox.rules.yml](../../prometheus/alerts/pox.rules.yml).

## Endpoints

| Path | Description |
|---|---|
| `/metrics` | Prometheus exposition format |
| `/health` | Process health response |

## Requirements

- Python 3.9 or newer
- Access to a mainnet Stacks Core RPC endpoint
- PoX-5 active on the monitored chain for contract-derived metrics
