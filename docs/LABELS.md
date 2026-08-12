# Label contract

Use the same labels for Prometheus metrics and log streams. The supplied
dashboard and alerts assume this contract.

## Required labels

| Label | Value |
|---|---|
| `job` | `stacks` |
| `host` | Stable node identifier, such as `stacks-mainnet-1` |
| `service` | One value from the table below |

Prometheus adds `instance` from the scrape target. Do not use it to join
services; use `host`.

## Service values

| `service` | Source |
|---|---|
| `stacks-node` | Stacks Core metrics or logs |
| `stacks-signer` | Stacks Signer metrics or logs |
| `bitcoin-node` | Bitcoin exporter metrics or bitcoind logs |
| `stacks-pox` | PoX-5 exporter metrics |
| `stacks-block-stats` | Optional public-height exporter metrics |
| `system` | Host metrics |

Every service on one physical or virtual node must use the same `host` value.
This is required for node, signer, and public-height comparisons.

## Log labels

Alloy emits the core labels above and, when parsed, uppercase `level` values:
`TRACE`, `DEBUG`, `INFO`, `WARN`, or `ERROR`.

The hub parsing example can also promote `source_file`, `component`,
`block_height`, `tx_id`, `block_id`, `peer_addr`, `signer_sig_hash`,
`public_key`, `signer_pubkey`, and `stackerdb_name`. Several of these are
high-cardinality. Remove them from `stage.labels` if they are not queried.

For VictoriaLogs ingestion, use the stable fields as stream fields:

```text
?_stream_fields=job,host,service,level
```

## PoX-5 cycle labels

Per-cycle PoX-5 metrics include both:

- `cycle="current"` or `cycle="next"` for dashboard selection
- `reward_cycle="<absolute-id>"` for boundary analysis

Relative labels follow the local node's `/v2/pox` cycle. They do not follow a
temporarily lagging PoX-5 contract cycle.

## Examples

```promql
# All services on one node
up{job="stacks",host="stacks-mainnet-1"}

# Next-cycle signer-manager eligibility
stacks_pox5_cycle_eligible{
  job="stacks",
  host="stacks-mainnet-1",
  service="stacks-pox",
  cycle="next"
}

# Local and public heights join on host
max by (host) (stacks_node_stacks_tip_height{service="stacks-node"})
max by (host) (stacks_api_latest_block_height{service="stacks-block-stats"})
```

```logql
{job="stacks",host="stacks-mainnet-1",service="stacks-signer",level="WARN"}
```

## Rules

- Keep `job`, `host`, and `service` stable.
- Do not place timestamps, secrets, or free-form messages in labels.
- Use a different `host` value for each monitored node.
- Change dashboard and alert selectors together if service names are changed.
