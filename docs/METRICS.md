# Metrics reference

This file lists metrics used by the supplied dashboard and alerts. Native
Stacks and Bitcoin services may expose additional series.

## Stacks Core

Default endpoint: `:9153/metrics`.

| Metric | Meaning |
|---|---|
| `stacks_node_stacks_tip_height` | Current Stacks tip height |
| `stacks_node_burn_block_height` | Current Bitcoin burn height |
| `stacks_node_neighbors_inbound` | Inbound Stacks peers |
| `stacks_node_neighbors_outbound` | Outbound Stacks peers |
| `stacks_node_mempool_outstanding_txs` | Transactions waiting in the mempool |
| `stacks_node_last_block_runtime` | Runtime cost of the last processed block |
| `stacks_node_last_block_transaction_count` | Transactions in the last processed block |

## Stacks Signer

Default endpoint: `:30001/metrics`.

| Metric | Meaning |
|---|---|
| `stacks_signer_current_reward_cycle` | Signer's current reward cycle |
| `stacks_signer_stacks_node_height` | Stacks height observed by the signer |
| `stacks_signer_stx_balance` | Signer transaction-account balance |
| `stacks_signer_nonce` | Signer transaction-account nonce |
| `stacks_signer_block_responses_sent` | Accepted or rejected block responses; label: `response_type` |
| `stacks_signer_block_validation_responses` | Node validation responses; label: `response_type` |
| `stacks_signer_block_proposals_received` | Block proposals received |
| `stacks_signer_block_pre_commits_sent` | Block pre-commits sent |
| `stacks_signer_block_response_latencies_histogram` | Block-response latency histogram |
| `stacks_signer_block_validation_latencies_histogram` | Node validation latency histogram |
| `stacks_signer_node_rpc_call_latencies_histogram` | Core RPC latency histogram |
| `stacks_signer_agreement_state_conflicts` | Signer state-machine conflicts |
| `stacks_signer_agreement_state_change_reasons` | Agreement-state changes by reason |

Signer 4.x does not emit registration state. Use the PoX-5 exporter for
registration, membership, and eligibility.

## Bitcoin exporter

Default endpoint: `:9332/metrics`.

| Metric | Meaning |
|---|---|
| `bitcoin_blocks` | Current Bitcoin height |
| `bitcoin_conn_in` | Inbound peers |
| `bitcoin_conn_out` | Outbound peers |
| `bitcoin_verification_progress` | Initial-block-download progress from `0` to `1` |
| `bitcoin_mempool_size` | Mempool transaction count |
| `bitcoin_mempool_bytes` | Mempool size in bytes |
| `bitcoin_size_on_disk` | Chain data size in bytes |

## PoX-5 exporter

Default endpoint: `:9816/metrics`.

### Health and chain

| Metric | Meaning |
|---|---|
| `stacks_pox_node_info_up` | Core returned a valid, stable chain anchor |
| `stacks_pox_up` | `/v2/pox` returned a valid snapshot fenced to that anchor |
| `stacks_pox_chain_id` | Numeric Core chain ID |
| `stacks_pox_expected_chain` | Chain ID matches `EXPECTED_CHAIN_ID` |
| `stacks_pox_node_info` | Metadata series with `chain_id` and `server_version` labels |
| `stacks_pox5_configured` | Both signer-manager inputs are nonempty; format validation occurs later |
| `stacks_pox5_active_contract` | `/v2/pox` names the configured PoX-5 contract |
| `stacks_pox5_contract_up` | Signer inputs are valid, the contract is active, and all required calls decode successfully |
| `stacks_pox5_info` | Metadata series with PoX-5 contract labels |

Health metrics fail closed. Derived metrics are withheld when their source
snapshot is invalid. If signer-manager inputs are absent, cycle metrics remain
available, `stacks_pox5_configured` is `0`, and contract-derived signer metrics
are withheld.

### Cycle

| Metric | Meaning |
|---|---|
| `stacks_pox_current_cycle` | Current reward cycle from `/v2/pox` |
| `stacks_pox_next_cycle` | Next reward cycle |
| `stacks_pox_current_burn_height` | Current Bitcoin burn height |
| `stacks_pox_blocks_until_prepare_phase` | Signed distance to the next prepare-phase boundary |
| `stacks_pox_blocks_until_reward_phase` | Blocks until the next reward phase |
| `stacks_pox_next_prepare_start_block` | Burn height of the prepare-phase boundary |
| `stacks_pox_next_reward_start_block` | Burn height of the next reward phase |
| `stacks_pox_cycle_length` | Reward-cycle length in burn blocks |
| `stacks_pox_prepare_length` | Prepare-phase length in burn blocks |
| `stacks_pox_reward_length` | Reward-phase length in burn blocks |

`stacks_pox_blocks_until_prepare_phase` becomes negative after the prepare
phase starts. A negative value means the next-cycle eligibility deadline has
passed; it does not mean the exporter is unhealthy.

### Signer-manager

| Metric | Meaning |
|---|---|
| `stacks_pox5_manager_registered` | Manager is registered |
| `stacks_pox5_signer_key_matches` | Registered key matches `SIGNER_PUBLIC_KEY` |
| `stacks_pox5_signer_grant_valid` | Manager has a valid grant for the signer key |
| `stacks_pox5_signer_set_min_ustx` | Contract-reported delegation threshold |
| `stacks_pox5_contract_reward_cycle` | Current cycle visible to PoX-5 contract state |
| `stacks_pox5_contract_cycle_aligned` | Contract cycle equals `/v2/pox` cycle |
| `stacks_pox5_delegated_ustx` | Delegated uSTX by cycle |
| `stacks_pox5_delegation_shortfall_ustx` | uSTX below threshold by cycle |
| `stacks_pox5_signer_set_member` | On-chain signer-set membership by cycle |
| `stacks_pox5_threshold_membership_consistent` | Threshold result agrees with membership by cycle |
| `stacks_pox5_cycle_eligible` | Registration, key, threshold, and membership all pass |

Per-cycle metrics include `cycle="current|next"` and an absolute
`reward_cycle` label. Grant validity is separate from eligibility: revoking a
grant blocks future registration calls but does not remove an existing
registration.

## Optional public-height exporter

Default endpoint: `:9817/metrics`.

| Metric | Meaning |
|---|---|
| `stacks_api_latest_block_height` | Last validated public Stacks height |
| `stacks_block_exporter_up` | Current public API refresh succeeded |
| `stacks_block_exporter_last_success_timestamp_seconds` | Time of the last valid response |

A failed refresh sets `stacks_block_exporter_up` to `0` but preserves the last
valid height and timestamp. Comparisons must require a current health value of
`1`; the supplied dashboard and alerts do.

## Queries

```promql
# Base target health
up{job="stacks"}

# Current and next PoX-5 eligibility
stacks_pox5_cycle_eligible{service="stacks-pox"}

# Prepare-phase deadline
last_over_time(stacks_pox_blocks_until_prepare_phase{service="stacks-pox"}[2m])
and on (host)
(last_over_time(stacks_pox_up{service="stacks-pox"}[2m]) == 1)
and on (host)
(last_over_time(up{job="stacks",service="stacks-pox"}[2m]) == 1)

# Signed local-minus-public height, only while the reference is healthy
(max by (host) (last_over_time(stacks_node_stacks_tip_height{service="stacks-node"}[2m]))
  - on (host)
 max by (host) (last_over_time(stacks_api_latest_block_height{service="stacks-block-stats"}[2m])))
and on (host)
(min by (host) (last_over_time(stacks_block_exporter_up{service="stacks-block-stats"}[2m])) == 1)
```

The dashboard exposes one template variable: `$host`.
