import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
EXPORTER_PATH = REPO_ROOT / "exporters" / "pox-exporter" / "pox-exporter.py"
FIXTURES = Path(__file__).parent / "fixtures"

spec = importlib.util.spec_from_file_location("pox_exporter", EXPORTER_PATH)
pox_exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pox_exporter)


def load_fixture(name):
    with (FIXTURES / name).open(encoding="utf-8") as fixture_file:
        return json.load(fixture_file)


class PoXExporterTest(unittest.TestCase):
    manager = "SP000000000000000000002Q6VF78.signer-manager"
    signer_key = "03" + "22" * 32

    def setUp(self):
        self.readonly = load_fixture("pox5-readonly.json")
        self.patches = [
            mock.patch.object(pox_exporter, "SIGNER_MANAGER_PRINCIPAL", self.manager),
            mock.patch.object(pox_exporter, "SIGNER_PUBLIC_KEY", self.signer_key),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patches):
            patcher.stop()

    def decoded(self, fixture_name):
        return pox_exporter.decode_clarity_value(self.readonly[fixture_name]["result"])

    def call_read_only(
        self, signer="registered", grant="valid", next_amount="delegated-next"
    ):
        def caller(function_name, arguments):
            if function_name == "get-pox-info":
                fixture_name = "get-pox-info"
            elif function_name == "get-signer-info":
                fixture_name = f"get-signer-info-{signer}"
            elif function_name == "verify-signer-key-grant":
                fixture_name = f"verify-signer-key-grant-{grant}"
            elif function_name == "get-amount-delegated-for-signer":
                cycle = pox_exporter.decode_clarity_value(arguments[1])
                fixture_name = "delegated-current" if cycle == 123 else next_amount
            else:
                raise AssertionError(f"unexpected function: {function_name}")
            return self.decoded(fixture_name)

        return caller

    def test_serializes_mainnet_principals(self):
        self.assertEqual(
            pox_exporter.principal_cv("SP000000000000000000002Q6VF78"),
            "0x05160000000000000000000000000000000000000000",
        )
        self.assertEqual(
            pox_exporter.principal_cv(self.manager),
            (
                "0x06160000000000000000000000000000000000000000"
                "0e7369676e65722d6d616e61676572"
            ),
        )

    def test_decodes_pox5_contract_tuple(self):
        response = self.decoded("get-pox-info")
        self.assertTrue(response["ok"])
        self.assertEqual(response["value"]["min-amount-ustx"], 50_000_000_000)
        self.assertEqual(response["value"]["reward-cycle-id"], 123)

    def test_healthy_signer_manager_is_eligible(self):
        with mock.patch.object(
            pox_exporter, "call_read_only", side_effect=self.call_read_only()
        ):
            status = pox_exporter.fetch_pox5_status()

        self.assertTrue(status["manager_registered"])
        self.assertTrue(status["signer_key_matches"])
        self.assertTrue(status["grant_valid"])
        self.assertTrue(status["eligible"]["current"])
        self.assertTrue(status["eligible"]["next"])

    def test_unregistered_manager_is_ineligible(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(signer="unregistered"),
        ):
            status = pox_exporter.fetch_pox5_status()

        self.assertFalse(status["manager_registered"])
        self.assertFalse(status["signer_key_matches"])
        self.assertFalse(status["eligible"]["current"])
        self.assertFalse(status["eligible"]["next"])

    def test_missing_grant_is_reported_separately(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(grant="missing"),
        ):
            status = pox_exporter.fetch_pox5_status()

        self.assertFalse(status["grant_valid"])
        self.assertTrue(status["manager_registered"])
        self.assertTrue(status["eligible"]["current"])

    def test_below_threshold_next_cycle_is_ineligible(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(next_amount="delegated-below-threshold"),
        ):
            status = pox_exporter.fetch_pox5_status()

        self.assertTrue(status["eligible"]["current"])
        self.assertFalse(status["eligible"]["next"])
        self.assertEqual(status["shortfall"]["next"], 10_000_000_000)

    def test_rpc_failure_marks_contract_down(self):
        with (
            mock.patch.object(
                pox_exporter,
                "fetch_node_info",
                return_value=load_fixture("v2-info-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox5_status",
                side_effect=pox_exporter.ExporterError("RPC unavailable"),
            ),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_up 1", metrics)
        self.assertIn("stacks_pox_expected_chain 1", metrics)
        self.assertIn("stacks_pox5_contract_up 0", metrics)

    def test_call_read_only_rejects_rpc_failure_fixture(self):
        with mock.patch.object(
            pox_exporter,
            "_request_json",
            return_value=self.readonly["rpc-failure"],
        ):
            with self.assertRaisesRegex(pox_exporter.ExporterError, "NoSuchContract"):
                pox_exporter.call_read_only("get-pox-info", [])

    def test_healthy_metrics_include_current_and_next_cycles(self):
        status = {
            "minimum_ustx": 50_000_000_000,
            "current_cycle": 123,
            "manager_registered": True,
            "signer_key_matches": True,
            "grant_valid": True,
            "delegated": {"current": 75_000_000_000, "next": 60_000_000_000},
            "eligible": {"current": True, "next": True},
            "shortfall": {"current": 0, "next": 0},
        }
        with (
            mock.patch.object(
                pox_exporter,
                "fetch_node_info",
                return_value=load_fixture("v2-info-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(pox_exporter, "fetch_pox5_status", return_value=status),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn('stacks_pox5_cycle_eligible{cycle="current"} 1', metrics)
        self.assertIn('stacks_pox5_cycle_eligible{cycle="next"} 1', metrics)
        self.assertIn('chain_id="0x00000001"', metrics)


if __name__ == "__main__":
    unittest.main()
