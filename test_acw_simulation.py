import unittest

from app.instruments.simulation_instrument import SimulationInstrument


class ACWHipotSimulationTests(unittest.TestCase):

    def setUp(self):
        self.instrument = SimulationInstrument({"name": "TOS9302"})
        self.instrument.connect()

    def test_uses_sequence_upper_limit_in_milliamps(self):
        result = self.instrument.execute_test(
            "acw",
            {
                "test_voltage_V": 1000,
                "limit_voltage_V": 1400,
                "frequency_Hz": 50,
                "test_time_s": 2,
                "rise_time_s": 2,
                "simulation_current_mA": 15,
                "upper": 20,
            },
        )

        self.assertEqual(result["measured_current_mA"], 15)
        self.assertEqual(result["upper_current_mA"], 20)
        self.assertEqual(result["judgment"], "PASS")

    def test_applies_configured_lower_current_limit(self):
        result = self.instrument.execute_test(
            "acw",
            {
                "test_voltage_V": 1000,
                "limit_voltage_V": 1400,
                "frequency_Hz": 50,
                "test_time_s": 2,
                "rise_time_s": 2,
                "simulation_current_mA": 9,
                "lower": 10,
                "upper": 20,
            },
        )

        self.assertEqual(result["lower_current_mA"], 10)
        self.assertEqual(result["judgment"], "FAIL")


if __name__ == "__main__":
    unittest.main()
