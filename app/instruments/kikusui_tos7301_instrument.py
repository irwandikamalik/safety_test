import csv
import io
import math
import time

from app.instruments.visa_base import BaseVisaInstrument


class KikusuiTOS7301Instrument(BaseVisaInstrument):

    instrument_label = "Kikusui TOS7301"

    TEST_STATUS_PASS = 1
    TEST_STATUS_L_FAIL = 2
    TEST_STATUS_U_FAIL = 4
    TEST_STATUS_SCD_DV = 8
    TEST_STATUS_RISE = 16
    TEST_STATUS_TESTING = 32
    TEST_STATUS_DISCHARGE = 128
    TEST_STATUS_IDLE = 512
    TEST_STATUS_STOP = 1024
    TEST_STATUS_PROTECT = 2048
    TEST_STATUS_CONTACT_LOW = 4096
    TEST_STATUS_CONTACT_HIGH = 8192
    TEST_STATUS_CONTACT_CHECK = 16384

    ACTIVE_TEST_MASK = (
        TEST_STATUS_RISE
        | TEST_STATUS_TESTING
        | TEST_STATUS_DISCHARGE
    )
    JUDGMENT_MASK = (
        TEST_STATUS_PASS
        | TEST_STATUS_L_FAIL
        | TEST_STATUS_U_FAIL
        | TEST_STATUS_SCD_DV
        | TEST_STATUS_STOP
        | TEST_STATUS_PROTECT
        | TEST_STATUS_CONTACT_LOW
        | TEST_STATUS_CONTACT_HIGH
        | TEST_STATUS_CONTACT_CHECK
    )

    def __init__(self, configuration):
        super().__init__(configuration)
        self.last_test_result = None

    def connect(self):
        if self.connected:
            return True

        try:
            self._open_visa_resource(
                default_timeout=10000,
                default_read_termination="\n",
                default_write_termination="\n",
                missing_resource_message=(
                    "Kikusui TOS7301 VISA resource is not configured."
                ),
                mark_connected_early=True,
            )
            self.identify()
            return True
        except Exception:
            self._close_visa_resources()
            raise

    def disconnect(self):
        try:
            if self.connected and self.instrument is not None:
                test_status = int(self._query("STAT:OPER:TEST:COND?"))
                operation_status = int(self._query("STAT:OPER:COND?"))
                if (
                    test_status & self.ACTIVE_TEST_MASK
                    or operation_status & 512
                ):
                    self._abort_test()
        finally:
            self._close_visa_resources()

    def identify(self):
        self._require_connection()
        command = self.command_config.get("identify", "*IDN?")
        return self._query(command)

    @staticmethod
    def _format_number(value, parameter_name):
        if isinstance(value, bool):
            raise ValueError(f"Invalid parameter: {parameter_name}")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid parameter: {parameter_name}"
            ) from exc
        if not math.isfinite(number) or number < 0:
            raise ValueError(
                f"{parameter_name} must be a finite, non-negative number."
            )
        return f"{number:g}"

    def _configure_ir(self, parameters):
        test_voltage = self._format_number(
            parameters["test_voltage_V"], "test_voltage_V"
        )
        limit_voltage = self._format_number(
            parameters["limit_voltage_V"], "limit_voltage_V"
        )
        upper = self._format_number(parameters["upper"], "upper")
        test_time = self._format_number(
            parameters["test_time_s"], "test_time_s"
        )
        rise_time = self._format_number(
            parameters["rise_time_s"], "rise_time_s"
        )

        if float(test_voltage) <= 0 or float(limit_voltage) <= 0:
            raise ValueError("IR test and voltage-limit values must be positive.")
        if float(test_voltage) > float(limit_voltage):
            raise ValueError("Test voltage exceeds the configured voltage limit.")
        if float(upper) <= 0:
            raise ValueError("Upper resistance limit must be positive.")
        if float(test_time) <= 0:
            raise ValueError("Test time must be positive.")

        lower = parameters.get("lower")
        if lower is not None:
            lower = self._format_number(lower, "lower")
            if float(lower) > float(upper):
                raise ValueError("Lower resistance limit cannot exceed upper limit.")

        judgment_delay = self._format_number(
            parameters.get("judgment_delay_s", 0),
            "judgment_delay_s",
        )

        self._write("FUNC IR")
        self._write(f"IR:VOLT {test_voltage}")
        self._write(f"IR:VOLT:PROT {limit_voltage}")
        self._write(f"IR:VOLT:SWE:TIM {rise_time}")
        self._write("IR:VOLT:SWE:TIM:STAT ON")
        self._write(f"IR:VOLT:TIM {test_time}")
        self._write("IR:VOLT:TIM:STAT ON")
        self._write(f"SENS:IR:JUDG {upper}OHM")
        self._write("SENS:IR:JUDG:STAT ON")

        if lower is None:
            self._write("SENS:IR:JUDG:LOW:STAT OFF")
        else:
            self._write(f"SENS:IR:JUDG:LOW {lower}OHM")
            self._write("SENS:IR:JUDG:LOW:STAT ON")

        self._write(f"SENS:IR:JUDG:DEL {judgment_delay}")

    def execute_test(self, function, parameters):
        self._require_connection()
        if not isinstance(parameters, dict):
            raise ValueError("Test parameters must be a dictionary.")

        function = str(function).strip().lower()
        if function != "ir":
            raise ValueError(
                f"Unsupported TOS7301 test function: {function}"
            )

        try:
            self._write("*CLS")
            self._write("SYST:COMM:RLST REM")
            self._configure_ir(parameters)
            self._write("RES:FORM FUNC,VOLT,CURR,RES,ETIM,JUDG")
            self._write("TRIG:TEST:SOUR IMM")
            self._raise_scpi_errors()
            self._write("INIT:TEST")

            status = self._wait_for_test_complete(parameters)
            raw_result = self._query("RES?")
            result = self._parse_test_result(raw_result)
            result.update({
                "function": "ir",
                "status_register": status,
                "raw": raw_result,
                "simulation": False,
            })
            self.last_test_result = result
            return result
        except Exception as error:
            try:
                self._abort_test()
            except Exception as abort_error:
                raise RuntimeError(
                    f"TOS7301 test failed: {error}. "
                    "Abort verification also failed: "
                    f"{abort_error}"
                ) from error
            raise

    def _raise_scpi_errors(self):
        errors = []
        for _ in range(10):
            response = self._query("SYST:ERR?")
            error_code = response.split(",", 1)[0].strip()
            try:
                error_code = int(error_code)
            except ValueError as exc:
                raise RuntimeError(
                    f"Unexpected TOS7301 SCPI error response: {response}"
                ) from exc

            if error_code == 0:
                break
            errors.append(response)
        else:
            raise RuntimeError(
                "TOS7301 SCPI error queue did not clear: "
                + "; ".join(errors)
            )

        if errors:
            raise RuntimeError(
                "TOS7301 rejected the IR configuration: "
                + "; ".join(errors)
            )

    def _wait_for_test_complete(self, parameters):
        test_time = float(parameters["test_time_s"])
        rise_time = float(parameters.get("rise_time_s", 0))
        timeout = test_time + rise_time + 30.0
        start_time = time.monotonic()
        saw_active_state = False

        while True:
            self._require_connection()
            status = int(self._query("STAT:OPER:TEST:COND?"))
            active = bool(status & self.ACTIVE_TEST_MASK)
            if active:
                saw_active_state = True

            if (
                not active
                and status & self.JUDGMENT_MASK
            ):
                return status

            elapsed = time.monotonic() - start_time
            if not saw_active_state and elapsed >= 5.0:
                errors = self._read_scpi_errors()
                detail = (
                    " SCPI errors: " + "; ".join(errors)
                    if errors
                    else " No SCPI errors were reported; verify the "
                    "instrument's trigger/interlock state."
                )
                raise RuntimeError(
                    "TOS7301 remained idle after INIT:TEST. "
                    f"Last status register: {status}.{detail}"
                )

            if elapsed > timeout:
                raise TimeoutError(
                    "TOS7301 test did not complete within "
                    f"{timeout:.1f} seconds. "
                    f"Last status register: {status}"
                )
            time.sleep(0.05)

    def _read_scpi_errors(self):
        errors = []
        for _ in range(10):
            response = self._query("SYST:ERR?")
            code = response.split(",", 1)[0].strip()
            try:
                code = int(code)
            except ValueError as exc:
                raise RuntimeError(
                    f"Unexpected TOS7301 SCPI error response: {response}"
                ) from exc

            if code == 0:
                return errors
            errors.append(response)

        raise RuntimeError(
            "TOS7301 SCPI error queue did not clear: "
            + "; ".join(errors)
        )

    def _abort_test(self):
        self._require_connection()
        self._write("ABOR:TEST")

        timeout = 15.0
        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout:
            operation_status = int(self._query("STAT:OPER:COND?"))
            if not operation_status & 512:
                return True
            time.sleep(0.1)

        raise RuntimeError(
            "TOS7301 abort was sent, but HVON OFF could not be verified. "
            "Keep the VISA connection open and inspect the instrument."
        )

    def _parse_test_result(self, raw_result):
        try:
            fields = next(csv.reader(
                io.StringIO(raw_result),
                skipinitialspace=True,
            ))
        except (csv.Error, StopIteration) as exc:
            raise ValueError(
                f"Cannot parse TOS7301 result: {raw_result}"
            ) from exc

        if len(fields) != 6:
            raise ValueError(
                "Unexpected TOS7301 result format. "
                f"Expected 6 fields, received {len(fields)}: {raw_result}"
            )

        function = fields[0].strip().strip('"').upper()
        voltage = self._parse_optional_float(fields[1])
        current = self._parse_optional_float(fields[2])
        resistance = self._parse_optional_float(fields[3])
        test_time = self._parse_optional_float(fields[4])
        judgment = fields[5].strip().strip('"').upper()

        if not self._is_known_judgment(judgment):
            raise ValueError(f"Unknown TOS7301 judgment: {judgment}")

        return {
            "instrument": self.configuration.get(
                "name", "Kikusui TOS7301"
            ),
            "instrument_function": function,
            "voltage_V": voltage,
            "current_A": current,
            "resistance_ohm": resistance,
            "test_time_s": test_time,
            "judgment": judgment,
            "result": "PASS" if judgment == "PASS" else "FAIL",
        }

    @staticmethod
    def _is_known_judgment(judgment):
        if judgment in ("PASS", "ABORT", "CHECK"):
            return True
        if judgment.startswith("CONTACT-"):
            return True
        return any(
            judgment == prefix or judgment.startswith(f"{prefix}(")
            for prefix in ("U-FAIL", "L-FAIL", "PROTECT")
        )

    @staticmethod
    def _parse_optional_float(value):
        value = value.strip().strip('"')
        if not value:
            return None
        try:
            return float(value)
        except ValueError as exc:
            raise ValueError(
                f"Invalid numeric TOS7301 result field: {value}"
            ) from exc

    def read_measurements(self, parameters=None):
        self._require_connection()
        if parameters is None:
            parameters = {}
        if not isinstance(parameters, dict):
            raise ValueError("Measurement parameters must be a dictionary.")

        raw_response = self._query("MEAS?")
        try:
            fields = next(csv.reader(
                io.StringIO(raw_response),
                skipinitialspace=True,
            ))
        except (csv.Error, StopIteration) as exc:
            raise ValueError(
                f"Cannot parse TOS7301 measurement response: {raw_response}"
            ) from exc

        if len(fields) != 4:
            raise ValueError(
                "Unexpected TOS7301 measurement response. "
                f"Expected 4 values, received {len(fields)}: {raw_response}"
            )

        values = {
            "current": {"value": self._parse_optional_float(fields[0]), "unit": "A"},
            "voltage": {"value": self._parse_optional_float(fields[1]), "unit": "V"},
            "resistance": {
                "value": self._parse_optional_float(fields[2]),
                "unit": "ohm",
            },
            "test_time": {
                "value": self._parse_optional_float(fields[3]),
                "unit": "s",
            },
        }
        requested = parameters.get("measurements", list(values))
        if not isinstance(requested, list):
            raise ValueError("measurements must be a list.")

        results = {}
        for measurement_id in requested:
            if measurement_id not in values:
                raise ValueError(
                    f"Unsupported TOS7301 measurement: {measurement_id}"
                )
            results[measurement_id] = {
                **values[measurement_id],
                "raw": raw_response,
            }

        return {
            "instrument": self.configuration.get(
                "name", "Kikusui TOS7301"
            ),
            "measurements": results,
            "simulation": False,
            "raw": raw_response,
        }
