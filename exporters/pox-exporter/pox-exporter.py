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
from dataclasses import dataclass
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
HEX_40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
HEX_64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SNAPSHOT_ATTEMPTS = 2


class ExporterError(Exception):
    """An expected configuration, RPC, or Clarity decoding failure."""


@dataclass(frozen=True)
class ChainAnchor:
    """A validated canonical Core tip used to pin one exporter scrape."""

    tip_block_id: str
    tip_height: int
    burn_height: int
    node_info: dict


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


def _tip_path(path, tip_block_id):
    if not isinstance(tip_block_id, str) or not HEX_64_RE.fullmatch(tip_block_id):
        raise ExporterError("Core tip block ID must be exactly 64 hex characters")
    separator = "&" if "?" in path else "?"
    return f"{path}{separator}tip={tip_block_id.lower()}"


def fetch_pox_info(tip_block_id):
    """Fetch cycle information pinned to a validated Core tip."""
    return _request_json(_tip_path("/v2/pox", tip_block_id))


def fetch_node_info():
    """Fetch chain identity and binary version from the local node."""
    return _request_json("/v2/info")


def fetch_tenure_info():
    """Fetch the canonical Nakamoto tip block ID from the local node."""
    return _request_json("/v3/tenures/info")


def call_read_only(function_name, arguments, tip_block_id):
    """Call a PoX-5 read-only function pinned to one Core tip."""
    sender = SIGNER_MANAGER_PRINCIPAL or POX5_CONTRACT_ADDRESS
    response = _request_json(
        _tip_path(
            f"/v2/contracts/call-read/{POX5_CONTRACT_ADDRESS}/"
            f"{POX5_CONTRACT_NAME}/{function_name}",
            tip_block_id,
        ),
        {"sender": sender, "arguments": arguments},
    )
    if not isinstance(response, dict):
        raise ExporterError(f"{function_name} returned non-object JSON")
    serialized_result = response.get("result")
    if response.get("okay") is not True or not isinstance(serialized_result, str):
        raise ExporterError(
            f"{function_name} failed: {response.get('cause', 'missing result')}"
        )
    return decode_clarity_value(serialized_result)


def _is_uint(value):
    """Return true only for non-negative integers (bool is not an integer here)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_int(value):
    """Return true only for integers (bool is not an integer here)."""
    return isinstance(value, int) and not isinstance(value, bool)


def validate_node_info(node_info):
    """Validate the /v2/info fields used by the exporter."""
    if not isinstance(node_info, dict):
        raise ExporterError("/v2/info returned non-object JSON")
    required_node_uints = ("network_id", "burn_block_height", "stacks_tip_height")
    if any(not _is_uint(node_info.get(field)) for field in required_node_uints):
        raise ExporterError("/v2/info omitted required non-negative integer fields")
    if (
        not isinstance(node_info.get("server_version"), str)
        or not node_info["server_version"]
    ):
        raise ExporterError("/v2/info omitted server_version")
    if not HEX_64_RE.fullmatch(str(node_info.get("stacks_tip", ""))):
        raise ExporterError("/v2/info returned an invalid stacks_tip")
    if not HEX_40_RE.fullmatch(str(node_info.get("stacks_tip_consensus_hash", ""))):
        raise ExporterError("/v2/info returned an invalid stacks_tip_consensus_hash")
    return node_info


def capture_chain_anchor():
    """Capture and validate a canonical local Core tip."""
    node_info = validate_node_info(fetch_node_info())
    tenure_info = fetch_tenure_info()
    if not isinstance(tenure_info, dict):
        raise ExporterError("/v3/tenures/info returned non-object JSON")

    tip_block_id = tenure_info.get("tip_block_id")
    if not isinstance(tip_block_id, str) or not HEX_64_RE.fullmatch(tip_block_id):
        raise ExporterError("/v3/tenures/info returned an invalid tip_block_id")
    if not _is_uint(tenure_info.get("tip_height")):
        raise ExporterError("/v3/tenures/info returned an invalid tip_height")
    if not HEX_40_RE.fullmatch(str(tenure_info.get("consensus_hash", ""))):
        raise ExporterError("/v3/tenures/info returned an invalid consensus_hash")
    if tenure_info["tip_height"] != node_info["stacks_tip_height"]:
        raise ExporterError("Core info endpoints disagree on the Stacks tip height")
    if (
        tenure_info["consensus_hash"].lower()
        != node_info["stacks_tip_consensus_hash"].lower()
    ):
        raise ExporterError("Core info endpoints disagree on the consensus hash")

    return ChainAnchor(
        tip_block_id=tip_block_id.lower(),
        tip_height=tenure_info["tip_height"],
        burn_height=node_info["burn_block_height"],
        node_info=node_info,
    )


def capture_closing_node_info():
    """Capture the live node fields needed to fence a pinned scrape."""
    return validate_node_info(fetch_node_info())


def validate_pox_info(pox_info):
    """Validate the complete subset of /v2/pox used to derive metrics."""
    if not isinstance(pox_info, dict):
        raise ExporterError("/v2/pox returned non-object JSON")
    contract_id = pox_info.get("contract_id")
    if (
        not isinstance(contract_id, str)
        or "." not in contract_id
        or not contract_id.split(".", 1)[1]
    ):
        raise ExporterError("/v2/pox returned an invalid contract_id")
    principal_cv(contract_id)

    current_cycle = pox_info.get("current_cycle")
    next_cycle = pox_info.get("next_cycle")
    if not isinstance(current_cycle, dict) or not isinstance(next_cycle, dict):
        raise ExporterError("/v2/pox omitted current_cycle or next_cycle")

    uint_fields = {
        "current_burnchain_block_height": pox_info.get(
            "current_burnchain_block_height"
        ),
        "reward_cycle_length": pox_info.get("reward_cycle_length"),
        "prepare_cycle_length": pox_info.get("prepare_cycle_length"),
        "current_cycle.id": current_cycle.get("id"),
        "next_cycle.id": next_cycle.get("id"),
        "next_cycle.blocks_until_reward_phase": next_cycle.get(
            "blocks_until_reward_phase"
        ),
    }
    invalid = [name for name, value in uint_fields.items() if not _is_uint(value)]
    if invalid:
        raise ExporterError(f"/v2/pox has invalid fields: {', '.join(invalid)}")
    blocks_until_prepare = next_cycle.get("blocks_until_prepare_phase")
    if not _is_int(blocks_until_prepare):
        raise ExporterError(
            "/v2/pox has invalid field: next_cycle.blocks_until_prepare_phase"
        )
    if next_cycle["id"] != current_cycle["id"] + 1:
        raise ExporterError("/v2/pox current and next reward cycles are inconsistent")
    if pox_info["reward_cycle_length"] <= 0:
        raise ExporterError("/v2/pox reward_cycle_length must be positive")
    if not 0 < pox_info["prepare_cycle_length"] < pox_info["reward_cycle_length"]:
        raise ExporterError("/v2/pox prepare_cycle_length is outside the cycle")
    if (
        next_cycle["blocks_until_reward_phase"] - blocks_until_prepare
        != pox_info["prepare_cycle_length"]
    ):
        raise ExporterError("/v2/pox phase countdowns are inconsistent")
    reward_length = pox_info["reward_cycle_length"] - pox_info["prepare_cycle_length"]
    if not -pox_info["prepare_cycle_length"] < blocks_until_prepare <= reward_length:
        raise ExporterError("/v2/pox prepare-phase countdown is outside the cycle")
    if next_cycle["blocks_until_reward_phase"] > pox_info["reward_cycle_length"]:
        raise ExporterError("/v2/pox reward-phase countdown exceeds cycle length")
    return pox_info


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
    value_hex = serialized.removeprefix("0x")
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
    if not isinstance(value.get("ok"), bool) or "value" not in value:
        raise ExporterError(f"{function_name} returned a malformed response value")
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


def fetch_pox5_status(node_current_cycle, tip_block_id):
    """Read signer-manager registration, grant, and per-cycle delegation state."""
    if not _is_uint(node_current_cycle):
        raise ExporterError("node current reward cycle is unavailable")
    if "." not in SIGNER_MANAGER_PRINCIPAL:
        raise ExporterError("SIGNER_MANAGER_PRINCIPAL must be a contract principal")
    signer_key = _signer_public_key_bytes()
    manager_argument = principal_cv(SIGNER_MANAGER_PRINCIPAL)
    signer_key_argument = buffer_cv(signer_key)

    contract_info = _response_value(
        call_read_only("get-pox-info", [], tip_block_id), "get-pox-info"
    )
    if not isinstance(contract_info, dict):
        raise ExporterError("get-pox-info returned an unexpected value")
    minimum_ustx = contract_info.get("min-amount-ustx")
    contract_current_cycle = contract_info.get("reward-cycle-id")
    if not _is_uint(minimum_ustx) or not _is_uint(contract_current_cycle):
        raise ExporterError("get-pox-info omitted required PoX-5 fields")

    registered_key = call_read_only("get-signer-info", [manager_argument], tip_block_id)
    if registered_key is not None and (
        not isinstance(registered_key, bytes)
        or len(registered_key) != 33
        or registered_key[0] not in (0x02, 0x03)
    ):
        raise ExporterError("get-signer-info returned an invalid compressed key")
    manager_registered = registered_key is not None
    signer_key_matches = manager_registered and registered_key == signer_key

    grant_result = call_read_only(
        "verify-signer-key-grant",
        [manager_argument, signer_key_argument],
        tip_block_id,
    )
    if (
        not isinstance(grant_result, dict)
        or grant_result.get("type") != "response"
        or not isinstance(grant_result.get("ok"), bool)
        or "value" not in grant_result
    ):
        raise ExporterError("verify-signer-key-grant returned an unexpected value")
    if grant_result["ok"]:
        if grant_result["value"] is not True:
            raise ExporterError(
                "verify-signer-key-grant returned an unexpected success value"
            )
        grant_valid = True
    else:
        grant_valid = False

    delegated = {}
    in_signer_set = {}
    threshold_membership_consistent = {}
    eligible = {}
    shortfall = {}
    for cycle_name, cycle_id in (
        ("current", node_current_cycle),
        ("next", node_current_cycle + 1),
    ):
        amount = call_read_only(
            "get-amount-delegated-for-signer",
            [manager_argument, uint_cv(cycle_id)],
            tip_block_id,
        )
        if not _is_uint(amount):
            raise ExporterError(
                "get-amount-delegated-for-signer returned an unexpected value"
            )
        membership = call_read_only(
            "signer-set-contains-for-cycle",
            [manager_argument, uint_cv(cycle_id)],
            tip_block_id,
        )
        if not isinstance(membership, bool):
            raise ExporterError(
                "signer-set-contains-for-cycle returned an unexpected value"
            )
        meets_threshold = amount >= minimum_ustx
        delegated[cycle_name] = amount
        in_signer_set[cycle_name] = membership
        threshold_membership_consistent[cycle_name] = meets_threshold == membership
        eligible[cycle_name] = bool(
            manager_registered and signer_key_matches and meets_threshold and membership
        )
        shortfall[cycle_name] = max(minimum_ustx - amount, 0)

    return {
        "minimum_ustx": minimum_ustx,
        "node_current_cycle": node_current_cycle,
        "contract_current_cycle": contract_current_cycle,
        "manager_registered": manager_registered,
        "signer_key_matches": signer_key_matches,
        "grant_valid": grant_valid,
        "delegated": delegated,
        "in_signer_set": in_signer_set,
        "threshold_membership_consistent": threshold_membership_consistent,
        "eligible": eligible,
        "shortfall": shortfall,
    }


def escape_label_value(value):
    """Escape a value for use in Prometheus exposition labels."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _append_metric_headers(lines):
    metrics = {
        "stacks_pox_up": "1 if the Stacks node PoX API returned a valid stable snapshot",
        "stacks_pox_node_info_up": "1 if Core returned a valid stable chain anchor",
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
        "stacks_pox5_configured": (
            "1 if signer-manager principal and signer public key are nonempty"
        ),
        "stacks_pox5_active_contract": "1 if /v2/pox identifies the configured PoX-5 contract as active",
        "stacks_pox5_contract_up": (
            "1 if signer inputs are configured, PoX-5 is active, "
            "and all required reads decode successfully"
        ),
        "stacks_pox5_manager_registered": "1 if the signer-manager is registered",
        "stacks_pox5_signer_key_matches": "1 if the registered signer key matches configuration",
        "stacks_pox5_signer_grant_valid": "1 if the configured signer key grant is valid",
        "stacks_pox5_signer_set_min_ustx": "Minimum delegated uSTX required for the signer set",
        "stacks_pox5_contract_reward_cycle": "Reward cycle reported by the PoX-5 contract",
        "stacks_pox5_contract_cycle_aligned": "1 if PoX-5 and /v2/pox report the same current reward cycle",
        "stacks_pox5_delegated_ustx": "Delegated uSTX for the current or next cycle",
        "stacks_pox5_delegation_shortfall_ustx": "uSTX below the signer-set minimum",
        "stacks_pox5_signer_set_member": "1 if the manager is in the on-chain signer set for the cycle",
        "stacks_pox5_threshold_membership_consistent": "1 if delegation threshold and signer-set membership agree",
        "stacks_pox5_cycle_eligible": "1 if registration, key, delegation, and membership meet eligibility requirements",
        "stacks_pox5_info": "PoX-5 contract configuration metadata",
    }
    for name, help_text in metrics.items():
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")


def generate_metrics():
    """Generate Prometheus exposition text."""
    lines = []
    _append_metric_headers(lines)

    configured = bool(SIGNER_MANAGER_PRINCIPAL and SIGNER_PUBLIC_KEY)
    anchor = None
    pox_info = None
    pox5_status = None
    failure_stage = "node"
    active_contract = False
    for attempt in range(SNAPSHOT_ATTEMPTS):
        try:
            before = capture_chain_anchor()
        except ExporterError:
            failure_stage = "node"
            if attempt + 1 < SNAPSHOT_ATTEMPTS:
                continue
            break
        anchor = before
        try:
            pox_info = validate_pox_info(fetch_pox_info(before.tip_block_id))
        except ExporterError:
            failure_stage = "pox"
            break
        # Core pins Clarity state to tip_block_id, but the PoX burnchain fields
        # intentionally describe the live Bitcoin tip. Fence that live value
        # with /v2/info before and after the contract reads.
        if pox_info["current_burnchain_block_height"] != before.burn_height:
            anchor = None
            pox_info = None
            failure_stage = "node"
            if attempt + 1 < SNAPSHOT_ATTEMPTS:
                continue
            break

        expected_contract = f"{POX5_CONTRACT_ADDRESS}.{POX5_CONTRACT_NAME}"
        active_contract = pox_info["contract_id"] == expected_contract
        if configured and active_contract:
            try:
                pox5_status = fetch_pox5_status(
                    pox_info["current_cycle"]["id"], before.tip_block_id
                )
            except ExporterError:
                failure_stage = "contract"
                break

        try:
            closing_node_info = capture_closing_node_info()
        except ExporterError:
            failure_stage = "node"
            anchor = None
            pox_info = None
            pox5_status = None
            if attempt + 1 < SNAPSHOT_ATTEMPTS:
                continue
            break
        # Every stateful read was pinned to `before`, so forward Stacks-tip
        # movement cannot make the snapshot incoherent. Only fence the live
        # burn height and chain identity around those pinned reads.
        if (
            before.burn_height == closing_node_info["burn_block_height"]
            and before.node_info["network_id"] == closing_node_info["network_id"]
        ):
            failure_stage = ""
            break
        anchor = None
        pox_info = None
        pox5_status = None
        failure_stage = "node"
        if attempt + 1 == SNAPSHOT_ATTEMPTS:
            break

    lines.append(f"stacks_pox5_configured {int(configured)}")
    if anchor is None or failure_stage == "node":
        lines.extend(
            [
                "stacks_pox_node_info_up 0",
                "stacks_pox_up 0",
                "stacks_pox5_contract_up 0",
            ]
        )
        return "\n".join(lines) + "\n"

    node_info = anchor.node_info
    chain_id = node_info["network_id"]
    server_version = escape_label_value(node_info["server_version"])
    lines.extend(
        [
            "stacks_pox_node_info_up 1",
            f"stacks_pox_chain_id {chain_id}",
            f"stacks_pox_expected_chain {int(chain_id == EXPECTED_CHAIN_ID)}",
            (
                "stacks_pox_node_info{"
                f'chain_id="0x{chain_id:08x}",server_version="{server_version}"'
                "} 1"
            ),
        ]
    )
    if pox_info is None or failure_stage == "pox":
        lines.extend(["stacks_pox_up 0", "stacks_pox5_contract_up 0"])
        return "\n".join(lines) + "\n"

    current_cycle = pox_info["current_cycle"]
    next_cycle = pox_info["next_cycle"]
    current_cycle_id = current_cycle["id"]
    next_cycle_id = next_cycle["id"]
    current_burn_height = pox_info["current_burnchain_block_height"]
    blocks_until_prepare = next_cycle["blocks_until_prepare_phase"]
    blocks_until_reward = next_cycle["blocks_until_reward_phase"]
    cycle_length = pox_info["reward_cycle_length"]
    prepare_length = pox_info["prepare_cycle_length"]
    reward_length = cycle_length - prepare_length
    lines.extend(
        [
            "stacks_pox_up 1",
            f"stacks_pox_blocks_until_prepare_phase {blocks_until_prepare}",
            f"stacks_pox_blocks_until_reward_phase {blocks_until_reward}",
            f"stacks_pox_current_cycle {current_cycle_id}",
            f"stacks_pox_next_cycle {next_cycle_id}",
            f"stacks_pox_current_burn_height {current_burn_height}",
            f"stacks_pox_next_prepare_start_block {current_burn_height + blocks_until_prepare}",
            f"stacks_pox_next_reward_start_block {current_burn_height + blocks_until_reward}",
            f"stacks_pox_cycle_length {cycle_length}",
            f"stacks_pox_prepare_length {prepare_length}",
            f"stacks_pox_reward_length {reward_length}",
            f"stacks_pox5_active_contract {int(active_contract)}",
        ]
    )
    if not configured or not active_contract or failure_stage == "contract":
        lines.append("stacks_pox5_contract_up 0")
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "stacks_pox5_contract_up 1",
            f"stacks_pox5_manager_registered {int(pox5_status['manager_registered'])}",
            f"stacks_pox5_signer_key_matches {int(pox5_status['signer_key_matches'])}",
            f"stacks_pox5_signer_grant_valid {int(pox5_status['grant_valid'])}",
            f"stacks_pox5_signer_set_min_ustx {pox5_status['minimum_ustx']}",
            f"stacks_pox5_contract_reward_cycle {pox5_status['contract_current_cycle']}",
            (
                "stacks_pox5_contract_cycle_aligned "
                f"{int(pox5_status['contract_current_cycle'] == pox5_status['node_current_cycle'])}"
            ),
        ]
    )
    for cycle_name in ("current", "next"):
        reward_cycle = pox5_status["node_current_cycle"] + (
            1 if cycle_name == "next" else 0
        )
        cycle_labels = f'cycle="{cycle_name}",reward_cycle="{reward_cycle}"'
        lines.append(
            f"stacks_pox5_delegated_ustx{{{cycle_labels}}} "
            f"{pox5_status['delegated'][cycle_name]}"
        )
        lines.append(
            f"stacks_pox5_delegation_shortfall_ustx{{{cycle_labels}}} "
            f"{pox5_status['shortfall'][cycle_name]}"
        )
        lines.append(
            f"stacks_pox5_signer_set_member{{{cycle_labels}}} "
            f"{int(pox5_status['in_signer_set'][cycle_name])}"
        )
        lines.append(
            f"stacks_pox5_threshold_membership_consistent{{{cycle_labels}}} "
            f"{int(pox5_status['threshold_membership_consistent'][cycle_name])}"
        )
        lines.append(
            f"stacks_pox5_cycle_eligible{{{cycle_labels}}} "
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
