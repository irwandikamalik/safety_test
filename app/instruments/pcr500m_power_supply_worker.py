import math
import threading

from PySide6.QtCore import QThread, Signal


class PCR500MPowerSupplyWorker(QThread):

    status_changed = Signal(str)
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        instrument_manager,
        power_supply_id,
        action,
        power_supply_parameters=None,
        parent=None,
    ):
        super().__init__(parent)
        self.instrument_manager = instrument_manager
        self.power_supply_id = power_supply_id
        self.action = action
        self.power_supply_parameters = dict(
            power_supply_parameters or {}
        )
        self.stop_event = threading.Event()
        self.power_supply_connected = False
        self.output_activated = action == "off"
        self.output_off_verified = False
        self.shutdown_attempted = False
        self.shutdown_success = False
        self.shutdown_error = None
        self.error_message = None
        self.verified_configuration = None

    def request_stop(self):
        self.stop_event.set()

    def run(self):
        try:
            if self.action not in ("on", "off"):
                raise ValueError(
                    f"Unsupported PCR500M power action: {self.action}"
                )

            if self.action == "on":
                self._turn_output_on()
            else:
                self._turn_output_off()

        except Exception as error:
            shutdown_error = None
            if not self.shutdown_attempted:
                shutdown_error = self._safe_shutdown()

            message = str(error)
            if shutdown_error:
                message += (
                    "\n\nSAFE SHUTDOWN FAILURE: "
                    + shutdown_error
                )

            self.error_message = message
            self.failed.emit(message)

    def _turn_output_on(self):
        expected = self._validated_configuration()

        self.status_changed.emit("Connecting PCR500M...")
        connection_result = self.instrument_manager.connect(
            self.power_supply_id
        )
        if connection_result is False:
            raise RuntimeError("PCR500M connection failed.")
        self.power_supply_connected = True
        self._identify_power_supply()

        if self.stop_event.is_set():
            raise RuntimeError("PCR500M power-on was cancelled.")

        self.status_changed.emit("Checking PCR500M output state...")
        actual = self.instrument_manager.read_instrument_configuration(
            self.power_supply_id
        )
        if not self._is_output_off(actual.get("output_status")):
            raise RuntimeError(
                "PCR500M output must be confirmed OFF before configuration."
            )

        if not self._configuration_matches(actual, expected):
            self.status_changed.emit(
                "Applying PCR500M output configuration..."
            )
            self.instrument_manager.configure_instrument(
                self.power_supply_id,
                expected,
            )
            actual = self.instrument_manager.read_instrument_configuration(
                self.power_supply_id
            )

        if (
            not self._is_output_off(actual.get("output_status"))
            or not self._configuration_matches(actual, expected)
        ):
            raise RuntimeError(
                "PCR500M configuration verification failed."
            )

        if self.stop_event.is_set():
            raise RuntimeError("PCR500M power-on was cancelled.")

        self.status_changed.emit("Activating PCR500M output...")
        self.output_activated = True
        self.instrument_manager.output_on(
            self.power_supply_id,
            safety_approved=True,
            expected_configuration=expected,
        )

        actual = self.instrument_manager.read_instrument_configuration(
            self.power_supply_id
        )
        if (
            not self._is_output_on(actual.get("output_status"))
            or not self._configuration_matches(
                actual,
                expected,
                expected_status="ON",
            )
        ):
            raise RuntimeError(
                "PCR500M output ON could not be verified."
            )

        if self.stop_event.is_set():
            raise RuntimeError("PCR500M power-on was cancelled.")

        self.completed.emit({
            "instrument": self.power_supply_id,
            **actual,
            "judgment": "PASS",
            "simulation": (
                self.instrument_manager.application_mode == "SIMULATION"
            ),
        })

    def _turn_output_off(self):
        self.status_changed.emit("Connecting PCR500M to turn output OFF...")
        connection_result = self.instrument_manager.connect(
            self.power_supply_id
        )
        if connection_result is False:
            raise RuntimeError("PCR500M connection failed.")
        self.power_supply_connected = True
        self._identify_power_supply()
        self._shutdown_instruments()

        actual = self.verified_configuration
        if not isinstance(actual, dict):
            raise RuntimeError(
                "PCR500M output OFF configuration was not captured."
            )
        self.completed.emit({
            "instrument": self.power_supply_id,
            **actual,
            "judgment": "PASS",
            "simulation": (
                self.instrument_manager.application_mode == "SIMULATION"
            ),
        })

    def _identify_power_supply(self):
        if self.instrument_manager.application_mode != "HARDWARE":
            return

        instrument = self.instrument_manager.get_instrument(
            self.power_supply_id
        )
        identify = getattr(instrument, "identify", None)
        if not callable(identify):
            raise RuntimeError(
                "PCR500M identity verification is not supported."
            )
        self.status_changed.emit("Verifying PCR500M identity...")
        identity = identify()
        if not isinstance(identity, str) or "PCR500M" not in identity.upper():
            raise RuntimeError(
                f"Unexpected power-supply identity: {identity}"
            )

    def _validated_configuration(self):
        values = self.power_supply_parameters
        if any(
            isinstance(values.get(key), bool)
            for key in (
                "voltage_range_V",
                "output_voltage_V",
                "frequency_Hz",
            )
        ):
            raise ValueError("PCR500M configuration values must be numeric.")
        try:
            voltage_range = float(values["voltage_range_V"])
            output_voltage = float(values["output_voltage_V"])
            frequency = float(values["frequency_Hz"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "PCR500M voltage range, output voltage, and frequency "
                "must be configured."
            ) from error

        if not all(
            math.isfinite(value)
            for value in (voltage_range, output_voltage, frequency)
        ):
            raise ValueError("PCR500M configuration values must be finite.")
        if voltage_range != 270:
            raise ValueError(
                "PCR500M currently supports the verified 270 V range only."
            )
        if not 0 < output_voltage <= 275:
            raise ValueError(
                "PCR500M output voltage must be greater than 0 "
                "and not exceed 275 V."
            )
        if not 40 <= frequency <= 500:
            raise ValueError(
                "PCR500M frequency must be between 40 and 500 Hz."
            )

        return {
            "voltage_range_V": voltage_range,
            "output_voltage_V": output_voltage,
            "frequency_Hz": frequency,
        }

    @staticmethod
    def _is_output_off(status):
        return str(status).strip().upper() in ("OFF", "0", "FALSE")

    @staticmethod
    def _is_output_on(status):
        return str(status).strip().upper() in ("ON", "1", "TRUE")

    @staticmethod
    def _configuration_matches(
        actual,
        expected,
        expected_status="OFF",
    ):
        if not isinstance(actual, dict):
            return False
        if str(actual.get("output_mode", "")).strip().upper() != "AC":
            return False
        status = actual.get("output_status")
        status_matches = (
            PCR500MPowerSupplyWorker._is_output_on(status)
            if expected_status == "ON"
            else PCR500MPowerSupplyWorker._is_output_off(status)
        )
        if not status_matches:
            return False

        try:
            return all(
                abs(float(actual.get(key)) - expected[key]) < 0.01
                for key in (
                    "voltage_range_V",
                    "output_voltage_V",
                    "frequency_Hz",
                )
            )
        except (TypeError, ValueError):
            return False

    def _shutdown_instruments(self):
        if self.shutdown_attempted:
            raise RuntimeError(
                "PCR500M shutdown was already attempted."
            )
        self.shutdown_attempted = True

        errors = []
        if self.power_supply_connected:
            try:
                self.status_changed.emit("Verifying PCR500M output OFF...")
                result = self.instrument_manager.output_off(
                    self.power_supply_id
                )
                if result is not True:
                    raise RuntimeError(
                        "PCR500M output OFF was not confirmed."
                    )

                actual = (
                    self.instrument_manager.read_instrument_configuration(
                        self.power_supply_id
                    )
                )
                if not self._is_output_off(actual.get("output_status")):
                    raise RuntimeError(
                        "PCR500M output status is not OFF."
                    )
                self.output_off_verified = True
                self.verified_configuration = actual
            except Exception as error:
                errors.append(f"PCR500M output OFF failed: {error}")

            if self.output_off_verified:
                try:
                    self.instrument_manager.disconnect(
                        self.power_supply_id
                    )
                    self.power_supply_connected = False
                except Exception as error:
                    errors.append(f"PCR500M disconnect failed: {error}")
        elif self.output_activated:
            errors.append(
                "PCR500M output OFF cannot be verified because "
                "the instrument is not connected."
            )

        self.shutdown_success = (
            self.output_off_verified and not errors
        )
        self.shutdown_error = " | ".join(errors) if errors else None
        if not self.shutdown_success and errors:
            raise RuntimeError(self.shutdown_error)

    def _safe_shutdown(self):
        try:
            self._shutdown_instruments()
            return None
        except Exception as error:
            return str(error)
