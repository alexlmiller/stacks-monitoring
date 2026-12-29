# Stacks Monitoring

## Set up and run

From the repo root with Python 3.11, run `python3 -m unittest discover -s tests -v`. Expect `OK`. Tests exit on completion. No node, credentials or running services are needed.

For the grant comparison, check the healthy and missing-grant cases in [the exporter tests](tests/test_pox_exporter.py). Report registration, grant validity and current-cycle eligibility separately.

## Development

See [product requirements](docs/PRD.md) and [design](docs/DESIGN.md).

- Preserve [label joins](docs/LABELS.md) across exporters, collectors, dashboards and alerts. Keep [metric definitions](docs/METRICS.md) in sync.
- Run `python3 tests/validate_docs.py` and the relevant [CI checks](.github/workflows/validate.yml). Check both sets of alert rules. Never enable both copies on a live system.
