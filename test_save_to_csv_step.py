import csv
import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock, patch

from app.core.step_registry import StepRegistry
from app.core.validators.dependency_validator import (
    validate_power_supply_lifecycle,
    validate_sequence_dependencies,
)
from app.core.validators.step_validator import validate_step_parameters
from app.core.workflow_context import WorkflowContext
from app.core.workflow_engine import WorkflowEngine
from app.storage.result_validator import ResultValidator
from app.utils.app_paths import AppPaths
from app.workflows.build_result_step import BuildResultStep
from app.workflows.input_step import InputStep
from app.workflows.save_to_csv_step import SaveToCSVStep


def create_result():
    return {
        "system": {
            "test_id": "TEST-001",
            "timestamp": "2026-12-23T12:00:00+07:00",
            "model_id": "MODEL-A",
            "model_name": "Model A",
            "sequence_id": "SEQ-001",
            "application_mode": "SIMULATION",
            "execution_status": "COMPLETED",
        },
        "operator": {"id": "OP-001", "name": "Operator"},
        "product": {"serial_number": "SN-001"},
        "inputs": {
            "lot_number": "LOT-1",
            "fixture": "Fixture A",
        },
        "measurements": {
            "step_1": {
                "instrument": "Meter",
                "function": "ir",
                "voltage_V": 500.0,
                "resistance_ohm": 230.0,
                "readings": {
                    "peak": 230.0,
                },
                "judgment": "PASS",
                "simulation": True,
            },
            "step_2": {
                "current_A": 0.15,
            },
        },
        "test_judgments": {"step_2": "PASS"},
        "result": {"judgment": "PASS"},
        "custom": {},
    }


class SaveToCSVStepTests(unittest.TestCase):

    def test_saves_complete_result_to_configured_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = {
                "type": "save_to_csv",
                "parameters": {
                    "file": "data/results.csv",
                },
            }
            context = WorkflowContext(
                initial_data={"result": create_result()}
            )

            with patch.object(AppPaths, "application_root", return_value=root):
                outcome = SaveToCSVStep(config).execute(context)

            self.assertTrue(outcome.success, outcome.message)
            self.assertEqual(context.get("csv.status"), "SAVED")
            self.assertEqual(context.get("csv.record_id"), "TEST-001")

            with (root / "data" / "results.csv").open(
                "r", newline="", encoding="utf-8-sig"
            ) as file:
                rows = list(csv.reader(file))

            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(
                row[:6],
                [
                    "2026/12/23 12:00:00",
                    "Model A",
                    "OP-001",
                    "Operator",
                    "SN-001",
                    "PASS",
                ],
            )
            self.assertEqual(
                row[6:8],
                ["input.lot_number=LOT-1", "input.fixture=Fixture A"],
            )
            self.assertIn("step_1.voltage_V=500.0", row)
            self.assertIn("step_1.resistance_ohm=230.0", row)
            self.assertIn("step_2.current_A=0.15", row)
            self.assertIn("step_2.judgment=PASS", row)

    def test_appends_one_headerless_row_per_test(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = {
                "type": "save_to_csv",
                "parameters": {"file": "results.csv"},
            }
            context = WorkflowContext(
                initial_data={"result": create_result()}
            )

            with patch.object(AppPaths, "application_root", return_value=root):
                first = SaveToCSVStep(config).execute(context)
                second = SaveToCSVStep(config).execute(context)

            self.assertTrue(first.success, first.message)
            self.assertTrue(second.success, second.message)

            with (root / "results.csv").open(
                "r", newline="", encoding="utf-8-sig"
            ) as file:
                rows = list(csv.reader(file))

            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], rows[1])

    def test_build_result_keeps_each_input_and_formats_timestamp(self):
        context = WorkflowContext(
            operator={"id": "OP-001", "name": "Operator"},
            initial_data={
                "model_id": "MODEL-A",
                "model_name": "Model A",
                "sequence_id": "SEQ-001",
                "application_mode": "SIMULATION",
                "serial_number": "SN-001",
                "judgment": "PASS",
                "measurements": {
                    "test_step": {
                        "voltage_V": 500.0,
                        "resistance_ohm": 230.0,
                        "readings": {
                            "peak": 230.0,
                        },
                    }
                },
                "test_judgments": {"test_step": "PASS"},
            },
        )

        for step_id, field, value in (
            ("input_1", "lot_number", "LOT-1"),
            ("input_2", "fixture", "Fixture A"),
        ):
            step = InputStep({
                "id": step_id,
                "type": "input",
                "parameters": {"field": field},
            })
            outcome = step.complete(context, {"value": value})
            self.assertTrue(outcome.success)

        outcome = BuildResultStep({
            "type": "build_result",
            "parameters": {},
        }).execute(context)

        self.assertTrue(outcome.success, outcome.message)
        record = outcome.data
        self.assertRegex(
            record["system"]["timestamp"],
            r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$",
        )
        self.assertEqual(len(record["inputs"]), 2)
        self.assertIn("input.input_1.lot_number=LOT-1", record["export_row"])
        self.assertIn(
            "input.input_2.fixture=Fixture A",
            record["export_row"],
        )
        self.assertIn(
            "test_step.resistance_ohm=230.0",
            record["export_row"],
        )
        self.assertIn(
            "test_step.readings.peak=230.0",
            record["export_row"],
        )

    def test_build_result_filters_selected_fields_not_workflow_context(self):
        context = WorkflowContext(
            operator={"id": "OP-001", "name": "Operator"},
            initial_data={
                "model_id": "MODEL-A",
                "model_name": "Model A",
                "sequence_id": "SEQ-001",
                "application_mode": "SIMULATION",
                "serial_number": "SN-001",
                "judgment": "PASS",
                "measurements": {
                    "ir_step": {
                        "resistance_ohm": 230.0,
                        "voltage_V": 500.0,
                    }
                },
                "measurement_save_fields": {
                    "ir_step": ["resistance_ohm"],
                },
            },
        )

        outcome = BuildResultStep({
            "type": "build_result",
            "parameters": {},
        }).execute(context)

        self.assertTrue(outcome.success, outcome.message)
        self.assertEqual(
            outcome.data["measurements"]["ir_step"],
            {"resistance_ohm": 230.0},
        )
        self.assertEqual(
            context.get("measurements")["ir_step"]["voltage_V"],
            500.0,
        )
        self.assertNotIn(
            "ir_step.voltage_V=500.0",
            outcome.data["export_row"],
        )

    def test_result_validator_builds_summary_for_save_result_storage(self):
        validated = ResultValidator.validate(create_result())

        self.assertEqual(
            validated["export_row"][:6],
            [
                "2026/12/23 12:00:00",
                "Model A",
                "OP-001",
                "Operator",
                "SN-001",
                "PASS",
            ],
        )
        self.assertIn(
            "input.fixture=Fixture A",
            validated["export_row"],
        )

    def test_selected_measurement_fields_are_the_only_saved_values(self):
        record = create_result()
        record["measurement_save_fields"] = {
            "step_1": ["resistance_ohm"],
            "step_2": [],
        }

        validated = ResultValidator.validate(record)

        self.assertEqual(
            validated["measurements"]["step_1"],
            {"resistance_ohm": 230.0},
        )
        self.assertEqual(validated["measurements"]["step_2"], {})
        self.assertIn("step_1.resistance_ohm=230.0", validated["export_row"])
        self.assertNotIn("step_1.voltage_V=500.0", validated["export_row"])
        self.assertNotIn("step_2.current_A=0.15", validated["export_row"])

    def test_input_can_be_used_without_being_saved(self):
        context = WorkflowContext()
        step = InputStep({
            "id": "input_1",
            "type": "input",
            "parameters": {
                "field": "lot_number",
                "save_in_result": False,
            },
        })

        outcome = step.complete(context, {"value": "LOT-1"})

        self.assertTrue(outcome.success)
        self.assertEqual(context.get("lot_number"), "LOT-1")
        self.assertEqual(context.get("inputs"), None)

    def test_is_registered_and_rejects_non_csv_paths(self):
        self.assertTrue(StepRegistry().is_registered("save_to_csv"))

        errors = []
        validate_step_parameters(
            "save_to_csv",
            {"file": "results.json"},
            "Step 1",
            errors,
        )

        self.assertTrue(any(".csv extension" in error for error in errors))

    def test_validates_source_dependency_and_finalization_order(self):
        steps = [{
            "type": "save_to_csv",
            "parameters": {"source": "missing_result"},
        }]
        errors = []
        validate_sequence_dependencies(steps, errors)

        self.assertTrue(any("missing_result" in error for error in errors))

        steps.append({
            "type": "pcr500m_power_supply",
            "parameters": {"power_supply": "supply"},
        })
        errors = []
        validate_power_supply_lifecycle(steps, errors)

        self.assertTrue(any("must occur before" in error for error in errors))

    def test_validates_save_fields_even_when_step_has_other_rules(self):
        errors = []
        validate_step_parameters(
            "instrument_test",
            {
                "instrument": "kikusui",
                "function": "ir",
                "test_parameters": {
                    "test_voltage_V": 500,
                    "limit_voltage_V": 500,
                    "upper": 100,
                    "test_time_s": 1,
                },
                "save_fields": ["resistance_ohm", ""],
            },
            "Step 1",
            errors,
        )

        self.assertTrue(any("save_fields" in error for error in errors))

    def test_csv_save_allows_workflow_completion_without_save_result(self):
        engine = Mock()
        engine.active_power_supply_id = None
        engine.pcr500m_power_supply_worker = None
        engine.result_saved = False
        engine.context.get.return_value = "SAVED"

        WorkflowEngine.complete_workflow(engine)

        engine.fail.assert_not_called()
        engine.finished.emit.assert_called_once_with()
        self.assertFalse(engine.running)
        self.assertFalse(engine.waiting)

    def test_workflow_still_requires_a_saved_result(self):
        engine = Mock()
        engine.active_power_supply_id = None
        engine.pcr500m_power_supply_worker = None
        engine.result_saved = False
        engine.context.get.return_value = None

        WorkflowEngine.complete_workflow(engine)

        engine.fail.assert_called_once_with(
            "Workflow reached completion without a saved result record."
        )
        engine.finished.emit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
