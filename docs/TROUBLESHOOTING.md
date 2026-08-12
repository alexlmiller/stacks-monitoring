# Troubleshooting and alert runbooks

## First checks

Run these before changing configuration or restarting services:

Commands below assume native services. For Docker, use the equivalent commands
in [`docker/README.md`](../docker/README.md), such as `docker compose ps` and
`docker compose logs`.

```bash
# Source endpoints
curl -fsS http://127.0.0.1:9153/metrics >/dev/null
curl -fsS http://127.0.0.1:30001/metrics >/dev/null
curl -fsS http://127.0.0.1:9332/metrics >/dev/null
curl -fsS http://127.0.0.1:9816/metrics \
  | grep -E '^(stacks_pox_(node_info_up|up)|stacks_pox5_(configured|active_contract|contract_up)) '

# Alloy
curl -fsS http://127.0.0.1:12345/-/ready
systemctl status alloy --no-pager
journalctl -u alloy -n 100 --no-pager
```

Then query:

```promql
up{job="stacks"}
```

Expected labels are defined in [`LABELS.md`](LABELS.md). If data is absent,
check in this order: source endpoint, collector target, remote-write/log output,
backend ingestion, dashboard datasource, dashboard labels.

## Signer down

Check `up{service="stacks-signer"}`, the signer process, and port `30001`.
Distinguish a stopped signer from an Alloy or network failure by curling the
endpoint locally. Preserve signer logs before restarting it.

## Node down

Check `up{service="stacks-node"}`, Core process state, and port `9153`. Also
query the Core RPC health endpoint used operationally by the node. If both
metrics and RPC are down, inspect Core logs, disk space, and memory before a
restart.

## Bitcoin down

Check `up{service="bitcoin-node"}`, the exporter, bitcoind RPC availability,
and port `9332`. Exporter failure does not prove bitcoind failure.

## High rejection

Compare accepted and rejected response increases over the alert window:

```promql
sum by (host, response_type) (
  increase(stacks_signer_block_responses_sent[10m])
)
```

Inspect rejection reasons in signer logs. Check Core/signer version
compatibility, node sync, validation latency, and whether other operators see
the same proposals. Do not assume every rejection is a local fault.

## State conflicts

Inspect `stacks_signer_agreement_state_conflicts` and surrounding signer logs.
Correlate conflicts with tenure changes, node tip movement, and peer/network
events. Escalate repeated growth; an isolated historical counter value is not
evidence of a current incident.

## Slow response

Check the signer response and Core RPC latency histograms, CPU, I/O, and Core
validation time. Confirm clocks are synchronized. Identify the slow dependency
before increasing the alert threshold.

## Low peers

Check both `stacks_node_neighbors_inbound` and
`stacks_node_neighbors_outbound`. Verify network reachability, advertised
address, firewall policy, and peer churn in Core logs.

## Bitcoin low peers

Check `bitcoin_conn_in + bitcoin_conn_out`, `getnetworkinfo`, outbound network
access, and bitcoind logs. Compare with the deployment's intended connection
limits before changing thresholds.

## Block production

Compare current Stacks and Bitcoin heights, Core tip age, peer count, and logs.
Determine whether only the local node is behind or block production is degraded
network-wide. Avoid rebuilding a node based only on a public indexer's height.

## Block stall

Confirm the Stacks height is unchanged across several samples while Bitcoin
continues to advance. Check Core logs for tenure, sortition, database, disk, and
RPC errors. Compare with another independent Stacks node before remediation.

## High proposals

Confirm the proposal counter increase and inspect tenure changes. High proposal
volume is informational unless paired with rejection, timeout, or conflict
signals.

<a id="pox-exporter-down"></a>

## PoX-5 exporter down

```bash
systemctl status pox-exporter --no-pager
curl -fsS http://127.0.0.1:9816/health
curl -fsS http://127.0.0.1:9816/metrics \
  | grep -E '^(stacks_pox_(node_info_up|up)|stacks_pox5_(configured|active_contract|contract_up)) '
```

`/health` is process liveness only. A slow, single-threaded `/metrics` scrape
can delay `/health`. Check Prometheus `up` and the stage gauges. Expected source
errors are represented in metrics; service logs are useful for startup failures
and crashes.

<a id="pox-api-unreachable"></a>

## Core PoX RPC unavailable

```bash
curl -fsS http://127.0.0.1:20443/v2/info | jq .
curl -fsS http://127.0.0.1:20443/v3/tenures/info | jq .
curl -fsS http://127.0.0.1:20443/v2/pox | jq .
```

Check `STACKS_NODE_URL`, Core RPC binding, firewall policy, and Core sync.
`stacks_pox_node_info_up` or `stacks_pox_up` identifies the failed stage.

## Wrong Stacks chain

Mainnet chain ID is `0x00000001`. Compare `/v2/info.network_id` with
`EXPECTED_CHAIN_ID` and `stacks_pox_chain_id`. Correct the endpoint or expected
chain; do not suppress this alert for a mainnet signer.

## PoX-5 monitoring not configured

Set both values and restart the exporter:

```text
SIGNER_MANAGER_PRINCIPAL=<deployed-contract-principal>
SIGNER_PUBLIC_KEY=<66-hex-character-compressed-key>
```

Cycle-only operation without these values is supported, but the supplied
configuration alert must then be disabled intentionally.

## PoX-5 contract read failed

Check `stacks_pox5_configured`, `stacks_pox5_active_contract`, and
`stacks_pox5_contract_up`. Validate manager/key formats and inspect Core RPC
logs. `/metrics` returns HTTP 200 on a read failure and withholds dependent
metrics; use the health gauges, not HTTP status, for diagnosis.

## PoX-5 contract not active

```bash
curl -fsS http://127.0.0.1:20443/v2/pox | jq -r .contract_id
```

The result must equal
`POX5_CONTRACT_ADDRESS.POX5_CONTRACT_NAME`. Verify Core version, chain ID,
sync, and protocol activation before changing the contract configuration.

## PoX-5 contract cycle mismatch

Compare:

```promql
stacks_pox_current_cycle
stacks_pox5_contract_reward_cycle
stacks_pox5_contract_cycle_aligned
```

A short mismatch can occur at a reward-cycle boundary before a Stacks block
anchors the new burn state. If persistent, confirm Core tip progress and inspect
the boundary errors in [`LOG_ALERTING.md`](LOG_ALERTING.md).

## PoX-5 manager not registered

Verify the configured principal and the manager's successful PoX-5
`register-signer` transaction. Confirm it registered the configured signer key.
`stacks_pox5_manager_registered` must become `1`.

## PoX-5 signer key mismatch

Compare `SIGNER_PUBLIC_KEY` with PoX-5 `get-signer-info` for the configured
manager. Correct the exporter only if it monitors the wrong key; otherwise
investigate the registration transaction and signer configuration.

## PoX-5 signer grant invalid

The manager/key grant is missing or revoked. Existing registration may remain
eligible, but a future `register-signer` call will fail. Re-establish the grant
through the signer-manager workflow before the next registration is required.

## PoX-5 cycle ineligible

```promql
stacks_pox5_manager_registered
stacks_pox5_signer_key_matches
stacks_pox5_delegated_ustx{cycle="current"}
stacks_pox5_signer_set_min_ustx
stacks_pox5_signer_set_member{cycle="current"}
```

Eligibility requires registration, matching key, delegation at or above the
threshold, and actual membership. Grant validity is reported separately.

## PoX-5 eligibility state mismatch

Threshold and membership reads are pinned to the same Core tip. A mismatch is
therefore real state at that tip, not a third-party indexer delay. Compare the
absolute `reward_cycle` labels, delegated amount, threshold, and membership.
Confirm a newer canonical tip resolves it; escalate if it persists.

## PoX-5 next cycle ineligible

Check:

```promql
stacks_pox5_cycle_eligible{cycle="next"}
stacks_pox5_delegation_shortfall_ustx{cycle="next"}
stacks_pox_blocks_until_prepare_phase
```

Add or extend valid delegated stake and confirm on-chain membership before the
prepare phase. A zero or negative prepare countdown means the deadline has
arrived or passed.

<a id="block-reference-exporter-down"></a>

## Public-height exporter down

This component is optional. Check its process and local endpoint:

```bash
systemctl status stacks-block-exporter --no-pager
curl -fsS http://127.0.0.1:9817/health
curl -fsS http://127.0.0.1:9817/metrics
```

Confirm the collector targets `9817` with `service="stacks-block-stats"` and
the same `host` label as Core.

<a id="block-reference-api-unavailable"></a>

## Public-height API unavailable

`stacks_block_exporter_up == 0` means the latest external request failed or its
JSON did not contain a valid non-negative integer `height`. Check outbound DNS,
network access, rate limits, and the protected API URL. The exporter preserves
the last valid height for graphs, but supplied comparisons ignore it while
unhealthy.

## Node behind public reference

Verify that local and reference series share `host`. Check local Core progress,
Bitcoin height, peers, and logs. The reference is advisory and can lag or jump
during indexing, reorg handling, rate limiting, or provider incidents. Confirm
with another independent source before restarting or rebuilding Core.

## Log pipeline

If logs are absent, verify in order: source permissions, Alloy source/process
components, `loki.write`, backend ingestion, datasource, and labels. See
[`LABELS.md`](LABELS.md) for stream fields and
[`LOG_ALERTING.md`](LOG_ALERTING.md) for alert queries.

## Signer protocol version consensus failure

Repeated `No consensus on signer protocol version` rejections mean observed
signers have not converged on a version for proposed blocks. Check Core and
signer release compatibility, node/Bitcoin progress, and reports from other
operators. Treat a repeated multi-operator signal as a network incident rather
than repeatedly restarting a healthy local signer.

## PoX-5 prepare-phase ancestor failure

Repeated `Could not find prepare phase start ancestor while fetching reward
set` errors mean Core cannot resolve the ancestor needed for the reward set.
Compare node and contract cycles, verify the tip advances, preserve logs around
the first failure, and check whether other nodes fail at the same boundary.

## Report an issue

Include release version, deployment method, sanitized config, exact error,
service state, relevant health metrics, and a bounded log excerpt. Remove
credentials, wallet material, IP addresses, and private hostnames.
