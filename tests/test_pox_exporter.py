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
    tip_block_id = "cc" * 32

    def setUp(self):
        self.readonly = load_fixture("pox5-readonly.json")
        self.patches = [
            mock.patch.object(pox_exporter, "SIGNER_MANAGER_PRINCIPAL", self.manager),
            mock.patch.object(pox_exporter, "SIGNER_PUBLIC_KEY", self.signer_key),
            mock.patch.object(
                pox_exporter,
                "capture_closing_node_info",
                return_value=load_fixture("v2-info-mainnet.json"),
            ),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patches):
            patcher.stop()

    def decoded(self, fixture_name):
        return pox_exporter.decode_clarity_value(self.readonly[fixture_name]["result"])

    def call_read_only(
        self,
        signer="registered",
        grant="valid",
        next_amount="delegated-next",
        next_membership="signer-set-member",
    ):
        def caller(function_name, arguments, tip_block_id):
            self.assertEqual(tip_block_id, self.tip_block_id)
            if function_name == "get-pox-info":
                fixture_name = "get-pox-info"
            elif function_name == "get-signer-info":
                fixture_name = f"get-signer-info-{signer}"
            elif function_name == "verify-signer-key-grant":
                fixture_name = f"verify-signer-key-grant-{grant}"
            elif function_name == "get-amount-delegated-for-signer":
                cycle = pox_exporter.decode_clarity_value(arguments[1])
                fixture_name = "delegated-current" if cycle == 123 else next_amount
            elif function_name == "signer-set-contains-for-cycle":
                cycle = pox_exporter.decode_clarity_value(arguments[1])
                fixture_name = "signer-set-member" if cycle == 123 else next_membership
            else:
                raise AssertionError(f"unexpected function: {function_name}")
            return self.decoded(fixture_name)

        return caller

    def anchor(self, tip_block_id=None, tip_height=800000, burn_height=924250):
        node_info = load_fixture("v2-info-mainnet.json")
        node_info["stacks_tip_height"] = tip_height
        node_info["burn_block_height"] = burn_height
        return pox_exporter.ChainAnchor(
            tip_block_id=tip_block_id or self.tip_block_id,
            tip_height=tip_height,
            burn_height=burn_height,
            node_info=node_info,
        )

    def healthy_status(self):
        return {
            "minimum_ustx": 50_000_000_000,
            "node_current_cycle": 123,
            "contract_current_cycle": 123,
            "manager_registered": True,
            "signer_key_matches": True,
            "grant_valid": True,
            "delegated": {"current": 75_000_000_000, "next": 60_000_000_000},
            "in_signer_set": {"current": True, "next": True},
            "threshold_membership_consistent": {"current": True, "next": True},
            "eligible": {"current": True, "next": True},
            "shortfall": {"current": 0, "next": 0},
        }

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
            status = pox_exporter.fetch_pox5_status(123, self.tip_block_id)

        self.assertTrue(status["manager_registered"])
        self.assertTrue(status["signer_key_matches"])
        self.assertTrue(status["grant_valid"])
        self.assertTrue(status["in_signer_set"]["current"])
        self.assertTrue(status["in_signer_set"]["next"])
        self.assertTrue(status["eligible"]["current"])
        self.assertTrue(status["eligible"]["next"])

    def test_unregistered_manager_is_ineligible(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(signer="unregistered"),
        ):
            status = pox_exporter.fetch_pox5_status(123, self.tip_block_id)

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
            status = pox_exporter.fetch_pox5_status(123, self.tip_block_id)

        self.assertFalse(status["grant_valid"])
        self.assertTrue(status["manager_registered"])
        self.assertTrue(status["eligible"]["current"])

    def test_malformed_successful_grant_fails_closed(self):
        base_caller = self.call_read_only()

        for malformed_value in (False, 0):
            with self.subTest(value=malformed_value):

                def caller(
                    function_name,
                    arguments,
                    tip_block_id,
                    malformed_value=malformed_value,
                ):
                    if function_name == "verify-signer-key-grant":
                        return {
                            "type": "response",
                            "ok": True,
                            "value": malformed_value,
                        }
                    return base_caller(function_name, arguments, tip_block_id)

                with (
                    mock.patch.object(
                        pox_exporter, "call_read_only", side_effect=caller
                    ),
                    self.assertRaisesRegex(
                        pox_exporter.ExporterError, "unexpected success value"
                    ),
                ):
                    pox_exporter.fetch_pox5_status(123, self.tip_block_id)

    def test_below_threshold_next_cycle_is_ineligible(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(
                next_amount="delegated-below-threshold",
                next_membership="signer-set-not-member",
            ),
        ):
            status = pox_exporter.fetch_pox5_status(123, self.tip_block_id)

        self.assertTrue(status["eligible"]["current"])
        self.assertFalse(status["eligible"]["next"])
        self.assertEqual(status["shortfall"]["next"], 10_000_000_000)

    def test_threshold_without_membership_is_not_eligible(self):
        with mock.patch.object(
            pox_exporter,
            "call_read_only",
            side_effect=self.call_read_only(next_membership="signer-set-not-member"),
        ):
            status = pox_exporter.fetch_pox5_status(123, self.tip_block_id)

        self.assertFalse(status["in_signer_set"]["next"])
        self.assertFalse(status["threshold_membership_consistent"]["next"])
        self.assertFalse(status["eligible"]["next"])

    def test_relative_cycles_follow_node_when_contract_cycle_lags(self):
        observed_cycles = []
        base_caller = self.call_read_only()

        def caller(function_name, arguments, tip_block_id):
            if function_name in {
                "get-amount-delegated-for-signer",
                "signer-set-contains-for-cycle",
            }:
                observed_cycles.append(pox_exporter.decode_clarity_value(arguments[1]))
            return base_caller(function_name, arguments, tip_block_id)

        with mock.patch.object(pox_exporter, "call_read_only", side_effect=caller):
            status = pox_exporter.fetch_pox5_status(124, self.tip_block_id)

        self.assertEqual(status["node_current_cycle"], 124)
        self.assertEqual(status["contract_current_cycle"], 123)
        self.assertEqual(set(observed_cycles), {124, 125})
        self.assertTrue(status["eligible"]["current"])

    def test_rpc_failure_marks_contract_down(self):
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=self.anchor(),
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
        with (
            mock.patch.object(
                pox_exporter,
                "_request_json",
                return_value=self.readonly["rpc-failure"],
            ),
            self.assertRaisesRegex(pox_exporter.ExporterError, "NoSuchContract"),
        ):
            pox_exporter.call_read_only("get-pox-info", [], self.tip_block_id)

    def test_call_read_only_rejects_non_string_result(self):
        with (
            mock.patch.object(
                pox_exporter,
                "_request_json",
                return_value={"okay": True, "result": 123},
            ),
            self.assertRaises(pox_exporter.ExporterError),
        ):
            pox_exporter.call_read_only("get-pox-info", [], self.tip_block_id)

    def test_healthy_metrics_include_current_and_next_cycles(self):
        status = {
            "minimum_ustx": 50_000_000_000,
            "node_current_cycle": 123,
            "contract_current_cycle": 123,
            "manager_registered": True,
            "signer_key_matches": True,
            "grant_valid": True,
            "delegated": {"current": 75_000_000_000, "next": 60_000_000_000},
            "in_signer_set": {"current": True, "next": True},
            "threshold_membership_consistent": {"current": True, "next": True},
            "eligible": {"current": True, "next": True},
            "shortfall": {"current": 0, "next": 0},
        }
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=self.anchor(),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(pox_exporter, "fetch_pox5_status", return_value=status),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn(
            'stacks_pox5_cycle_eligible{cycle="current",reward_cycle="123"} 1',
            metrics,
        )
        self.assertIn(
            'stacks_pox5_cycle_eligible{cycle="next",reward_cycle="124"} 1',
            metrics,
        )
        self.assertIn(
            'stacks_pox5_signer_set_member{cycle="current",reward_cycle="123"} 1',
            metrics,
        )
        self.assertIn(
            'stacks_pox5_threshold_membership_consistent{cycle="next",reward_cycle="124"} 1',
            metrics,
        )
        self.assertIn("stacks_pox5_contract_cycle_aligned 1", metrics)
        self.assertIn('chain_id="0x00000001"', metrics)

    def test_metrics_report_contract_cycle_lag_without_relabeling_cycles(self):
        status = {
            "minimum_ustx": 50_000_000_000,
            "node_current_cycle": 123,
            "contract_current_cycle": 122,
            "manager_registered": True,
            "signer_key_matches": True,
            "grant_valid": True,
            "delegated": {"current": 75_000_000_000, "next": 60_000_000_000},
            "in_signer_set": {"current": True, "next": True},
            "threshold_membership_consistent": {"current": True, "next": True},
            "eligible": {"current": True, "next": True},
            "shortfall": {"current": 0, "next": 0},
        }
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=self.anchor(),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(pox_exporter, "fetch_pox5_status", return_value=status),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox5_contract_reward_cycle 122", metrics)
        self.assertIn("stacks_pox5_contract_cycle_aligned 0", metrics)
        self.assertIn(
            'stacks_pox5_cycle_eligible{cycle="current",reward_cycle="123"} 1',
            metrics,
        )

    def test_capture_chain_anchor_validates_core_tip(self):
        with (
            mock.patch.object(
                pox_exporter,
                "fetch_node_info",
                return_value=load_fixture("v2-info-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_tenure_info",
                return_value=load_fixture("v3-tenures-info-mainnet.json"),
            ),
        ):
            anchor = pox_exporter.capture_chain_anchor()

        self.assertEqual(anchor.tip_block_id, self.tip_block_id)
        self.assertEqual(anchor.tip_height, 800000)
        self.assertEqual(anchor.burn_height, 924250)

    def test_metrics_pin_all_reads_to_one_stable_tip(self):
        status = {
            "minimum_ustx": 50_000_000_000,
            "node_current_cycle": 123,
            "contract_current_cycle": 123,
            "manager_registered": True,
            "signer_key_matches": True,
            "grant_valid": True,
            "delegated": {"current": 75_000_000_000, "next": 60_000_000_000},
            "in_signer_set": {"current": True, "next": True},
            "threshold_membership_consistent": {"current": True, "next": True},
            "eligible": {"current": True, "next": True},
            "shortfall": {"current": 0, "next": 0},
        }
        with (
            mock.patch.object(
                pox_exporter, "capture_chain_anchor", return_value=self.anchor()
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ) as fetch_pox,
            mock.patch.object(
                pox_exporter, "fetch_pox5_status", return_value=status
            ) as fetch_status,
        ):
            metrics = pox_exporter.generate_metrics()

        fetch_pox.assert_called_once_with(self.tip_block_id)
        fetch_status.assert_called_once_with(123, self.tip_block_id)
        self.assertIn("stacks_pox5_contract_up 1", metrics)

    def test_forward_tip_progress_keeps_pinned_snapshot_healthy(self):
        first = self.anchor()
        second = self.anchor(tip_block_id="dd" * 32, tip_height=800001)
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=first,
            ),
            mock.patch.object(
                pox_exporter,
                "capture_closing_node_info",
                return_value=second.node_info,
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox5_status",
                return_value=self.healthy_status(),
            ),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_node_info_up 1", metrics)
        self.assertIn("stacks_pox_up 1", metrics)
        self.assertIn("stacks_pox5_contract_up 1", metrics)

    def test_closing_burn_height_race_is_retried_then_fails_closed(self):
        first = self.anchor()
        changed_burn = self.anchor(burn_height=first.burn_height + 1).node_info
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=first,
            ),
            mock.patch.object(
                pox_exporter,
                "capture_closing_node_info",
                return_value=changed_burn,
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox5_status",
                return_value=self.healthy_status(),
            ),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_node_info_up 0", metrics)
        self.assertIn("stacks_pox_up 0", metrics)
        self.assertNotIn("\nstacks_pox_current_cycle ", metrics)

    def test_closing_network_change_is_retried_then_fails_closed(self):
        first = self.anchor()
        changed_network = self.anchor().node_info
        changed_network["network_id"] = 0x80000000
        with (
            mock.patch.object(
                pox_exporter,
                "capture_chain_anchor",
                return_value=first,
            ),
            mock.patch.object(
                pox_exporter,
                "capture_closing_node_info",
                return_value=changed_network,
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox5_status",
                return_value=self.healthy_status(),
            ),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_node_info_up 0", metrics)
        self.assertIn("stacks_pox_up 0", metrics)
        self.assertNotIn("\nstacks_pox_current_cycle ", metrics)

    def test_burn_height_race_is_retried_then_fails_closed(self):
        pox_info = load_fixture("v2-pox-mainnet.json")
        pox_info["current_burnchain_block_height"] += 1
        with (
            mock.patch.object(
                pox_exporter, "capture_chain_anchor", return_value=self.anchor()
            ),
            mock.patch.object(pox_exporter, "fetch_pox_info", return_value=pox_info),
            mock.patch.object(pox_exporter, "fetch_pox5_status") as fetch_status,
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_node_info_up 0", metrics)
        self.assertIn("stacks_pox_up 0", metrics)
        self.assertNotIn("\nstacks_pox_current_cycle ", metrics)
        fetch_status.assert_not_called()

    def test_partial_pox_success_fails_closed_without_derived_metrics(self):
        with (
            mock.patch.object(
                pox_exporter, "capture_chain_anchor", return_value=self.anchor()
            ),
            mock.patch.object(pox_exporter, "fetch_pox_info", return_value={}),
            mock.patch.object(pox_exporter, "fetch_pox5_status") as fetch_status,
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_node_info_up 1", metrics)
        self.assertIn("stacks_pox_up 0", metrics)
        self.assertIn("stacks_pox5_contract_up 0", metrics)
        self.assertNotIn("\nstacks_pox_current_cycle ", metrics)
        fetch_status.assert_not_called()

    def test_pox_schema_rejects_bool_and_inconsistent_cycles(self):
        malformed = load_fixture("v2-pox-mainnet.json")
        malformed["current_cycle"]["id"] = True
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(malformed)

        malformed = load_fixture("v2-pox-mainnet.json")
        malformed["next_cycle"]["blocks_until_prepare_phase"] = 2001
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(malformed)

        malformed = load_fixture("v2-pox-mainnet.json")
        malformed["next_cycle"]["blocks_until_reward_phase"] = 2101
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(malformed)

        malformed = load_fixture("v2-pox-mainnet.json")
        malformed["next_cycle"]["blocks_until_prepare_phase"] = 1000
        malformed["next_cycle"]["blocks_until_reward_phase"] = 1001
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(malformed)

    def test_prepare_phase_negative_countdown_is_valid(self):
        pox_info = load_fixture("v2-pox-mainnet.json")
        pox_info["next_cycle"]["blocks_until_prepare_phase"] = -1
        pox_info["next_cycle"]["blocks_until_reward_phase"] = 99

        self.assertIs(pox_exporter.validate_pox_info(pox_info), pox_info)

        pox_info["next_cycle"]["blocks_until_prepare_phase"] = -100
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(pox_info)

        malformed = load_fixture("v2-pox-mainnet.json")
        malformed["next_cycle"]["id"] = 999
        with self.assertRaises(pox_exporter.ExporterError):
            pox_exporter.validate_pox_info(malformed)

    def test_wrong_active_contract_is_reported_and_not_queried(self):
        pox_info = load_fixture("v2-pox-mainnet.json")
        pox_info["contract_id"] = "SP000000000000000000002Q6VF78.pox-4"
        with (
            mock.patch.object(
                pox_exporter, "capture_chain_anchor", return_value=self.anchor()
            ),
            mock.patch.object(pox_exporter, "fetch_pox_info", return_value=pox_info),
            mock.patch.object(pox_exporter, "fetch_pox5_status") as fetch_status,
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertIn("stacks_pox_up 1", metrics)
        self.assertIn("stacks_pox5_active_contract 0", metrics)
        self.assertIn("stacks_pox5_contract_up 0", metrics)
        fetch_status.assert_not_called()

    def test_cycle_metadata_does_not_create_volatile_label_series(self):
        with (
            mock.patch.object(
                pox_exporter, "capture_chain_anchor", return_value=self.anchor()
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox_info",
                return_value=load_fixture("v2-pox-mainnet.json"),
            ),
            mock.patch.object(
                pox_exporter,
                "fetch_pox5_status",
                side_effect=pox_exporter.ExporterError("stop after PoX"),
            ),
        ):
            metrics = pox_exporter.generate_metrics()

        self.assertNotIn("stacks_pox_info{", metrics)


if __name__ == "__main__":
    unittest.main()
