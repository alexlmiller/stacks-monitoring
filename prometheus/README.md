# Prometheus and vmalert

## Scrape configuration

Run file commands from `prometheus/`.

Copy the jobs from [`scrape-configs.yml.example`](scrape-configs.yml.example)
into `prometheus.yml`. The example enforces the required `job="stacks"`,
`host`, and `service` labels.

Supplied exporters bind loopback by default. Use `127.0.0.1` when Prometheus is
co-located, or explicitly bind a firewalled private interface for a central
Prometheus. The Alloy node agent avoids exposing exporter ports remotely.

The canonical intervals and timeout caveats are in
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#collection-intervals).

If Alloy scrapes metrics, do not duplicate the same targets in Prometheus.
After deployment, verify every configured target exists and equals `1`:

```promql
up{job="stacks"}
```

An `up == 0` rule cannot detect a target omitted from scrape configuration.

## Alert rules

Install both files:

```bash
sudo install -m 0644 alerts/stacks.rules.yml /etc/prometheus/rules/stacks.rules.yml
sudo install -m 0644 alerts/pox.rules.yml /etc/prometheus/rules/pox.rules.yml
promtool check rules \
  /etc/prometheus/rules/stacks.rules.yml \
  /etc/prometheus/rules/pox.rules.yml
```

Reference the directory from `prometheus.yml`:

```yaml
rule_files:
  - /etc/prometheus/rules/*.rules.yml
```

Reload with your service manager. The HTTP reload endpoint works only when
Prometheus starts with `--web.enable-lifecycle`:

```bash
curl -fsS -X POST http://127.0.0.1:9090/-/reload
```

For vmalert:

```bash
sudo install -m 0644 alerts/stacks.rules.yml /etc/vmalert/rules/stacks.rules.yml
sudo install -m 0644 alerts/pox.rules.yml /etc/vmalert/rules/pox.rules.yml
vmalert \
  -rule='/etc/vmalert/rules/*.yml' \
  -datasource.url='http://victoriametrics:8428' \
  -notifier.url='http://alertmanager:9093'
```

The files are the complete alert contract; inspect them for exact thresholds,
durations, severities, annotations, and runbook links. Major groups are:

- Core, signer, and Bitcoin availability
- block production, peers, signer rejection, conflicts, and latency
- optional public-reference availability and sustained local lag
- PoX-5 exporter, Core RPC, chain, and contract health
- manager registration, key, grant, membership, and current/next eligibility

Registration, key, threshold, and membership failures can also make current or
next eligibility fail. Configure Alertmanager inhibition if only the root cause
should page.

`StacksPoX5MonitoringNotConfigured` fires when signer-manager inputs are
omitted. Disable that rule only when intentionally running the exporter for
cycle metrics alone.

Log-silence and log-content alerts are not valid Prometheus rules. See
[`../docs/LOG_ALERTING.md`](../docs/LOG_ALERTING.md).

## Alertmanager example

```yaml
route:
  receiver: default
  group_by: [alertname, host]
  routes:
    - matchers:
        - severity="critical"
      receiver: critical

inhibit_rules:
  - source_matchers:
      - alertname="StacksNodeDown"
    target_matchers:
      - service=~"stacks-signer|stacks-pox"
    equal: [host]
```

Add deployment-specific receivers and credentials outside this repository.
