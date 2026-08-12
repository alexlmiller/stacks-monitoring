# Metrics Reference

This document describes the key metrics available from Stacks node, signer, and Bitcoin services.

## Stacks Node Metrics

Exposed on port `9153` by default.

### Block Height

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_node_stacks_tip_height` | Gauge | Current Stacks block height |
| `stacks_node_burn_block_height` | Gauge | Current Bitcoin block height (burn chain) |

### Peer Network

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_node_neighbors_outbound` | Gauge | Outbound Stacks peer connections |
| `stacks_node_neighbors_inbound` | Gauge | Inbound Stacks peer connections |

### Mempool

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_node_mempool_outstanding_txs` | Gauge | Transactions received but not yet processed |
| `stacks_node_mempool_gc_count` | Counter | Mempool garbage-collection runs |
| `stacks_node_mempool_tx_confirm_times` | Histogram | Seconds from mempool receipt to first block processing |

### Performance

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_node_last_block_runtime` | Gauge | Execution runtime cost for the last processed block |
| `stacks_node_last_block_transaction_count` | Gauge | Transactions in the last processed block |
| `stacks_node_last_block_read_count` | Gauge | Execution read count for the last processed block |
| `stacks_node_last_block_write_count` | Gauge | Execution write count for the last processed block |

## Stacks Signer Metrics

Exposed on port `30001` by default.

### State

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_signer_current_reward_cycle` | Gauge | Current reward cycle number |
| `stacks_signer_stacks_node_height` | Gauge | Stacks height observed by the signer |
| `stacks_signer_stx_balance` | Gauge | Signer transaction account balance |
| `stacks_signer_nonce` | Gauge | Signer transaction account nonce |

Signer registration is not emitted by Stacks Signer 4.x. Use the PoX-5 exporter contract metrics for registration and eligibility.

### Block Responses

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `stacks_signer_block_responses_sent` | Counter | `response_type` | Blocks signed/rejected |
| `stacks_signer_block_validation_responses` | Counter | `response_type` | Node validation responses received |
| `stacks_signer_block_proposals_received` | Counter | none | Block proposals received |
| `stacks_signer_block_pre_commits_sent` | Counter | none | Block pre-commits sent |

Response types:
- `accepted` - Block was signed
- `rejected` - Block was rejected

### Performance

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_signer_block_response_latencies_histogram` | Histogram | Time to respond to blocks |
| `stacks_signer_block_validation_latencies_histogram` | Histogram | Validation time reported by the node |
| `stacks_signer_node_rpc_call_latencies_histogram` | Histogram | Stacks Core RPC latency by path |

### Consensus

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_signer_agreement_state_conflicts` | Counter | State machine conflicts |
| `stacks_signer_agreement_state_change_reasons` | Counter | Agreement state changes by reason |
| `stacks_signer_agreement_capitulation_latencies_histogram` | Histogram | Time to agree with the signer set |

## Bitcoin Metrics (via Exporter)

Exposed on port `9332` by default (bitcoin_exporter).

### Chain Status

| Metric | Type | Description |
|--------|------|-------------|
| `bitcoin_blocks` | Gauge | Current block height |
| `bitcoin_difficulty` | Gauge | Current mining difficulty |
| `bitcoin_hashrate` | Gauge | Network hash rate |

### Mempool

| Metric | Type | Description |
|--------|------|-------------|
| `bitcoin_mempool_size` | Gauge | Transactions in mempool |
| `bitcoin_mempool_bytes` | Gauge | Mempool size in bytes |
| `bitcoin_mempool_usage` | Gauge | Memory used by mempool |

### Network

| Metric | Type | Description |
|--------|------|-------------|
| `bitcoin_conn_in` | Gauge | Inbound Bitcoin peer connections |
| `bitcoin_conn_out` | Gauge | Outbound Bitcoin peer connections |
| `bitcoin_warnings` | Gauge | Network warnings active |

### Verification

| Metric | Type | Description |
|--------|------|-------------|
| `bitcoin_verification_progress` | Gauge | IBD progress (0-1) |
| `bitcoin_size_on_disk` | Gauge | Blockchain size in bytes |

## PoX Exporter Metrics

Exposed on port `9816` by default.

### Cycle Information

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_pox_up` | Gauge | 1 if `/v2/pox` produced a valid stable snapshot, 0 otherwise |
| `stacks_pox_current_cycle` | Gauge | Current PoX cycle number |
| `stacks_pox_next_cycle` | Gauge | Next PoX cycle number |
| `stacks_pox_current_burn_height` | Gauge | Current Bitcoin block height |
| `stacks_pox_blocks_until_prepare_phase` | Gauge | Blocks until prepare phase starts |
| `stacks_pox_blocks_until_reward_phase` | Gauge | Blocks until reward phase starts |
| `stacks_pox_next_prepare_start_block` | Gauge | Block where next prepare phase starts |
| `stacks_pox_next_reward_start_block` | Gauge | Block where next reward phase starts |

### Cycle Parameters

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_pox_cycle_length` | Gauge | Total cycle length reported by the node |
| `stacks_pox_prepare_length` | Gauge | Prepare phase length reported by the node |
| `stacks_pox_reward_length` | Gauge | Derived reward phase length |

`stacks_pox_blocks_until_prepare_phase` is signed and becomes negative once the prepare phase has begun. Negative values therefore mean the next-cycle eligibility deadline has passed, not that the exporter is unhealthy.

### PoX-5 signer-manager status

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_pox5_configured` | Gauge | Signer-manager inputs configured |
| `stacks_pox5_active_contract` | Gauge | `/v2/pox` identifies the configured PoX-5 contract as active |
| `stacks_pox5_contract_up` | Gauge | Required PoX-5 contract reads succeeded |
| `stacks_pox5_manager_registered` | Gauge | Signer-manager registered in PoX-5 |
| `stacks_pox5_signer_key_matches` | Gauge | Registered key matches configuration |
| `stacks_pox5_signer_grant_valid` | Gauge | Signer-key grant exists and is valid |
| `stacks_pox5_signer_set_min_ustx` | Gauge | Contract-reported signer-set threshold |
| `stacks_pox5_contract_reward_cycle` | Gauge | Current reward cycle visible to the PoX-5 contract |
| `stacks_pox5_contract_cycle_aligned` | Gauge | PoX-5 contract cycle agrees with `/v2/pox` |
| `stacks_pox5_delegated_ustx` | Gauge | Delegated uSTX with `cycle="current|next"` |
| `stacks_pox5_delegation_shortfall_ustx` | Gauge | uSTX below threshold by relative cycle |
| `stacks_pox5_signer_set_member` | Gauge | On-chain membership by relative and absolute cycle |
| `stacks_pox5_threshold_membership_consistent` | Gauge | Delegation threshold and membership agree |
| `stacks_pox5_cycle_eligible` | Gauge | Registration, key, threshold, and membership eligibility by cycle |

The PoX-5 metrics require `SIGNER_MANAGER_PRINCIPAL` and `SIGNER_PUBLIC_KEY`. Contract state is read from the local Stacks Core node and pinned to the canonical block ID returned by `/v3/tenures/info`.

Per-cycle PoX-5 metrics have `cycle="current|next"` and `reward_cycle="<absolute-id>"` labels. Relative labels follow `/v2/pox`, not the potentially lagging contract cycle at a reward-cycle boundary.

## Optional Public Block-Height Reference

The separate `stacks-block-exporter` exposes a public reference on port `9817`.
It is disabled unless an operator starts and scrapes it, so local node, signer,
Bitcoin, and PoX-5 monitoring remain independent of third-party availability.

| Metric | Type | Description |
|--------|------|-------------|
| `stacks_api_latest_block_height` | Gauge | Last strictly validated public Stacks block height |
| `stacks_block_exporter_up` | Gauge | `1` when the current public API refresh succeeds |
| `stacks_block_exporter_last_success_timestamp_seconds` | Gauge | Unix timestamp of the last valid public response |

Failed refreshes preserve the last valid height for continuity and set
`stacks_block_exporter_up` to `0`. Comparisons and alerts must require the
health metric to equal `1`; the supplied queries do so.

The default endpoint is Hiro's mainnet API. This is an advisory reference, not
a canonical consensus source, and can temporarily lag during indexing, reorg
handling, rate limiting, or service incidents.

## Alloy Self-Metrics

Exposed on port `12345` at `/metrics`.

### Targets

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `alloy_component_target_up` | Gauge | `component`, `target` | Target health (1=up) |
| `alloy_component_scrape_duration_seconds` | Histogram | `component` | Scrape latency |

### Log Processing

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `loki_process_entries_total` | Counter | `component` | Log entries processed |
| `loki_write_bytes_total` | Counter | `component` | Bytes sent to Loki |
| `loki_write_sent_entries_total` | Counter | `component` | Entries sent |

## Example Queries

### Stacks Health

```promql
# Current block height
stacks_node_stacks_tip_height{job="stacks"}

# Signed local-vs-public gap (positive means the local node is ahead)
(max by(host) (last_over_time(stacks_node_stacks_tip_height{host="stacks-node"}[2m]))
  - on(host)
 max by(host) (last_over_time(stacks_api_latest_block_height{host="stacks-node",service="stacks-block-stats"}[2m])))
and on(host)
(min by(host) (last_over_time(stacks_block_exporter_up{host="stacks-node",service="stacks-block-stats"}[2m])) == 1)

# Blocks per hour
rate(stacks_node_stacks_tip_height[1h]) * 3600

# PoX-5 signer-manager registration status
stacks_pox5_manager_registered{job="stacks"}

# Next-cycle eligibility
stacks_pox5_cycle_eligible{job="stacks", cycle="next"}

# Rejection rate (last 5 minutes)
rate(stacks_signer_block_responses_sent{response_type="rejected"}[5m])
/ rate(stacks_signer_block_responses_sent[5m])
```

### Performance

```promql
# P95 signer response latency
histogram_quantile(0.95, rate(stacks_signer_block_response_latencies_histogram_bucket[5m]))
```

### Network Health

```promql
# Peer count
stacks_node_neighbors_outbound{job="stacks"}

# Total Stacks peer connections
stacks_node_neighbors_inbound{job="stacks"} + stacks_node_neighbors_outbound{job="stacks"}

# Bitcoin peer connections
bitcoin_conn_in{job="stacks"} + bitcoin_conn_out{job="stacks"}

# Bitcoin sync status
bitcoin_verification_progress{job="stacks", service="bitcoin-node"}
```

### PoX Cycle

```promql
# Blocks until the next prepare phase starts
last_over_time(stacks_pox_blocks_until_prepare_phase{service="stacks-pox"}[5m])

# Eligibility for the next cycle
stacks_pox5_cycle_eligible{service="stacks-pox", cycle="next"}
```

### Recording Rules

Add these to your Prometheus/VictoriaMetrics for efficiency:

```yaml
groups:
  - name: stacks_recording
    rules:
      # Signer rejection rate
      - record: stacks:signer_rejection_rate:5m
        expr: |
          rate(stacks_signer_block_responses_sent{response_type="rejected"}[5m])
          / rate(stacks_signer_block_responses_sent[5m])

      # Signer response P95
      - record: stacks:signer_response_p95:5m
        expr: |
          histogram_quantile(0.95, rate(stacks_signer_block_response_latencies_histogram_bucket[5m]))
```

## Dashboard Variables

The included Grafana dashboard uses these variables:

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `$datasource` | datasource | - | Prometheus/VictoriaMetrics datasource |
| `$logs_datasource` | datasource | - | Loki/VictoriaLogs datasource |
| `$job` | query | `stacks` | Job label filter |
| `$host` | query | `.*` | Host label filter |

## Cardinality Notes

To keep metric cardinality manageable:

1. **Static Labels Only**: Avoid high-cardinality labels (transaction IDs, peer addresses)
2. **Use Recording Rules**: Pre-aggregate frequently-used queries
3. **Limit Histograms**: Keep bucket counts reasonable
4. **Host Label**: Use consistent naming (`stacks-node-1`, not timestamps)

Estimated series per node:
- Stacks node: ~50 series
- Stacks signer: ~30 series
- Bitcoin exporter: ~20 series
- Total: ~100 series per monitored host
