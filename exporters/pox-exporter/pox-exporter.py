#!/usr/bin/env python3
"""
Stacks PoX-5 exporter for mainnet signer-manager monitoring.

The exporter reads cycle data and PoX-5 contract state from a local Stacks
Core RPC endpoint. It intentionally uses only the Python standard library.

Environment variables:
  STACKS_NODE_URL            Core RPC endpoint (default: http://localhost:20443)
  POX_EXPORTER_PORT          Metrics listen port (default: 9816)
  POX_EXPORTER_LISTEN_ADDRESS
                             Metrics listen address (default: 0.0.0.0)
  POX5_CONTRACT_ADDRESS      Mainnet PoX boot address
                             (default: SP000000000000000000002Q6VF78)
  POX5_CONTRACT_NAME         PoX-5 contract name (default: pox-5)
  SIGNER_MANAGER_PRINCIPAL   PoX-5 signer-manager contract principal
  SIGNER_PUBLIC_KEY          Compressed signer public key as 66 hex characters
  EXPECTED_CHAIN_ID          Expected Stacks chain ID (default: 0x00000001)
"""

import hashlib
import json
import os
import re
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError


STACKS_NODE_URL = os.environ.get("STACKS_NODE_URL", "http://localhost:20443").rstrip(
    "/"
)
LISTEN_PORT = int(os.environ.get("POX_EXPORTER_PORT", "9816"))
LISTEN_ADDRESS = os.environ.get("POX_EXPORTER_LISTEN_ADDRESS", "0.0.0.0")
POX5_CONTRACT_ADDRESS = os.environ.get(
    "POX5_CONTRACT_ADDRESS", "SP000000000000000000002Q6VF78"
)
POX5_CONTRACT_NAME = os.environ.get("POX5_CONTRACT_NAME", "pox-5")
SIGNER_MANAGER_PRINCIPAL = os.environ.get("SIGNER_MANAGER_PRINCIPAL", "").strip()
SIGNER_PUBLIC_KEY = os.environ.get("SIGNER_PUBLIC_KEY", "").strip()
EXPECTED_CHAIN_ID = int(os.environ.get("EXPECTED_CHAIN_ID", "0x00000001"), 0)

C32_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CONTRACT_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,39}$")


class ExporterError(Exception):
    """An expected configuration, RPC, or Clarity decoding failure."""


def _request_json(path, body=None):
    """Request JSON from the configured Stacks Core RPC endpoint."""
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        f"{STACKS_NODE_URL}{path}", data=data, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except (
        URLError,
        HTTPError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as error:
        raise ExporterError(str(error)) from error


def fetch_pox_info():
    """Fetch cycle information from the local node."""
    return _request_json("/v2/pox")


def fetch_node_info():
    """Fetch chain identity and binary version from the local node."""
    return _request_json("/v2/info")


def call_read_only(function_name, arguments):
    """Call a PoX-5 read-only function and return its decoded Clarity value."""
    sender = SIGNER_MANAGER_PRINCIPAL or POX5_CONTRACT_ADDRESS
    response = _request_json(
        (
            f"/v2/contracts/call-read/{POX5_CONTRACT_ADDRESS}/"
            f"{POX5_CONTRACT_NAME}/{function_name}"
        ),
        {"sender": sender, "arguments": arguments},
    )
    if not response.get("okay") or not response.get("result"):
        raise ExporterError(
            f"{function_name} failed: {response.get('cause', 'missing result')}"
        )
    return decode_clarity_value(response["result"])


def _decode_c32_address(address):
    """Decode a Stacks c32check address into its version and hash160."""
    normalized = address.strip().upper()
    if not normalized.startswith("S") or len(normalized) < 3:
        raise ExporterError(f"invalid Stacks address: {address}")

    try:
        version = C32_ALPHABET.index(normalized[1])
    except ValueError as error:
        raise ExporterError(f"invalid Stacks address version: {address}") from error

    encoded = normalized[2:]
    value = 0
    try:
        for character in encoded:
            value = value * 32 + C32_ALPHABET.index(character)
    except ValueError as error:
        raise ExporterError(f"invalid c32 character in address: {address}") from error

    try:
        decoded = value.to_bytes(24, "big")
    except OverflowError as error:
        raise ExporterError(f"invalid c32 address length: {address}") from error

    payload, checksum = decoded[:20], decoded[20:]
    expected_checksum = hashlib.sha256(
        hashlib.sha256(bytes([version]) + payload).digest()
    ).digest()[:4]
    if checksum != expected_checksum:
        raise ExporterError(f"invalid Stacks address checksum: {address}")
    return version, payload


def principal_cv(principal):
    """Serialize a standard or contract principal as a Clarity value."""
    address, separator, contract_name = principal.partition(".")
    version, hash160 = _decode_c32_address(address)

    if not separator:
        serialized = bytes([0x05, version]) + hash160
    else:
        if not CONTRACT_NAME_RE.fullmatch(contract_name):
            raise ExporterError(f"invalid contract principal: {principal}")
        encoded_name = contract_name.encode("ascii")
        serialized = (
            bytes([0x06, version]) + hash160 + bytes([len(encoded_name)]) + encoded_name
        )
    return f"0x{serialized.hex()}"


def uint_cv(value):
    """Serialize an unsigned integer as a Clarity value."""
    if value < 0 or value >= 2**128:
        raise ExporterError(f"uint out of range: {value}")
    return f"0x{(bytes([0x01]) + value.to_bytes(16, 'big')).hex()}"


def buffer_cv(value):
    """Serialize bytes as a Clarity buffer value."""
    return f"0x{(bytes([0x02]) + len(value).to_bytes(4, 'big') + value).hex()}"


def _read_bytes(data, offset, length):
    end = offset + length
    if end > len(data):
        raise ExporterError("truncated Clarity value")
    return data[offset:end], end


def _parse_clarity_value(data, offset=0):
    """Decode the Clarity value types returned by the PoX-5 read-only calls."""
    raw_type, offset = _read_bytes(data, offset, 1)
    value_type = raw_type[0]

    if value_type in (0x00, 0x01):
        raw_value, offset = _read_bytes(data, offset, 16)
        return int.from_bytes(raw_value, "big", signed=value_type == 0x00), offset
    if value_type == 0x02:
        raw_length, offset = _read_bytes(data, offset, 4)
        return _read_bytes(data, offset, int.from_bytes(raw_length, "big"))
    if value_type == 0x03:
        return True, offset
    if value_type == 0x04:
        return False, offset
    if value_type in (0x05, 0x06):
        principal, offset = _read_bytes(data, offset, 21)
        if value_type == 0x06:
            raw_length, offset = _read_bytes(data, offset, 1)
            contract_name, offset = _read_bytes(data, offset, raw_length[0])
            principal += raw_length + contract_name
        return {"type": "principal", "value": principal}, offset
    if value_type in (0x07, 0x08):
        value, offset = _parse_clarity_value(data, offset)
        return {"type": "response", "ok": value_type == 0x07, "value": value}, offset
    if value_type == 0x09:
        return None, offset
    if value_type == 0x0A:
        return _parse_clarity_value(data, offset)
    if value_type == 0x0B:
        raw_length, offset = _read_bytes(data, offset, 4)
        items = []
        for _ in range(int.from_bytes(raw_length, "big")):
            item, offset = _parse_clarity_value(data, offset)
            items.append(item)
        return items, offset
    if value_type == 0x0C:
        raw_length, offset = _read_bytes(data, offset, 4)
        values = {}
        for _ in range(int.from_bytes(raw_length, "big")):
            name_length, offset = _read_bytes(data, offset, 1)
            raw_name, offset = _read_bytes(data, offset, name_length[0])
            item, offset = _parse_clarity_value(data, offset)
            values[raw_name.decode("ascii")] = item
        return values, offset
    if value_type in (0x0D, 0x0E):
        raw_length, offset = _read_bytes(data, offset, 4)
        raw_value, offset = _read_bytes(data, offset, int.from_bytes(raw_length, "big"))
        return raw_value.decode("utf-8"), offset
    raise ExporterError(f"unsupported Clarity type prefix: 0x{value_type:02x}")


def decode_clarity_value(serialized):
    """Decode a hex-serialized Clarity value."""
    value_hex = serialized[2:] if serialized.startswith("0x") else serialized
    try:
        data = bytes.fromhex(value_hex)
    except ValueError as error:
        raise ExporterError("invalid Clarity value hex") from error
    try:
        value, offset = _parse_clarity_value(data)
    except UnicodeDecodeError as error:
        raise ExporterError("invalid text in Clarity value") from error
    if offset != len(data):
        raise ExporterError("trailing bytes in Clarity value")
    return value


def _response_value(value, function_name):
    if not isinstance(value, dict) or value.get("type") != "response":
        raise ExporterError(f"{function_name} returned a non-response value")
    if not value["ok"]:
        raise ExporterError(f"{function_name} returned err {value['value']}")
    return value["value"]


def _signer_public_key_bytes():
    public_key = SIGNER_PUBLIC_KEY.removeprefix("0x")
    try:
        decoded = bytes.fromhex(public_key)
    except ValueError as error:
        raise ExporterError("SIGNER_PUBLIC_KEY must be hex") from error
    if len(decoded) != 33 or decoded[0] not in (0x02, 0x03):
        raise ExporterError("SIGNER_PUBLIC_KEY must be a compressed 33-byte public key")
    return decoded


def fetch_pox5_status():
    """Read signer-manager registration, grant, and per-cycle delegation state."""
    if "." not in SIGNER_MANAGER_PRINCIPAL:
        raise ExporterError("SIGNER_MANAGER_PRINCIPAL must be a contract principal")
    signer_key = _signer_public_key_bytes()
    manager_argument = principal_cv(SIGNER_MANAGER_PRINCIPAL)
    signer_key_argument = buffer_cv(signer_key)

    contract_info = _response_value(call_read_only("get-pox-info", []), "get-pox-info")
    if not isinstance(contract_info, dict):
        raise ExporterError("get-pox-info returned an unexpected value")
    minimum_ustx = contract_info.get("min-amount-ustx")
    current_cycle = contract_info.get("reward-cycle-id")
    if not isinstance(minimum_ustx, int) or not isinstance(current_cycle, int):
        raise ExporterError("get-pox-info omitted required PoX-5 fields")

    registered_key = call_read_only("get-signer-info", [manager_argument])
    manager_registered = registered_key is not None
    signer_key_matches = manager_registered and registered_key == signer_key

    grant_result = call_read_only(
        "verify-signer-key-grant", [manager_argument, signer_key_argument]
    )
    if not isinstance(grant_result, dict) or grant_result.get("type") != "response":
        raise ExporterError("verify-signer-key-grant returned an unexpected value")
    grant_valid = grant_result["ok"]

    delegated = {}
    eligible = {}
    shortfall = {}
    for cycle_name, cycle_id in (
        ("current", current_cycle),
        ("next", current_cycle + 1),
    ):
        amount = call_read_only(
            "get-amount-delegated-for-signer",
            [manager_argument, uint_cv(cycle_id)],
        )
        if not isinstance(amount, int):
            raise ExporterError(
                "get-amount-delegated-for-signer returned an unexpected value"
            )
        delegated[cycle_name] = amount
        eligible[cycle_name] = bool(
            manager_registered and signer_key_matches and amount >= minimum_ustx
        )
        shortfall[cycle_name] = max(minimum_ustx - amount, 0)

    return {
        "minimum_ustx": minimum_ustx,
        "current_cycle": current_cycle,
        "manager_registered": manager_registered,
        "signer_key_matches": signer_key_matches,
        "grant_valid": grant_valid,
        "delegated": delegated,
        "eligible": eligible,
        "shortfall": shortfall,
    }


def escape_label_value(value):
    """Escape a value for use in Prometheus exposition labels."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _append_metric_headers(lines):
    metrics = {
        "stacks_pox_up": "1 if the Stacks node PoX API is reachable",
        "stacks_pox_node_info_up": "1 if the Stacks node info API is reachable",
        "stacks_pox_node_info": "Stacks chain ID and server version metadata",
        "stacks_pox_expected_chain": "1 if the node chain ID matches EXPECTED_CHAIN_ID",
        "stacks_pox_chain_id": "Stacks chain ID reported by the node",
        "stacks_pox_blocks_until_prepare_phase": "Blocks until the next prepare phase",
        "stacks_pox_blocks_until_reward_phase": "Blocks until the next reward phase",
        "stacks_pox_current_cycle": "Current PoX reward cycle",
        "stacks_pox_next_cycle": "Next PoX reward cycle",
        "stacks_pox_current_burn_height": "Current Bitcoin burn block height",
        "stacks_pox_next_prepare_start_block": "Burn block where the next prepare phase starts",
        "stacks_pox_next_reward_start_block": "Burn block where the next reward phase starts",
        "stacks_pox_cycle_length": "PoX reward cycle length in burn blocks",
        "stacks_pox_prepare_length": "PoX prepare phase length in burn blocks",
        "stacks_pox_reward_length": "PoX reward phase length in burn blocks",
        "stacks_pox_info": "PoX cycle metadata",
        "stacks_pox5_configured": "1 if signer-manager monitoring is configured",
        "stacks_pox5_contract_up": "1 if all required PoX-5 contract reads succeeded",
        "stacks_pox5_manager_registered": "1 if the signer-manager is registered",
        "stacks_pox5_signer_key_matches": "1 if the registered signer key matches configuration",
        "stacks_pox5_signer_grant_valid": "1 if the configured signer key grant is valid",
        "stacks_pox5_signer_set_min_ustx": "Minimum delegated uSTX required for the signer set",
        "stacks_pox5_contract_reward_cycle": "Reward cycle reported by the PoX-5 contract",
        "stacks_pox5_delegated_ustx": "Delegated uSTX for the current or next cycle",
        "stacks_pox5_delegation_shortfall_ustx": "uSTX below the signer-set minimum",
        "stacks_pox5_cycle_eligible": "1 if registration, key, and delegation meet eligibility requirements",
        "stacks_pox5_info": "PoX-5 contract configuration metadata",
    }
    for name, help_text in metrics.items():
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")


def generate_metrics():
    """Generate Prometheus exposition text."""
    lines = []
    _append_metric_headers(lines)

    try:
        node_info = fetch_node_info()
    except ExporterError:
        lines.append("stacks_pox_node_info_up 0")
    else:
        chain_id = node_info.get("network_id")
        server_version = escape_label_value(node_info.get("server_version", "unknown"))
        if isinstance(chain_id, int):
            lines.append("stacks_pox_node_info_up 1")
            lines.append(f"stacks_pox_chain_id {chain_id}")
            lines.append(
                f"stacks_pox_expected_chain {int(chain_id == EXPECTED_CHAIN_ID)}"
            )
            lines.append(
                "stacks_pox_node_info{"
                f'chain_id="0x{chain_id:08x}",server_version="{server_version}"'
                "} 1"
            )
        else:
            lines.append("stacks_pox_node_info_up 0")

    try:
        pox_info = fetch_pox_info()
    except ExporterError:
        lines.append("stacks_pox_up 0")
    else:
        current_cycle = pox_info.get("current_cycle", {})
        next_cycle = pox_info.get("next_cycle", {})
        current_cycle_id = current_cycle.get("id", 0)
        next_cycle_id = next_cycle.get("id", 0)
        current_burn_height = pox_info.get("current_burnchain_block_height", 0)
        blocks_until_prepare = next_cycle.get("blocks_until_prepare_phase", -1)
        blocks_until_reward = next_cycle.get("blocks_until_reward_phase", -1)
        cycle_length = pox_info.get("reward_cycle_length", 2100)
        prepare_length = pox_info.get("prepare_cycle_length", 100)
        reward_length = cycle_length - prepare_length
        next_prepare_start = (
            current_burn_height + blocks_until_prepare
            if blocks_until_prepare >= 0
            else 0
        )
        next_reward_start = (
            current_burn_height + blocks_until_reward if blocks_until_reward >= 0 else 0
        )

        lines.extend(
            [
                "stacks_pox_up 1",
                f"stacks_pox_blocks_until_prepare_phase {blocks_until_prepare}",
                f"stacks_pox_blocks_until_reward_phase {blocks_until_reward}",
                f"stacks_pox_current_cycle {current_cycle_id}",
                f"stacks_pox_next_cycle {next_cycle_id}",
                f"stacks_pox_current_burn_height {current_burn_height}",
                f"stacks_pox_next_prepare_start_block {next_prepare_start}",
                f"stacks_pox_next_reward_start_block {next_reward_start}",
                f"stacks_pox_cycle_length {cycle_length}",
                f"stacks_pox_prepare_length {prepare_length}",
                f"stacks_pox_reward_length {reward_length}",
                (
                    "stacks_pox_info{"
                    f'current_cycle="{current_cycle_id}",next_cycle="{next_cycle_id}",'
                    f'burn_height="{current_burn_height}"'
                    "} 1"
                ),
            ]
        )

    configured = bool(SIGNER_MANAGER_PRINCIPAL and SIGNER_PUBLIC_KEY)
    lines.append(f"stacks_pox5_configured {int(configured)}")
    if not configured:
        lines.append("stacks_pox5_contract_up 0")
        return "\n".join(lines) + "\n"

    try:
        pox5_status = fetch_pox5_status()
    except ExporterError:
        lines.append("stacks_pox5_contract_up 0")
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "stacks_pox5_contract_up 1",
            f"stacks_pox5_manager_registered {int(pox5_status['manager_registered'])}",
            f"stacks_pox5_signer_key_matches {int(pox5_status['signer_key_matches'])}",
            f"stacks_pox5_signer_grant_valid {int(pox5_status['grant_valid'])}",
            f"stacks_pox5_signer_set_min_ustx {pox5_status['minimum_ustx']}",
            f"stacks_pox5_contract_reward_cycle {pox5_status['current_cycle']}",
        ]
    )
    for cycle_name in ("current", "next"):
        lines.append(
            f'stacks_pox5_delegated_ustx{{cycle="{cycle_name}"}} '
            f"{pox5_status['delegated'][cycle_name]}"
        )
        lines.append(
            f'stacks_pox5_delegation_shortfall_ustx{{cycle="{cycle_name}"}} '
            f"{pox5_status['shortfall'][cycle_name]}"
        )
        lines.append(
            f'stacks_pox5_cycle_eligible{{cycle="{cycle_name}"}} '
            f"{int(pox5_status['eligible'][cycle_name])}"
        )
    lines.append(
        "stacks_pox5_info{"
        f'contract_address="{escape_label_value(POX5_CONTRACT_ADDRESS)}",'
        f'contract_name="{escape_label_value(POX5_CONTRACT_NAME)}"'
        "} 1"
    )
    return "\n".join(lines) + "\n"


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/metrics":
            metrics = generate_metrics()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.end_headers()
            self.wfile.write(metrics.encode("utf-8"))
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    server = HTTPServer((LISTEN_ADDRESS, LISTEN_PORT), MetricsHandler)
    print(f"Stacks PoX-5 exporter listening on {LISTEN_ADDRESS}:{LISTEN_PORT}")
    print(f"Fetching node state from {STACKS_NODE_URL}")
    if SIGNER_MANAGER_PRINCIPAL and SIGNER_PUBLIC_KEY:
        print(
            f"Monitoring {SIGNER_MANAGER_PRINCIPAL} via "
            f"{POX5_CONTRACT_ADDRESS}.{POX5_CONTRACT_NAME}"
        )
    else:
        print("PoX-5 signer-manager monitoring is not configured")
    server.serve_forever()


if __name__ == "__main__":
    main()
