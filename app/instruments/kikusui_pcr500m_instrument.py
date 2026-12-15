import math

from app.instruments.visa_base import BaseVisaInstrument


class KikusuiPCR500MInstrument(BaseVisaInstrument):

    instrument_label = "Kikusui PCR500M"

    def __init__(self, configuration):
        super().__init__(configuration)
        self.output_off_verified = False

    # ==================================================
    # CONNECTION
    # ==================================================

    def connect(self):
        if self.connected:
            return True

        try:
            self._open_visa_resource(
                default_timeout=5000,
                default_read_termination="\n",
                default_write_termination="\r\n",
                missing_resource_message="PCR500M VISA resource is not configured.",
                mark_connected_early=True,
            )
            self.output_off_verified = False
            self._apply_serial_settings(
                default_baud_rate=19200,
                default_data_bits=8,
                default_parity="NONE",
                default_stop_bits=1,
                default_flow_control="XON_XOFF",
            )
            return True
        except Exception:
            try:
                self.disconnect()
            except Exception:
                pass
            raise

    def disconnect(self):

        if self.instrument is None:
            return True

        if not self.connected:
            raise RuntimeError(
                "PCR500M connection state is invalid."
            )

        # ==============================================
        # VERIFY OUTPUT OFF
        # ==============================================

        try:

            # Reuse the successful verification performed
            # by output_off() if it is still valid.
            if not self.output_off_verified:

                status = self._parse_output_status(
                    self._query("OUTP?")
                )

                if status == "ON":

                    self.output_off()

                elif status == "OFF":

                    self.output_off_verified = True

                else:

                    raise RuntimeError(
                        "PCR500M output status is unknown."
                    )

            if not self.output_off_verified:

                raise RuntimeError(
                    "PCR500M output OFF could not be verified."
                )

        except Exception as error:

            raise RuntimeError(
                "PCR500M disconnect aborted. "
                "Output OFF could not be verified. "
                f"Underlying error: {error}"
            ) from error

        # ==============================================
        # CLOSE AFTER VERIFIED OFF
        # ==============================================

        try:
            self._close_visa_resources()
            self.output_off_verified = False
            return True

        except Exception as error:

            raise RuntimeError(
                f"PCR500M VISA resource close failed: {error}"
            ) from error

    # ==================================================
    # IDENTIFICATION
    # ==================================================

    def identify(self):

        self._require_connection()

        command = self.command_config.get(
            "identify", "*IDN?"
        )

        identity = self._query(command)

        if "PCR500M" not in identity.upper():

            raise RuntimeError(
                "Connected instrument is not identified "
                "as Kikusui PCR500M."
            )

        return identity

    # ==================================================
    # CONFIGURATION
    # ==================================================

    def configure(self, parameters):

        self._require_connection()

        if not isinstance(parameters, dict):
            raise ValueError(
                "PCR500M configuration must be a dictionary."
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
                "PCR500M configuration currently supports "
                "the verified 270 V range only."
            )

        if not 0 < output_voltage <= 275:
            raise ValueError(
                "Output voltage must be greater than 0 "
                "and not exceed 275 V."
            )

        if not 40 <= frequency <= 500:
            raise ValueError(
                "Output frequency must be between 40 and 500 Hz."
            )

        try:

            # Output must be OFF before changing configuration.
            self.output_off()

            self._write("OUTP:COUP AC")
            self._write(
                f"VOLT:RANG {voltage_range:g}"
            )
            self._write(
                f"VOLT {output_voltage:g}"
            )
            self._write(
                f"FREQ {frequency:g}"
            )

            result = self.read_configuration()

            expected = {
                "output_mode": "AC",
                "voltage_range_V": voltage_range,
                "output_voltage_V": output_voltage,
                "frequency_Hz": frequency
            }

            checks = {
                "output_mode": (
                    result["output_mode"].upper()
                    == expected["output_mode"]
                )
            }

            for key in (
                "voltage_range_V",
                "output_voltage_V",
                "frequency_Hz"
            ):

                checks[key] = abs(
                    float(result[key]) - expected[key]
                ) < 0.01

            if not all(checks.values()):

                raise RuntimeError(
                    "PCR500M configuration verification failed: "
                    f"{checks}"
                )

            if result["output_status"] != "OFF":

                raise RuntimeError(
                    "PCR500M output unexpectedly turned ON "
                    "during configuration."
                )

            return {
                "instrument": "Kikusui PCR500M",
                **result,
                "verification": checks,
                "judgment": "PASS",
                "simulation": False
            }

        except Exception as error:

            try:
                self.output_off()

            except Exception as shutdown_error:

                raise RuntimeError(
                    f"PCR500M configuration failed: {error}. "
                    f"Output OFF verification also failed: "
                    f"{shutdown_error}"
                ) from error

            raise

    # ==================================================
    # READ CONFIGURATION
    # ==================================================

    def read_configuration(self):

        self._require_connection()

        commands = {
            "output_status": "OUTP?",
            "output_mode": "OUTP:COUP?",
            "voltage_range_V": "VOLT:RANG?",
            "output_voltage_V": "VOLT?",
            "frequency_Hz": "FREQ?"
        }

        raw = {}

        for key, command in commands.items():
            raw[key] = self._query(command)

        try:

            return {
                "output_status": self._parse_output_status(
                    raw["output_status"]
                ),
                "output_mode": raw["output_mode"].strip(),
                "voltage_range_V": float(
                    raw["voltage_range_V"]
                ),
                "output_voltage_V": float(
                    raw["output_voltage_V"]
                ),
                "frequency_Hz": float(
                    raw["frequency_Hz"]
                )
            }

        except (ValueError, TypeError) as error:

            raise RuntimeError(
                f"Invalid PCR500M configuration response: {raw}"
            ) from error

    # ==================================================
    # OUTPUT CONTROL
    # ==================================================

    def output_on(
        self,
        safety_approved=False,
        expected_configuration=None,
    ):

        self._require_connection()

        if safety_approved is not True:

            raise PermissionError(
                "PCR500M output activation requires explicit "
                "safety approval."
            )

        try:
            self.output_off_verified = False

            # Verify actual configuration before activation.
            actual = self.read_configuration()

            if actual["output_status"] != "OFF":
                raise RuntimeError(
                    "PCR500M output must be OFF before activation."
                )

            expected_values = expected_configuration or {
                "voltage_range_V": 270.0,
                "output_voltage_V": 230.0,
                "frequency_Hz": 50.0,
            }
            if not isinstance(expected_values, dict):
                raise ValueError(
                    "Expected PCR500M configuration must be an object."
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
                    "Expected PCR500M settings must be numeric."
                )

            try:
                expected = {
                    "output_mode": "AC",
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
                    "Expected PCR500M voltage range, output voltage, "
                    "and frequency are required."
                ) from error
            if not all(
                math.isfinite(value)
                for value in (
                    expected["voltage_range_V"],
                    expected["output_voltage_V"],
                    expected["frequency_Hz"],
                )
            ):
                raise ValueError(
                    "Expected PCR500M configuration values must be finite."
                )

            if expected["voltage_range_V"] != 270:
                raise ValueError(
                    "PCR500M output activation requires the verified "
                    "270 V range."
                )
            if not 0 < expected["output_voltage_V"] <= 275:
                raise ValueError(
                    "PCR500M output voltage must be greater than 0 "
                    "and not exceed 275 V."
                )
            if not 40 <= expected["frequency_Hz"] <= 500:
                raise ValueError(
                    "PCR500M frequency must be between 40 and 500 Hz."
                )

            if actual["output_mode"].upper() != "AC":
                raise RuntimeError(
                    "PCR500M output mode is not AC."
                )

            for key, target in expected.items():

                if key == "output_mode":
                    continue

                if abs(float(actual[key]) - target) >= 0.01:
                    raise RuntimeError(
                        f"PCR500M {key} mismatch. "
                        f"Expected {target}, got {actual[key]}."
                    )

            self._write("OUTP ON")

            status = self._parse_output_status(
                self._query("OUTP?")
            )

            if status != "ON":
                raise RuntimeError(
                    "PCR500M output ON could not be verified."
                )

            return {
                "output_status": status,
                "judgment": "PASS"
            }

        except Exception as error:

            try:
                self.output_off()

            except Exception as shutdown_error:

                raise RuntimeError(
                    f"PCR500M output activation failed: {error}. "
                    f"Output OFF also failed: {shutdown_error}"
                ) from error

            raise

    def output_off(self):

        self._require_connection()

        # Previous verification must not be reused
        # until a new OFF response is received.
        self.output_off_verified = False

        self._write("OUTP OFF")

        status = self._parse_output_status(
            self._query("OUTP?")
        )

        if status != "OFF":

            raise RuntimeError(
                "PCR500M output OFF could not be verified."
            )

        self.output_off_verified = True

        return True

    # ==================================================
    # SCPI HELPERS
    # ==================================================

    def _write(self, command):

        self._require_connection()
        self.instrument.write(command)

    def _query(self, command):

        self._require_connection()

        return self.instrument.query(
            command
        ).strip()

    @staticmethod
    def _parse_output_status(response):

        value = response.strip().upper()

        if value in ("1", "1.0", "ON"):
            return "ON"

        if value in ("0", "0.0", "OFF"):
            return "OFF"

        raise ValueError(
            f"Unknown PCR500M output status: {response}"
        )

    def _require_connection(self):

        if not self.connected or self.instrument is None:

            raise RuntimeError(
                "Kikusui PCR500M is not connected."
            )

    # ==================================================
    # UNSUPPORTED TEST OPERATIONS
    # ==================================================

    def execute_test(self, function, parameters):

        raise NotImplementedError(
            "PCR500M is an AC power source, "
            "not a safety test instrument."
        )

    def read_measurements(self, parameters):

        raise NotImplementedError(
            "PCR500M measurement catalog has not been implemented."
        )
