# stacks-monitoring

## Set up and run

Use Python 3.11 from the repo root. Run `python3 -m unittest discover -s tests -v` to check the exporter against recorded fixtures. Expect `OK`. The tests exit on their own and require no node. See [CI](.github/workflows/validate.yml) for dashboard and rule validation.

## Development

Run the fixture tests after exporter changes. Validate dashboard and rule changes against CI.
