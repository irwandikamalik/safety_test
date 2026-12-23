import math

from app.instruments.base_instrument import BaseInstrument


class SimulationInstrument(BaseInstrument):

    _shared_configuration_states = {}

    def __init__(self, configuration):

        self.configuration = configuration
        self.connected = False
        self.configuration_state = {}

    def connect(self):

        self.connected = True
        return True


    def disconnect(self):

        catalog_id = self.configuration.get(
            "catalog_id", ""
        )

        if catalog_id == "kikusui_pcr500m":

            state_key = self._get_configuration_state_key()

            if state_key in self._shared_configuration_states:

                self.output_off()

        self.connected = False


    def execute_test(self, function, parameters):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        if not isinstance(parameters, dict):
            raise ValueError(
                "Test parameters must be a dictionary."
            )

        function = str(function).strip().lower()

        if function == "acw":
            return self._simulate_ac_hipot(parameters)

        if function == "ir":
            return self._simulate_insulation_resistance(parameters)

        if function == "ecac":
            return self._simulate_ground_bond(
                "ecac",
                parameters
            )

        if function == "ecdc":
            return self._simulate_ground_bond(
                "ecdc",
                parameters
            )

        raise ValueError(
            f"Unsupported simulation function: {function}"
        )

    def _simulate_insulation_resistance(self, parameters):
        test_voltage = float(parameters["test_voltage_V"])
        voltage_limit = float(parameters["limit_voltage_V"])
        upper = float(parameters["upper"])
        lower = float(parameters.get("lower", 0.0))
        duration = float(parameters["test_time_s"])
        rise_time = float(parameters["rise_time_s"])
        judgment_delay = float(parameters.get("judgment_delay_s", 0.0))
        resistance = float(
            parameters.get("simulation_resistance_ohm", 100000000.0)
        )
        measured_voltage = float(
            parameters.get("simulation_voltage_V", test_voltage)
        )
        current = float(
            parameters.get(
                "simulation_current_A",
                measured_voltage / resistance if resistance else 0.0,
            )
        )

        numeric_values = (
            test_voltage,
            voltage_limit,
            upper,
            lower,
            duration,
            rise_time,
            judgment_delay,
            resistance,
            measured_voltage,
            current,
        )
        if not all(math.isfinite(value) for value in numeric_values):
            raise ValueError("IR test parameters must be finite numbers.")
        if (
            test_voltage <= 0
            or voltage_limit <= 0
            or upper <= 0
            or lower < 0
            or duration <= 0
            or rise_time < 0
            or judgment_delay < 0
            or resistance < 0
            or current < 0
        ):
            raise ValueError("Invalid Insulation Resistance Test parameters.")
        if test_voltage > voltage_limit:
            raise ValueError(
                "Test voltage exceeds the configured voltage limit."
            )
        if lower > upper:
            raise ValueError(
                "Lower resistance limit cannot exceed upper limit."
            )

        passed = lower <= resistance <= upper
        return {
            "instrument": self.configuration.get(
                "name", "Simulation Instrument"
            ),
            "instrument_function": "IR",
            "function": "ir",
            "voltage_V": measured_voltage,
            "current_A": current,
            "resistance_ohm": resistance,
            "test_time_s": duration,
            "judgment": "PASS" if passed else "FAIL",
            "result": "PASS" if passed else "FAIL",
            "simulation": True,
        }

    # ==================================================
    # AC HIPOT TEST
    # ==================================================

    def _simulate_ac_hipot(self, parameters):

        voltage = float(
            parameters.get("test_voltage_V", 0)
        )

        voltage_limit = float(
            parameters.get("limit_voltage_V", voltage)
        )

        frequency = float(
            parameters.get("frequency_Hz", 50.0)
        )

        measured_current = float(
            parameters.get("simulation_current_mA", 0.42)
        )

        duration = float(
            parameters.get(
                "test_time_s",
                parameters.get("test_duration_s", 2.0)
            )
        )

        upper_current = float(
            parameters.get(
                "upper",
                parameters.get(
                    "upper_mA",
                    parameters.get(
                        "current_limit_mA",
                        parameters.get(
                            "withstand_current_max_mA",
                            5.0
                        )
                    )
                )
            )
        )

        lower_current = float(
            parameters.get(
                "lower",
                parameters.get("lower_mA", 0.0)
            )
        )

        rise_time = float(
            parameters.get("rise_time_s", 0.0)
        )

        fall_time = float(
            parameters.get("fall_time_s", 0.0)
        )

        if (
            voltage <= 0
            or voltage_limit <= 0
            or frequency <= 0
            or duration <= 0
            or upper_current <= 0
            or lower_current < 0
            or rise_time < 0
            or fall_time < 0
        ):
            raise ValueError(
                "Invalid AC Hipot Test parameters."
            )

        if voltage > voltage_limit:
            raise ValueError(
                "Test voltage exceeds the configured voltage limit."
            )

        passed = (
            lower_current
            <= measured_current
            <= upper_current
        )

        return {
            "function": "acw",
            "test_voltage_V": voltage,
            "limit_voltage_V": voltage_limit,
            "frequency_Hz": frequency,
            "measured_current_mA": measured_current,
            "upper_current_mA": upper_current,
            "lower_current_mA": lower_current,
            "test_time_s": duration,
            "rise_time_s": rise_time,
            "fall_time_s": fall_time,
            "judgment": "PASS" if passed else "FAIL",
            "simulation": True
        }

    # ==================================================
    # GROUND BOND TEST (AC / DC)
    # ==================================================

    def _simulate_ground_bond(self, function, parameters):

        judge_type = str(parameters.get(
            "judge_type",
            "resistance"
        )).strip().lower()

        if judge_type not in ("resistance", "current"):
            raise ValueError(
                f"Unsupported Ground Bond judge type: {judge_type}"
            )

        test_current = float(
            parameters.get("test_current_A", 0)
        )

        duration = float(
            parameters.get(
                "test_time_s",
                parameters.get("test_duration_s", 2.0)
            )
        )

        if judge_type == "resistance":
            measured_resistance = float(
                parameters.get(
                    "simulation_resistance_mOhm",
                    80.0
                )
            )
            upper_resistance = (
                float(parameters["upper"]) * 1000
                if "upper" in parameters
                else float(
                    parameters.get("resistance_limit_mOhm", 100.0)
                )
            )
            lower_resistance = float(
                parameters.get("lower", 0.0)
            ) * 1000
            measured_value = measured_resistance
            lower_limit = lower_resistance
            upper_limit = upper_resistance
            measured_key = "measured_resistance_mOhm"
            lower_key = "lower_resistance_mOhm"
            upper_key = "upper_resistance_mOhm"
        else:
            measured_current = float(
                parameters.get("simulation_current_A", 0.08)
            )
            upper_current = float(parameters["upper"])
            lower_current = float(parameters.get("lower", 0.0))
            measured_value = measured_current
            lower_limit = lower_current
            upper_limit = upper_current
            measured_key = "measured_current_A"
            lower_key = "lower_current_A"
            upper_key = "upper_current_A"

        rise_time = float(
            parameters.get("rise_time_s", 0.0)
        )

        fall_time = float(
            parameters.get("fall_time_s", 0.0)
        )

        frequency = parameters.get("frequency_Hz")

        if (
            test_current <= 0
            or duration <= 0
            or upper_limit <= 0
            or lower_limit < 0
            or rise_time < 0
            or fall_time < 0
        ):
            raise ValueError(
                "Invalid Ground Bond Test parameters."
            )

        passed = lower_limit <= measured_value <= upper_limit

        result = {
            "function": function,
            "judge_type": judge_type,
            "test_current_A": test_current,
            measured_key: measured_value,
            lower_key: lower_limit,
            upper_key: upper_limit,
            "test_time_s": duration,
            "rise_time_s": rise_time,
            "fall_time_s": fall_time,
            "judgment": "PASS" if passed else "FAIL",
            "simulation": True
        }

        if frequency is not None:
            result["frequency_Hz"] = float(frequency)

        return result

    def _get_configuration_state_key(self):

        connection = self.configuration.get(
            "connection", {}
        )

        resource = connection.get(
            "resource",
            connection.get("port", "default")
        )

        driver = self.configuration.get(
            "driver",
            "simulation"
        )

        name = self.configuration.get(
            "name",
            "Simulation Instrument"
        )

        return f"{driver}:{name}:{resource}"

    # ==================================================
    # SIMULATED AC POWER SUPPLY CONFIGURATION
    # ==================================================

    def configure(self, parameters):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        if not isinstance(parameters, dict):
            raise ValueError(
                "Configuration must be a dictionary."
            )

        voltage_range = float(
            parameters.get("voltage_range_V", 270)
        )

        output_voltage = float(
            parameters.get("output_voltage_V", 230.0)
        )

        frequency = float(
            parameters.get("frequency_Hz", 50.0)
        )

        if voltage_range != 270:
            raise ValueError(
                "Simulation currently supports 270 V range."
            )

        if not 0 < output_voltage <= 275:
            raise ValueError(
                "Invalid output voltage."
            )

        if not 40 <= frequency <= 500:
            raise ValueError(
                "Invalid output frequency."
            )

        self.configuration_state = {
            "instrument": self.configuration.get(
                "name",
                "Simulation Instrument"
            ),
            "output_mode": "AC",
            "output_status": "OFF",
            "voltage_range_V": voltage_range,
            "output_voltage_V": output_voltage,
            "frequency_Hz": frequency
        }

        state_key = self._get_configuration_state_key()

        self._save_configuration_state()

        return {
            **self.configuration_state,
            "verification": {
                "output_mode": True,
                "voltage_range_V": True,
                "output_voltage_V": True,
                "frequency_Hz": True
            },
            "judgment": "PASS",
            "simulation": True
        }

    def read_configuration(self):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        state_key = self._get_configuration_state_key()

        configuration_state = (
            SimulationInstrument._shared_configuration_states.get(
                state_key
            )
        )

        if not configuration_state:
            raise RuntimeError(
                "PCR500M simulation has not been configured."
            )

        self.configuration_state = configuration_state.copy()

        return {
            **self.configuration_state,
            "simulation": True
        }


    # ==================================================
    # SIMULATED OUTPUT CONTROL
    # ==================================================

    def _save_configuration_state(self):

        state_key = self._get_configuration_state_key()

        SimulationInstrument._shared_configuration_states[
            state_key
        ] = self.configuration_state.copy()

    def output_on(
        self,
        safety_approved=False,
        expected_configuration=None,
    ):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        if safety_approved is not True:
            raise PermissionError(
                "PCR500M simulation output requires "
                "explicit safety approval."
            )

        actual = self.read_configuration()

        if actual["output_status"] != "OFF":
            raise RuntimeError(
                "PCR500M simulation output must be OFF "
                "before activation."
            )

        if actual["output_mode"].upper() != "AC":
            raise RuntimeError(
                "PCR500M simulation output mode is not AC."
            )

        voltage_range = float(
            actual["voltage_range_V"]
        )

        output_voltage = float(
            actual["output_voltage_V"]
        )

        frequency = float(
            actual["frequency_Hz"]
        )

        if voltage_range != 270:
            raise RuntimeError(
                "PCR500M simulation requires 270 V range."
            )

        if not 0 < output_voltage <= 275:
            raise RuntimeError(
                "Invalid simulated output voltage."
            )

        if not 40 <= frequency <= 500:
            raise RuntimeError(
                "Invalid simulated output frequency."
            )

        expected_values = expected_configuration or {
            "voltage_range_V": 270.0,
            "output_voltage_V": 230.0,
            "frequency_Hz": 50.0,
        }
        if not isinstance(expected_values, dict):
            raise ValueError(
                "Expected PCR500M simulation configuration "
                "must be an object."
            )
        if any(
            isinstance(expected_values.get(key), bool)
            for key in (
                "voltage_range_V",
                "output_voltage_V",
                "frequency_Hz",
            )
        ):
            raise ValueError(
                "Expected PCR500M simulation settings must be numeric."
            )

        try:
            expected = {
                "voltage_range_V": float(
                    expected_values["voltage_range_V"]
                ),
                "output_voltage_V": float(
                    expected_values["output_voltage_V"]
                ),
                "frequency_Hz": float(
                    expected_values["frequency_Hz"]
                ),
            }
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "Expected PCR500M simulation configuration is incomplete."
            ) from error
        if not all(math.isfinite(value) for value in expected.values()):
            raise ValueError(
                "Expected PCR500M simulation settings must be finite."
            )

        if (
            expected["voltage_range_V"] != voltage_range
            or abs(expected["output_voltage_V"] - output_voltage) >= 0.01
            or abs(expected["frequency_Hz"] - frequency) >= 0.01
        ):
            raise RuntimeError(
                "PCR500M simulation configuration does not match "
                "the approved settings."
            )

        self.configuration_state["output_status"] = "ON"

        self._save_configuration_state()

        result = self.read_configuration()

        if result["output_status"] != "ON":
            self.output_off()

            raise RuntimeError(
                "PCR500M simulation output ON verification failed."
            )

        return {
            "output_status": "ON",
            "output_voltage_V": output_voltage,
            "frequency_Hz": frequency,
            "judgment": "PASS",
            "simulation": True
        }

    def output_off(self):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        state_key = self._get_configuration_state_key()

        if state_key not in self._shared_configuration_states:
            return True

        self.configuration_state = (
            self._shared_configuration_states[
                state_key
            ].copy()
        )

        self.configuration_state["output_status"] = "OFF"

        self._save_configuration_state()

        result = self.read_configuration()

        if result["output_status"] != "OFF":
            raise RuntimeError(
                "PCR500M simulation output OFF verification failed."
            )

        return True


    # ==================================================
    # LIVE MEASUREMENT SIMULATION
    # ==================================================

    def read_measurements(self, parameters):

        if not self.connected:
            raise RuntimeError(
                "Simulation instrument is not connected."
            )

        measurements = parameters.get(
            "measurements", []
        )

        simulation_values = parameters.get(
            "simulation_values", {}
        )

        results = {}

        default_values = {
            "voltage": 220.5,
            "current": 1.25,
            "active_power": 275.6,
            "current_frequency": 50.0,
            "voltage_frequency": 50.0
        }

        for measurement in measurements:

            measurement_id = measurement["id"]

            value = simulation_values.get(
                measurement_id,
                default_values.get(
                    measurement_id,
                    0.0
                )
            )

            results[measurement_id] = {
                "value": float(value),
                "unit": measurement.get("unit", "")
            }

        return {
            "instrument": self.configuration.get(
                "name",
                "Simulation Instrument"
            ),
            "measurements": results,
            "simulation": True
        }