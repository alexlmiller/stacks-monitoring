# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Consolidated v2 documentation around one install flow, label contract, metric reference, and alert runbook.
- Corrected Docker Alloy endpoint wiring, added PoX-5 scraping to the complete node example, and replaced deprecated Alloy `env()` calls with `sys.env()`.
- Added validation for documentation links, alert runbook anchors, exporter metric coverage, and Alloy configuration.
- Restricted the PoX-5 Docker port to host loopback and clarified Grafana datasource placeholder replacement.
- Health-gated PoX-5 dashboard values and selected the newest absolute cycle at reward-cycle boundaries.
- Added reproducible private-network overrides for Docker collectors and exporters.

## [2.0.0] - 2026-08-12

### Added

- PoX-5 mainnet signer-manager registration, signer-key grant, delegation threshold, on-chain membership, and current/next-cycle eligibility metrics.
- Boundary-safe absolute cycle labels and node/contract reward-cycle alignment monitoring.
- Stable Core-tip pinning, active PoX-contract verification, and fail-closed response validation.
- Stacks chain identity and node version metrics with wrong-chain alerting.
- Fixture-based exporter coverage for healthy, unregistered, missing-grant, below-threshold, next-cycle-ineligible, RPC-failure, malformed-response, wrong-contract, and unstable-tip states.
- Dashboard status panels for PoX-5 manager registration, signer-key matching, grant validity, cycle alignment, and current/next-cycle eligibility.
- VictoriaLogs alerts for repeated signer protocol-version consensus failures and PoX-5 prepare-ancestor failures at reward-cycle boundaries.
- CI validation for exporter tests, Python formatting, YAML/JSON, Prometheus rules, and Docker Compose configuration.
- Optional standard-library public block-height reference exporter with strict response validation and last-good continuity.
- Local, signer, and Hiro API height comparison with a signed node-reference gap in the Grafana dashboard.
- Health-gated Prometheus and Grafana alerts for exporter availability, public API availability, and sustained local-node lag.
- Opt-in Alloy and Prometheus scrape examples using the shared Stacks host-label schema.

### Changed

- PoX alerts now monitor PoX-5 contract state and signer-set eligibility before the prepare phase.
- Metrics documentation now reflects Stacks Core and Signer 4.x metric names.
- The PoX exporter reads all status from the local Stacks Core RPC endpoint and no longer requires an extended API.
- `stacks_pox_up` now requires a valid, coherent PoX snapshot rather than only a successful RPC response.
- `stacks_pox_blocks_until_prepare_phase` remains signed after the prepare-phase deadline, and `stacks_pox_next_prepare_start_block` continues to identify the actual boundary height.

### Removed

- Removed the legacy `STACKER_ADDRESSES` and `STACKER_API_URL` exporter settings.
- Removed `stacks_pox_registered_next_cycle`; use `stacks_pox5_cycle_eligible{cycle="next"}`.
- Removed the volatile `stacks_pox_info` series; use the dedicated cycle gauges, `stacks_pox_node_info`, and `stacks_pox5_info`.
- Retired `StacksRestackReminder`, `StacksRestackUrgent`, `StacksRestackReminderNoCheck`, and `StacksSignerNotRegistered` in favor of PoX-5 eligibility alerts.

### Migration Notes

- Existing PoX exporter deployments should refresh their environment file and set `SIGNER_MANAGER_PRINCIPAL` and `SIGNER_PUBLIC_KEY` to enable PoX-5 registration and eligibility monitoring.
- `STACKER_ADDRESSES` and `STACKER_API_URL` are no longer used by the PoX exporter; all PoX-5 state now comes from the configured local Stacks Core RPC endpoint.
- Update queries that use `stacks_pox_registered_next_cycle` or `stacks_pox_info`, and update alert routing or silences that refer to the retired alert names listed above.
- Native exporter installations now require Python 3.9 or newer.
- Use the supplied 60-second PoX exporter scrape interval and 30-second collector timeout for normally fast local Core reads; the timeout is not a worst-case exporter runtime bound.
- Install both `prometheus/alerts/stacks.rules.yml` and `prometheus/alerts/pox.rules.yml` when using Prometheus or VictoriaMetrics rule evaluation.
- The public-height exporter is optional. If enabled, scrape it with `service="stacks-block-stats"` and the same `host` label as the local Stacks node.

## [1.2.0] - 2026-05-27

### Added
- Optional VictoriaLogs Grafana alert provisioning example for Stacks node, signer, and Bitcoin log-silence alerts.
- Optional VictoriaLogs tenure-conflict alert for repeated WARN-level signer tenure messages.
- Log-based alerting documentation with VictoriaLogs provisioning notes and Loki equivalent queries.
- Dashboard `To Next Cycle` stat panel backed by the optional PoX exporter.
- `POX_EXPORTER_LISTEN_ADDRESS` support for the PoX exporter. Docker examples bind to `0.0.0.0`; systemd examples bind to `127.0.0.1`.

### Fixed
- Removed a stale Grafana alert-list `recovering` state filter that Grafana 10.4 rejects during dashboard rendering.
- Prometheus alert rules no longer include log-query syntax that Prometheus cannot evaluate.
- Updated dashboard, alerts, and docs to use current local metric names:
  - `stacks_node_stacks_tip_height`
  - `stacks_node_neighbors_inbound`
  - `stacks_node_neighbors_outbound`
  - `stacks_signer_current_reward_cycle`
  - `bitcoin_conn_in`
  - `bitcoin_conn_out`

### Changed
- Dashboard `Peer Count` now shows total inbound and outbound Stacks peer connections.
- Public dashboard and docs now consistently default to `job="stacks"`.
- PoX alert labels now use `service="stacks-pox"` while keeping scrape detection compatible with older `service="pox-exporter"` targets.
- Documentation now explicitly states that local-vs-Hiro block-height comparison metrics, alerts, and panels are intentionally out of scope.

### Removed
- Removed the stale `BitcoinBlockStall` alert, which did not provide useful signal.
- Removed obsolete Grafana JSON alert provisioning file in favor of YAML provisioning.
- Removed the documented `STACKERDB_SAMPLING_RATE` env override because Alloy's `env()` values are strings and do not type-check as numeric `stage.sampling.rate` values. Edit the sampling rate literal in the Alloy example instead.

### Migration Notes
- If your dashboard data uses a non-default job label, update dashboard queries and variables from `job="stacks"` to your label. Older examples also matched `job="crypto"`; 1.2.0 defaults to `stacks` only.
- If your PoX exporter still emits `service="pox-exporter"`, update the dashboard `To Next Cycle` panel query or rescrape it as `service="stacks-pox"`.
- If you previously set `STACKERDB_SAMPLING_RATE`, edit the `stage.sampling.rate` literal in your Alloy config instead.

## [1.1.0] - 2025-12-25

### Added
- Block production early warning alerts (StacksBlockProductionDegraded, StacksBlockProductionIssues, StacksBlockStall)
- Signer network indicator alerts (StacksSignerHighRejectionCount, StacksSignerHighProposalRate)
- Bitcoin low peers alert (BitcoinLowPeers)
- PoX exporter registration checking with STACKER_ADDRESSES env var
- STACKER_API_URL for extended API access (defaults to Hiro API, only used when STACKER_ADDRESSES is set)
- Grafana alerting YAML provisioning format (stacks-alerts.yaml)

### Changed
- Restack alerts now incorporate registration status (only fire if not registered)
- Added fallback alert for when registration checking is disabled
- Dashboard: Split signer warnings into Timeouts (orange), Invalid (red), and Other WARNs (yellow) for better visibility
- Dashboard: Split node warnings into Network Errors (orange) and Chain Errors (red)
- Alloy: Add 15% sampling for high-volume StackerDB messages. Note: the originally documented `STACKERDB_SAMPLING_RATE` env override was removed in 1.2.0 because it did not type-check correctly in Alloy.

## [1.0.0] - 2025-12-12

### Added
- Initial release
- Grafana dashboard for Stacks Signer monitoring
- Prometheus alert rules for Stacks Node, Signer, and Bitcoin
- Grafana Alloy snippets for log collection and parsing
- Docker deployment with docker-compose
- Systemd service files for native deployment
- Comprehensive documentation
