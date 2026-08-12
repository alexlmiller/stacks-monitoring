# Troubleshooting

Common issues and solutions for the Stacks monitoring stack.

## Metrics Issues

### No metrics appearing in Grafana

**Symptoms:**
- Dashboard shows "No data"
- Prometheus/VictoriaMetrics queries return empty

**Checklist:**

1. **Verify targets are up**
   ```bash
   # Check Alloy targets
   curl -s http://localhost:12345/api/v0/component/prometheus.scrape.stacks_node/targets | jq .
   ```

2. **Test metric endpoints directly**
   ```bash
   # Stacks node
   curl -s http://localhost:9153/metrics | head

   # Signer
   curl -s http://localhost:30001/metrics | head

   # Bitcoin
   curl -s http://localhost:9332/metrics | head
   ```

3. **Check remote write connectivity**
   ```bash
   # VictoriaMetrics
   curl -s http://monitoring-hub:8428/api/v1/status/tsdb

   # Test write
   curl -X POST http://monitoring-hub:8428/api/v1/import/prometheus \
     -d 'test_metric{job="test"} 1'
   ```

4. **Verify labels match dashboard variables**
   ```promql
   # Check what labels exist
   up{job=~".*stacks.*"}
   ```

### Metrics are delayed

**Symptoms:**
- Data appears minutes behind real-time
- Gaps in graphs

**Solutions:**

1. **Check scrape interval**
   ```alloy
   prometheus.scrape "stacks_node" {
     scrape_interval = "15s"  // Reduce if needed
   }
   ```

2. **Check remote write batching**
   ```alloy
   prometheus.remote_write "default" {
     queue_config {
       max_samples_per_send = 1000
       batch_send_deadline  = "5s"  // Reduce for faster sends
     }
   }
   ```

3. **Verify clock sync**
   ```bash
   timedatectl status
   ntpq -p
   ```

### High cardinality warnings

**Symptoms:**
- VictoriaMetrics/Prometheus warns about cardinality
- Query performance degrades

**Solutions:**

1. **Identify high-cardinality metrics**
   ```promql
   # Top metrics by series count
   topk(10, count by (__name__)({__name__!=""}))
   ```

2. **Drop unnecessary labels**
   ```alloy
   prometheus.relabel "drop_high_cardinality" {
     rule {
       action       = "labeldrop"
       regex        = "transaction_id|peer_address"
     }
   }
   ```

### PoX exporter down

Check the process and scrape endpoint:

```bash
systemctl status pox-exporter
curl -fsS http://localhost:9816/health
curl -fsS http://localhost:9816/metrics | head -50
```

Confirm Prometheus or Alloy targets the exporter with `service="stacks-pox"`.

### PoX API unreachable

The exporter must reach all three Core RPC endpoints locally:

```bash
curl -fsS http://localhost:20443/v2/info | jq .
curl -fsS http://localhost:20443/v3/tenures/info | jq .
curl -fsS http://localhost:20443/v2/pox | jq .
```

Check `STACKS_NODE_URL`, the Core RPC bind address, and local firewall rules.

### Wrong Stacks chain

Mainnet uses chain ID `0x00000001`. Compare the exporter and node values:

```bash
curl -fsS http://localhost:20443/v2/info | jq '.network_id, .server_version'
curl -fsS http://localhost:9816/metrics | grep -E 'stacks_pox_(chain_id|expected_chain|node_info)'
```

Correct `STACKS_NODE_URL` or `EXPECTED_CHAIN_ID`; do not suppress this alert on a mainnet signer.

### PoX-5 monitoring not configured

Set both required values in the exporter environment and restart it:

```bash
SIGNER_MANAGER_PRINCIPAL=SP123....signer-manager
SIGNER_PUBLIC_KEY=03abcdef...
```

The manager value must be the deployed contract principal, and the key must be the signer's 33-byte compressed public key encoded as 66 hex characters.

### PoX-5 contract read failed

Verify that PoX-5 is active, the node is synced, and these defaults are correct for mainnet:

```bash
POX5_CONTRACT_ADDRESS=SP000000000000000000002Q6VF78
POX5_CONTRACT_NAME=pox-5
```

Then inspect Core RPC logs and the `stacks_pox5_contract_up` metric. A wrong manager principal, malformed public key, unavailable contract, or RPC decoding error will keep the metric at `0`.

### PoX-5 contract not active

Compare the active contract reported by Core with the exporter configuration:

```bash
curl -fsS http://localhost:20443/v2/pox | jq -r .contract_id
```

It must equal `POX5_CONTRACT_ADDRESS.POX5_CONTRACT_NAME`. If it does not, verify the node version, mainnet chain ID, sync state, and PoX-5 activation before changing configuration. The exporter deliberately withholds contract-derived eligibility metrics while this check fails.

### PoX-5 contract cycle mismatch

Compare the burnchain-derived cycle with the cycle visible to the PoX-5 contract:

```promql
stacks_pox_current_cycle
stacks_pox5_contract_reward_cycle
stacks_pox5_contract_cycle_aligned
```

The exporter uses `/v2/pox` as the canonical source for the relative `current` and `next` labels, and includes the absolute cycle in the `reward_cycle` label. A short mismatch can occur while the first Stacks block of a new Bitcoin reward cycle is being processed. If it lasts more than a few minutes, check whether the Stacks tip is advancing and inspect the PoX-5 boundary log alerts below.

### PoX-5 manager not registered

Confirm the signer-manager completed its PoX-5 `register-signer` transaction and that it registered the same signer public key configured in the exporter. The contract-derived `stacks_pox5_manager_registered` metric must be `1`.

### PoX-5 signer key mismatch

Compare `SIGNER_PUBLIC_KEY` with the key returned by PoX-5 `get-signer-info` for the configured manager. Correct the exporter if it monitors the wrong key; otherwise investigate the manager's registration transaction before changing the signer.

### PoX-5 signer grant invalid

The configured manager/key pair is missing a signer-key grant or the grant was revoked. Existing registration can remain valid, but a subsequent `register-signer` transaction will fail until the manager grants the key again.

### PoX-5 cycle ineligible

Inspect the registration, key, and delegation components:

```promql
stacks_pox5_manager_registered
stacks_pox5_signer_key_matches
stacks_pox5_delegated_ustx{cycle="current"}
stacks_pox5_signer_set_min_ustx
stacks_pox5_signer_set_member{cycle="current"}
```

The eligibility metric requires a registered manager, matching signer key, delegated amount at or above the contract-reported signer-set minimum, and actual on-chain membership for the cycle.

### PoX-5 eligibility state mismatch

`stacks_pox5_threshold_membership_consistent{cycle="current|next"}` is `0` when the delegated amount's threshold result disagrees with `signer-set-contains-for-cycle`. This may be transient while a state-changing transaction is being processed. If it persists, inspect the absolute `reward_cycle` label, confirm the Stacks tip is advancing, and compare:

```promql
stacks_pox5_delegated_ustx
stacks_pox5_signer_set_min_ustx
stacks_pox5_signer_set_member
```

### PoX-5 next cycle ineligible

Inspect `stacks_pox5_delegation_shortfall_ustx{cycle="next"}` and `stacks_pox_blocks_until_prepare_phase`. Add or extend valid stake through the signer-manager before the prepare phase, then confirm `stacks_pox5_cycle_eligible{cycle="next"}` becomes `1`.

## Log Issues

### Logs not appearing

**Symptoms:**
- No logs in Grafana Explore
- Loki/VictoriaLogs queries return empty

**Checklist:**

1. **Verify Alloy can read logs**
   ```bash
   # For journal
   docker exec stacks-alloy-agent journalctl -u stacks-node -n 5

   # For files
   docker exec stacks-alloy-agent ls -la /var/log/
   ```

2. **Check Alloy pipeline status**
   ```bash
   curl -s http://localhost:12345/api/v0/component/loki.source.journal.stacks/targets
   ```

3. **Test log endpoint**
   ```bash
   # VictoriaLogs
   curl -s 'http://monitoring-hub:9428/select/logsql/query?query=*' | head

   # Loki
   curl -s 'http://monitoring-hub:3100/loki/api/v1/labels'
   ```

4. **Verify stream fields (VictoriaLogs)**
   ```bash
   # Should include job, host, service, level
   curl -s 'http://monitoring-hub:9428/select/logsql/streams'
   ```

### Level extraction not working

**Symptoms:**
- All logs show without `level` label
- Can't filter by `level="ERROR"`

**Solutions:**

1. **Verify log format matches regex**
   ```bash
   # Check actual log format
   journalctl -u stacks-node -o short-precise -n 5

   # Expected: INFO [timestamp] [file:line] message
   ```

2. **Test regex manually**
   ```bash
   echo 'INFO [1234.5] [src/main.rs:42] test message' | \
     grep -oP '^(?P<level>\w+)\s+\['
   ```

3. **Check pipeline order in Alloy config**
   - Level extraction must happen before `loki.write`

### Signer protocol version consensus failure

Repeated `No consensus on signer protocol version` rejections mean the signer cannot validate proposed blocks because the observed signer set has not converged on a protocol version. Check:

1. The Stacks node and signer are on releases compatible with the active epoch.
2. The Stacks and Bitcoin heights are advancing.
3. Other operators report the same rejection around the reward-cycle boundary.
4. The paired node-side PoX-5 ancestor failure below is present.

Treat a repeated, multi-operator signal as a network incident rather than repeatedly restarting an otherwise healthy local signer.

### PoX-5 prepare-phase ancestor failure

Repeated `Could not find prepare phase start ancestor while fetching reward set` errors mean Stacks Core cannot resolve the chain ancestor needed to calculate the PoX-5 reward set. Compare `stacks_pox_current_cycle` with `stacks_pox5_contract_reward_cycle`, verify the node tip is advancing, and check whether peers or other public nodes are stalled at the same height.

Preserve logs around the first failure. A restart may temporarily change symptoms without resolving a reward-cycle or activation-boundary consensus problem.

### Log volume too high

**Symptoms:**
- Disk filling quickly
- Alloy using high memory/CPU

**Solutions:**

1. **Add sampling for verbose services**
   ```alloy
   loki.process "sample_verbose" {
     stage.sampling {
       rate = 0.1  // Keep 10%
     }
   }
   ```

2. **Filter out noise**
   ```alloy
   stage.drop {
     expression = ".*(heartbeat|ping|health).*"
     drop_counter_reason = "noise"
   }
   ```

3. **Increase log retention limits**
   ```bash
   # VictoriaLogs
   --retentionPeriod=7d
   --storage.maxDiskSpace=50GB
   ```

## Alert Issues

### Alerts not firing

**Symptoms:**
- Known issues exist but no alerts
- Alert rules show as "inactive"

**Checklist:**

1. **Verify alert rules loaded**
   ```bash
   # Prometheus
   curl -s http://monitoring-hub:9090/api/v1/rules | jq '.data.groups[].rules[] | select(.name | contains("Stacks"))'

   # Grafana
   curl -s http://monitoring-hub:3000/api/v1/provisioning/alert-rules | jq '.[].title'
   ```

2. **Check evaluation errors**
   ```bash
   # Prometheus alerts page
   curl -s http://monitoring-hub:9090/api/v1/alerts | jq '.data.alerts[] | select(.state == "error")'
   ```

3. **Test alert conditions manually**
   ```promql
   # Should return results if alert should fire
   stacks_pox5_manager_registered == 0
   stacks_pox5_cycle_eligible{cycle="next"} == 0
   up{service="stacks-signer"} == 0
   ```

### Too many alerts

**Symptoms:**
- Alert fatigue
- Flapping alerts

**Solutions:**

1. **Adjust thresholds**
   ```yaml
   # Increase for duration
   for: 5m  # Wait 5 minutes before firing
   ```

2. **Add inhibition rules**
   ```yaml
   # Don't alert signer issues if node is down
   inhibit_rules:
     - source_match:
         alertname: StacksNodeDown
       target_match:
         alertname: StacksPoX5ManagerNotRegistered
   ```

3. **Group alerts**
   ```yaml
   route:
     group_by: ['alertname', 'host']
     group_wait: 30s
     group_interval: 5m
   ```

## Connection Issues

### Alloy can't reach targets

**Symptoms:**
- Targets show as "down"
- Connection refused errors

**Solutions:**

1. **Docker networking**
   ```yaml
   # Add to docker-compose for Linux
   extra_hosts:
     - "host.docker.internal:host-gateway"
   ```

2. **Firewall rules**
   ```bash
   # Check if ports are accessible
   nc -zv localhost 9153
   nc -zv localhost 30001
   nc -zv localhost 9332
   ```

3. **Service binding**
   ```bash
   # Verify services listen on expected interfaces
   netstat -tlnp | grep -E '9153|30001|9332'

   # Should show 0.0.0.0 or specific IP, not just 127.0.0.1
   ```

### Remote write failures

**Symptoms:**
- "remote write: connection refused" in logs
- Metrics not reaching storage

**Solutions:**

1. **Verify endpoint URL**
   ```bash
   # Test connectivity
   curl -v http://monitoring-hub:8428/api/v1/write

   # Should return 200 or 204 for empty write
   ```

2. **Check DNS resolution**
   ```bash
   nslookup monitoring-hub
   dig monitoring-hub
   ```

3. **Verify TLS if used**
   ```bash
   # Test with openssl
   openssl s_client -connect monitoring-hub:443
   ```

## Performance Issues

### High memory usage

**Symptoms:**
- Alloy OOM kills
- Container restarts

**Solutions:**

1. **Reduce batch sizes**
   ```alloy
   prometheus.remote_write "default" {
     queue_config {
       capacity          = 2500
       max_shards        = 4
       max_samples_per_send = 500
     }
   }
   ```

2. **Limit log buffer**
   ```alloy
   loki.source.journal "stacks" {
     max_age = "1h"  // Don't buffer too much history
   }
   ```

3. **Increase container limits**
   ```yaml
   deploy:
     resources:
       limits:
         memory: 1G  # Increase from 512M
   ```

### Slow dashboard loading

**Symptoms:**
- Grafana queries timeout
- Dashboards take 10+ seconds

**Solutions:**

1. **Add recording rules**
   ```yaml
   - record: stacks:signer_rejection_rate:5m
     expr: rate(stacks_signer_block_responses_sent{response_type="rejected"}[5m]) / rate(stacks_signer_block_responses_sent[5m])
   ```

2. **Reduce time range**
   - Default to 1h or 6h instead of 24h

3. **Optimize queries**
   ```promql
   # Before (slow)
   sum(rate(metric[5m])) by (host)

   # After (faster with filter)
   sum(rate(metric{job="stacks"}[5m])) by (host)
   ```

## Optional Public Block Reference

### Block reference exporter down

Check the optional service and local metrics endpoint:

```bash
systemctl status stacks-block-exporter
curl -fsS http://127.0.0.1:9817/health
curl -fsS http://127.0.0.1:9817/metrics
```

For Docker, use `docker compose ps` and `docker compose logs` in
`exporters/stacks-block-exporter`. Confirm the collector targets port `9817`
and labels it with `service="stacks-block-stats"` plus the local node's exact
`host` label.

### Block reference API unavailable

`stacks_block_exporter_up == 0` means the exporter process is running but its
latest external request failed validation, timed out, was rate limited, or
could not connect. The exporter deliberately does not log its configured URL,
because it might contain sensitive query parameters. Check general outbound
DNS/HTTPS access and review the configured URL in the protected environment
file. Avoid reducing the recommended 60-second scrape interval.

The exporter preserves its last validated height while unhealthy. This is for
graph continuity only; supplied dashboard and alert queries exclude it until
`stacks_block_exporter_up` returns to `1`.

### Node behind public reference

The alert requires the local node to remain more than 10 blocks behind a
currently healthy reference for five minutes. Compare all sources:

```promql
max by(host) (stacks_node_stacks_tip_height)
max by(host) (stacks_signer_stacks_node_height)
max by(host) (stacks_api_latest_block_height{service="stacks-block-stats"})
min by(host) (stacks_block_exporter_up{service="stacks-block-stats"})
```

Verify that the series share the same `host` label. The public value is an
advisory external observation and may briefly differ during indexing, reorg
handling, rate limiting, or provider incidents. Confirm local Core tip
progress, peers, logs, and another independent explorer before restarting or
rebuilding a node.

## Debug Commands

### Alloy Debug

```bash
# Component status
curl -s http://localhost:12345/api/v0/web/components | jq .

# Specific component
curl -s http://localhost:12345/api/v0/component/prometheus.scrape.stacks_node

# Pipeline graph
open http://localhost:12345/graph
```

### VictoriaMetrics Debug

```bash
# Active queries
curl http://localhost:8428/api/v1/status/active_queries

# TSDB status
curl http://localhost:8428/api/v1/status/tsdb

# Cardinality
curl http://localhost:8428/api/v1/status/tsdb | jq '.data.totalSeries'
```

### VictoriaLogs Debug

```bash
# Stream list
curl 'http://localhost:9428/select/logsql/streams?limit=100'

# Recent logs
curl 'http://localhost:9428/select/logsql/query?query=_time:5m'

# Stats
curl http://localhost:9428/metrics | grep vl_
```

## Getting Help

1. **Check logs first**
   ```bash
   docker logs stacks-alloy-agent --tail 100
   journalctl -u alloy -n 100
   ```

2. **Enable debug logging**
   ```alloy
   logging {
     level = "debug"
   }
   ```

3. **Open an issue**
   - Include: version, config (sanitized), error messages
   - https://github.com/alexlmiller/stacks-monitoring/issues
