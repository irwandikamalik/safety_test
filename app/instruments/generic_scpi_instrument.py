from app.instruments.visa_base import BaseVisaInstrument
from app.services.logging_service import LoggingService


class GenericSCPIInstrument(BaseVisaInstrument):

    instrument_label = "Instrument"

    def __init__(self, configuration):
        super().__init__(configuration)
        self._logger = LoggingService()

    def connect(self):
        if self.connected:
            return True

        try:
            self._open_visa_resource(
                default_timeout=5000,
                default_read_termination="\n",
                default_write_termination="\n",
                missing_resource_message="SCPI resource is not configured.",
                mark_connected_early=True,
            )
            self._apply_initialization()
            return True
        except Exception:
            try:
                self.disconnect()
            except Exception:
                pass
            raise

    def disconnect(self):
        self._close_visa_resources()


    def _apply_initialization(self):

        self._require_connection()

        initialization = self.configuration.get(
            "initialization", []
        )

        if not isinstance(initialization, list):
            raise ValueError(
                "Instrument initialization must be a list."
            )

        for item in initialization:

            if not isinstance(item, dict):
                raise ValueError(
                    "Invalid instrument initialization entry."
                )

            name = item.get("name", "unnamed")

            set_command = item.get("set_command")
            query_command = item.get("query_command")
            expected_response = item.get(
                "expected_response"
            )

            if not set_command or not query_command:
                raise ValueError(
                    f"Incomplete initialization configuration: {name}"
                )

            if not expected_response:
                raise ValueError(
                    f"Missing expected response: {name}"
                )

            self._logger.info(f"INSTRUMENT INITIALIZATION: {name}")

            self.instrument.write(set_command)

            actual_response = (
                self.instrument.query(query_command).strip()
            )

            actual_value = actual_response.split()[-1].upper()
            expected_value = str(
                expected_response
            ).strip().upper()

            if actual_value != expected_value:
                raise RuntimeError(
                    f"Instrument initialization failed: {name}. "
                    f"Expected={expected_value}, "
                    f"Actual={actual_response}"
                )

            self._logger.info(
                f"INITIALIZATION VERIFIED: {name} = {actual_value}"
            )


    def identify(self):

        self._require_connection()

        command = self.command_config.get(
            "identify", "*IDN?"
        )

        return self.instrument.query(command).strip()

    def execute_test(self, function, parameters):

        raise NotImplementedError(
            "Generic SCPI driver is a measurement driver. "
            "It does not implement safety test execution."
        )

    def read_measurements(self, parameters):

        self._require_connection()

        measurements = parameters.get(
            "measurements", []
        )

        if not isinstance(measurements, list):
            raise ValueError(
                "Measurements must be a list."
            )

        results = {}

        configure_template = (
            self.command_config.get(
                "configure_item",
                ":NUMERIC:NORMAL:ITEM{item} {function},{element}"
            )
        )

        read_template = (
            self.command_config.get(
                "read_item",
                ":NUMERIC:NORMAL:VALUE? {item}"
            )
        )

        element = int(parameters.get("element", 1))

        for item_number, measurement in enumerate(
            measurements, start=1
        ):

            if not isinstance(measurement, dict):
                raise ValueError(
                    "Invalid measurement definition."
                )

            measurement_id = measurement.get("id")
            function = measurement.get("function")
            unit = measurement.get("unit", "")

            if not measurement_id or not function:
                raise ValueError(
                    "Measurement ID and function are required."
                )

            configure_command = (
                configure_template.format(
                    item=item_number,
                    function=function,
                    element=element
                )
            )

            self.instrument.write(
                configure_command
            )

            read_command = read_template.format(
                item=item_number
            )

            raw_value = self.instrument.query(
                read_command
            ).strip()

            value = self._parse_value(raw_value)

            results[measurement_id] = {
                "value": value,
                "unit": unit,
                "raw": raw_value
            }

        return {
            "instrument": self.configuration.get(
                "name", "Generic SCPI Instrument"
            ),
            "measurements": results,
            "simulation": False
        }

    def _parse_value(self, raw_value):

        value = raw_value.strip()

        try:
            return float(value)

        except ValueError:
            pass

        # Some instruments may return multiple values.
        # For example: 220.5,0.0
        parts = value.split(",")

        if parts:
            try:
                return float(parts[0].strip())
            except ValueError:
                pass

        raise ValueError(
            f"Invalid numeric response from instrument: {raw_value}"
        )

