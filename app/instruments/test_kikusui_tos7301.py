import json
from pathlib import Path
import unittest
from unittest.mock import patch

from app.core.instrument_profiles import TEST_FUNCTION_SCHEMAS
from app.core.validators.instrument_validator import validate_step_instruments
from app.core.validators.step_validator import validate_step_parameters
from app.instruments.driver_registry import DriverRegistry
from app.instruments.kikusui_tos7301_instrument import (
    KikusuiTOS7301Instrument,
)
from app.instruments.simulation_instrument import SimulationInstrument


class KikusuiTOS7301InstrumentTests(unittest.TestCase):

    def test_driver_registry_creates_tos7301_instrument(self):
        instrument = DriverRegistry().create(
            "kikusui_tos7301",
            {"name": "Kikusui TOS7301"},
        )

        self.assertIsInstance(instrument, KikusuiTOS7301Instrument)

    def test_catalog_and_editor_schema_expose_ir_only(self):
        root = Path(__file__).resolve().parents[2]
        with (root / "config" / "global" / "instrument_catalog.json").open(
            encoding="utf-8"
        ) as catalog_file:
            catalog = json.load(catalog_file)

        supported = catalog["instruments"]["kikusui_tos7301"][
            "supported_functions"
        ]
        self.assertEqual(supported, ["ir"])
        self.assertEqual(
            catalog["instruments"]["kikusui_tos9302"]["supported_functions"],
            ["acw", "ecac", "ecdc"],
        )
        self.assertIn("ir", TEST_FUNCTION_SCHEMAS)

    def test_tos7301_ir_step_validates_and_rejects_acw(self):
        root = Path(__file__).resolve().parents[2]
        with (root / "config" / "global" / "instrument_catalog.json").open(
            encoding="utf-8"
        ) as catalog_file:
            catalog = json.load(catalog_file)
        with (
            root / "config" / "models" / "MODEL-A" / "instruments.json"
        ).open(encoding="utf-8") as model_file:
            model_instruments = json.load(model_file)

        step_parameters = {
            "instrument": "kikusui_tos7301",
            "function": "ir",
            "test_parameters": {
                "test_voltage_V": 500,
                "limit_voltage_V": 600,
                "upper": 100000000,
                "test_time_s": 1,
                "rise_time_s": 0.2,
            },
        }
        errors = []
        validate_step_parameters(
            "instrument_test", step_parameters, "Step 1", errors
        )
        validate_step_instruments(
            "instrument_test",
            step_parameters,
            model_instruments,
            catalog,
            "Step 1",
            errors,
        )
        self.assertEqual(errors, [])

        step_parameters["test_parameters"]["test_voltage_V"] = 700
        errors = []
        validate_step_parameters(
            "instrument_test", step_parameters, "Step 1", errors
        )
        self.assertTrue(any("cannot exceed" in error for error in errors))

        step_parameters["test_parameters"]["test_voltage_V"] = 500
        step_parameters["function"] = "acw"
        errors = []
        validate_step_instruments(
            "instrument_test",
            step_parameters,
            model_instruments,
            catalog,
            "Step 1",
            errors,
        )
        self.assertTrue(any("not supported" in error for error in errors))

    def test_ir_result_parser_preserves_extended_judgment(self):
        instrument = KikusuiTOS7301Instrument({})

        result = instrument._parse_test_result(
            '"IR",500.0,0.000005,100000000,1.25,"U-FAIL(dV)"'
        )

        self.assertEqual(result["instrument"], "Kikusui TOS7301")
        self.assertEqual(result["instrument_function"], "IR")
        self.assertEqual(result["voltage_V"], 500.0)
        self.assertEqual(result["current_A"], 0.000005)
        self.assertEqual(result["resistance_ohm"], 100000000.0)
        self.assertEqual(result["judgment"], "U-FAIL(DV)")
        self.assertEqual(result["result"], "FAIL")

    def test_execute_test_uses_only_ir_scpi_configuration(self):
        instrument = KikusuiTOS7301Instrument({})
        instrument.connected = True
        instrument.instrument = object()
        parameters = {
            "test_voltage_V": 500,
            "limit_voltage_V": 600,
            "upper": 100000000,
            "lower": 1000000,
            "test_time_s": 1,
            "rise_time_s": 0.2,
            "judgment_delay_s": 0.1,
        }

        with (
            patch.object(instrument, "_write") as write,
            patch.object(
                instrument,
                "_query",
                side_effect=[
                    '0,"No error"',
                    '"IR",500,0.000005,100000000,1,"PASS"',
                ],
            ),
            patch.object(instrument, "_wait_for_test_complete", return_value=1),
        ):
            result = instrument.execute_test("ir", parameters)

        commands = [call.args[0] for call in write.call_args_list]
        self.assertIn("FUNC IR", commands)
        self.assertIn("IR:VOLT 500", commands)
        self.assertIn("IR:VOLT:PROT 600", commands)
        self.assertIn("SENS:IR:JUDG 1e+08OHM", commands)
        self.assertIn("SENS:IR:JUDG:LOW 1e+06OHM", commands)
        self.assertIn("RES:FORM FUNC,VOLT,CURR,RES,ETIM,JUDG", commands)
        self.assertLess(
            commands.index("IR:VOLT:SWE:TIM 0.2"),
            commands.index("IR:VOLT:SWE:TIM:STAT ON"),
        )
        self.assertLess(
            commands.index("IR:VOLT:TIM 1"),
            commands.index("IR:VOLT:TIM:STAT ON"),
        )
        self.assertFalse(any("ACW" in command or "EC:" in command for command in commands))
        self.assertEqual(result["function"], "ir")
        self.assertEqual(result["judgment"], "PASS")

    def test_scpi_configuration_error_is_reported(self):
        instrument = KikusuiTOS7301Instrument({})
        instrument.connected = True
        instrument.instrument = object()

        with patch.object(
            instrument,
            "_query",
            side_effect=['-221,"Settings conflict"', '0,"No error"'],
        ):
            with self.assertRaisesRegex(RuntimeError, "-221"):
                instrument._raise_scpi_errors()

    def test_idle_status_fails_fast_with_scpi_error(self):
        instrument = KikusuiTOS7301Instrument({})
        instrument.connected = True
        instrument.instrument = object()

        with (
            patch.object(instrument, "_query", return_value="512"),
            patch.object(
                instrument,
                "_read_scpi_errors",
                return_value=['-221,"Settings conflict"'],
            ),
            patch("app.instruments.kikusui_tos7301_instrument.time.monotonic",
                  side_effect=[0, 6]),
            patch("app.instruments.kikusui_tos7301_instrument.time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Settings conflict"):
                instrument._wait_for_test_complete({
                    "test_time_s": 2,
                    "rise_time_s": 2,
                })

    def test_rejects_non_ir_function_and_voltage_over_protection(self):
        instrument = KikusuiTOS7301Instrument({})
        instrument.connected = True
        instrument.instrument = object()

        with self.assertRaisesRegex(ValueError, "Unsupported TOS7301"):
            instrument.execute_test("acw", {})

        with self.assertRaisesRegex(ValueError, "exceeds"):
            instrument._configure_ir({
                "test_voltage_V": 700,
                "limit_voltage_V": 600,
                "upper": 100000000,
                "test_time_s": 1,
                "rise_time_s": 0,
            })

    def test_ir_simulation_returns_insulation_measurement_and_judgment(self):
        instrument = SimulationInstrument({"name": "Simulated TOS7301"})
        instrument.connect()
        result = instrument.execute_test("ir", {
            "test_voltage_V": 500,
            "limit_voltage_V": 600,
            "upper": 100000000,
            "test_time_s": 1,
            "rise_time_s": 0.2,
        })

        self.assertEqual(result["function"], "ir")
        self.assertEqual(result["resistance_ohm"], 100000000)
        self.assertEqual(result["judgment"], "PASS")
        self.assertTrue(result["simulation"])


if __name__ == "__main__":
    unittest.main()
