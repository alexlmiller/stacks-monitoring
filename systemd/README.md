# Native Alloy service

Use this directory only for a standalone Alloy binary. If Alloy was installed
from Grafana's Debian/RPM repository, keep the package unit and follow the
[official Linux configuration guide](https://grafana.com/docs/alloy/latest/configure/linux/).

## Install

Run file commands from `systemd/`.

1. Install the current Alloy binary as `/usr/local/bin/alloy`.
2. Create the service account and directories.
3. Install the example config, environment file, and unit.

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin alloy
sudo install -d -o root -g alloy -m 0750 /etc/alloy
sudo install -d -o alloy -g alloy -m 0750 /var/lib/alloy/data
sudo install -o root -g alloy -m 0640 \
  ../alloy/examples/node-vm-complete.alloy /etc/alloy/config.alloy
sudo install -o root -g alloy -m 0640 alloy.env /etc/default/alloy
sudo install -o root -g root -m 0644 alloy.service /etc/systemd/system/alloy.service
sudoedit /etc/default/alloy
sudo -u alloy /usr/local/bin/alloy validate /etc/alloy/config.alloy
sudo systemctl daemon-reload
sudo systemctl enable --now alloy
```

Set `HOST_LABEL`, `METRICS_TARGET_URL`, and `LOGS_TARGET_URL` for the
deployment. Source endpoints default to local Core, signer, Bitcoin, and PoX-5
exporter ports. See [`alloy.env`](alloy.env).

## Permissions

For journal collection:

```bash
sudo usermod -aG adm,systemd-journal alloy
sudo systemctl restart alloy
```

For signer file logs, grant the minimum directory ACL required by the configured
path. Do not make log directories world-readable.

The supplied service writes only under `/var/lib/alloy` and reads `/var/log`.
Review its hardening directives if additional collectors need filesystem or
device access. It binds the Alloy HTTP server to all interfaces; change
`--server.http.listen-addr` to `127.0.0.1:12345` unless remote access is needed.

## Operate

```bash
# Validate before reload
sudo -u alloy /usr/local/bin/alloy validate /etc/alloy/config.alloy
sudo systemctl reload alloy

# Status and logs
systemctl status alloy
journalctl -u alloy -n 100 --no-pager
curl -fsS http://127.0.0.1:12345/-/ready
curl -fsS http://127.0.0.1:12345/-/healthy
```

If the service does not start, validate the config, then verify that the Alloy
user can read `/etc/alloy/config.alloy`, the journal, and configured log files,
and can write `/var/lib/alloy`.
