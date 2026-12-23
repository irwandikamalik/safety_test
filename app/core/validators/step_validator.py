"""Step parameter schema and rule validation."""

import math
import re

from app.core.validators.schemas import (
    IDENTIFIER_PATTERN,
    STEP_SCHEMAS,
    SUPPORTED_DATA_SOURCES,
    VALIDATION_OPERATORS,
    expected_type_name,
    matches_expected_type,
)
from app.core.instrument_profiles import (
    AC_SUPPLY_FIELDS,
    AC_VOLT_TEST_FIELDS,
    JUDGMENT_TYPES,
    TEST_FUNCTION_SCHEMAS,
)


def validate_step_parameters(
    step_type: str,
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    schema = STEP_SCHEMAS.get(step_type)
    if schema is None:
        return

    for key, expected_type in schema["required"].items():
        if key not in parameters:
            errors.append(f"{prefix}: parameter '{key}' is required.")
            continue
        _validate_parameter_type(
            parameters[key], expected_type, f"{prefix}: parameter '{key}'", errors
        )

    for key, expected_type in schema["optional"].items():
        if key not in parameters:
            continue
        _validate_parameter_type(
            parameters[key], expected_type, f"{prefix}: parameter '{key}'", errors
        )

    validate_step_specific_rules(step_type, parameters, prefix, errors)


def _validate_parameter_type(value, expected_type, label: str, errors: list) -> None:
    if not matches_expected_type(value, expected_type):
        errors.append(f"{label} must be {expected_type_name(expected_type)}.")


def validate_string_list(
    values,
    label: str,
    errors: list,
    *,
    require_non_empty: bool = False,
    unique: bool = False,
) -> None:
    if not isinstance(values, list):
        errors.append(f"{label} must be a list.")
        return
    if require_non_empty and not values:
        errors.append(f"{label} cannot be empty.")

    for value in values:
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{label} must contain non-empty strings.")
            break

    if (
        unique
        and all(isinstance(value, str) for value in values)
        and len(values) != len(set(values))
    ):
        errors.append(f"{label} must not contain duplicates.")


def validate_step_specific_rules(
    step_type: str,
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    if step_type in (
        "instrument_test",
        "instrument_measurement",
        "ac_volt_confirmation",
        "pcr500m_power_supply",
        "pcr500m_power_supply_off",
    ):
        save_fields = parameters.get("save_fields")
        if save_fields is not None:
            validate_string_list(
                save_fields,
                f"{prefix}: save_fields",
                errors,
                unique=True,
            )

    if step_type in ("validate_serial", "validate_barcode"):
        _validate_pattern_step(parameters, prefix, errors)
    elif step_type == "instrument_test":
        _validate_instrument_test_step(parameters, prefix, errors)
    elif step_type == "instrument_measurement":
        _validate_measurement_step(parameters, prefix, errors)
    elif step_type == "ac_volt_confirmation":
        _validate_ac_volt_step(parameters, prefix, errors)
    elif step_type == "pcr500m_power_supply":
        _validate_pcr500m_power_supply_step(
            parameters, prefix, errors
        )
    elif step_type == "load_data":
        _validate_load_data_step(parameters, prefix, errors)
    elif step_type == "validation_data":
        _validate_validation_data_step(parameters, prefix, errors)
    elif step_type == "save_result":
        source = parameters.get("source", "result")
        if not isinstance(source, str) or not source.strip():
            errors.append(f"{prefix}: source must be a non-empty string.")
    elif step_type == "save_to_csv":
        source = parameters.get("source", "result")
        if not isinstance(source, str) or not source.strip():
            errors.append(f"{prefix}: source must be a non-empty string.")

        file_path = parameters.get(
            "file",
            "data/test_results_export.csv"
        )
        if not isinstance(file_path, str) or not file_path.strip():
            errors.append(f"{prefix}: file must be a non-empty string.")
        elif not file_path.lower().endswith(".csv"):
            errors.append(f"{prefix}: file must have a .csv extension.")
def _validate_instrument_test_step(
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    function = parameters.get("function")
    test_parameters = parameters.get("test_parameters")
    if not isinstance(test_parameters, dict) or not test_parameters:
        errors.append(f"{prefix}: test_parameters cannot be empty.")
        return

    schema = TEST_FUNCTION_SCHEMAS.get(function)
    if schema is None:
        errors.append(f"{prefix}: unsupported instrument test function '{function}'.")
        return

    _validate_profile_values(
        test_parameters,
        schema["required"],
        schema["optional"],
        f"{prefix}: test_parameters",
        errors,
    )

    if function in ("ecac", "ecdc"):
        judge_type = test_parameters.get("judge_type")
        if judge_type not in JUDGMENT_TYPES:
            errors.append(
                f"{prefix}: judge_type must be one of "
                f"{', '.join(JUDGMENT_TYPES)}."
            )

    if function == "ir":
        positive_fields = (
            "test_voltage_V",
            "limit_voltage_V",
            "upper",
            "test_time_s",
        )
        non_negative_fields = (
            "rise_time_s",
            "lower",
            "judgment_delay_s",
        )
        for field in positive_fields + non_negative_fields:
            value = test_parameters.get(field)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            if not math.isfinite(value):
                errors.append(f"{prefix}: {field} must be finite.")
            elif field in positive_fields and value <= 0:
                errors.append(f"{prefix}: {field} must be positive.")
            elif field in non_negative_fields and value < 0:
                errors.append(f"{prefix}: {field} cannot be negative.")

        test_voltage = test_parameters.get("test_voltage_V")
        voltage_limit = test_parameters.get("limit_voltage_V")
        if (
            isinstance(test_voltage, (int, float))
            and not isinstance(test_voltage, bool)
            and math.isfinite(test_voltage)
            and isinstance(voltage_limit, (int, float))
            and not isinstance(voltage_limit, bool)
            and math.isfinite(voltage_limit)
            and test_voltage > voltage_limit
        ):
            errors.append(
                f"{prefix}: test_voltage_V cannot exceed limit_voltage_V."
            )

    lower = test_parameters.get("lower")
    upper = test_parameters.get("upper")
    if (
        isinstance(lower, (int, float))
        and not isinstance(lower, bool)
        and isinstance(upper, (int, float))
        and not isinstance(upper, bool)
        and lower > upper
    ):
        errors.append(f"{prefix}: lower cannot exceed upper.")


def _validate_ac_volt_step(
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    validate_string_list(
        parameters.get("measurements"),
        f"{prefix}: measurements",
        errors,
        require_non_empty=True,
        unique=True,
    )

    test_parameters = parameters.get("test_parameters")
    if not isinstance(test_parameters, dict):
        return
    if not test_parameters:
        errors.append(f"{prefix}: test_parameters cannot be empty.")
        return

    power_supply = test_parameters.get("power_supply")
    if not isinstance(power_supply, dict) or not power_supply:
        errors.append(
            f"{prefix}: test_parameters.power_supply must be a non-empty object."
        )
    else:
        _validate_profile_values(
            power_supply,
            AC_SUPPLY_FIELDS,
            {},
            f"{prefix}: test_parameters.power_supply",
            errors,
        )

    _validate_profile_values(
        test_parameters,
        AC_VOLT_TEST_FIELDS,
        {},
        f"{prefix}: test_parameters",
        errors,
    )

    lower = test_parameters.get("lower")
    upper = test_parameters.get("upper")
    if (
        _is_number(lower)
        and _is_number(upper)
        and lower > upper
    ):
        errors.append(f"{prefix}: lower cannot exceed upper.")

    _validate_measurement_element(parameters, prefix, errors)


def _validate_pcr500m_power_supply_step(
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    test_parameters = parameters.get("test_parameters")
    if not isinstance(test_parameters, dict) or not test_parameters:
        errors.append(f"{prefix}: test_parameters cannot be empty.")
        return

    supply_parameters = test_parameters.get("power_supply")
    if not isinstance(supply_parameters, dict) or not supply_parameters:
        errors.append(
            f"{prefix}: test_parameters.power_supply "
            "must be a non-empty object."
        )
        return

    _validate_profile_values(
        supply_parameters,
        AC_SUPPLY_FIELDS,
        {},
        f"{prefix}: test_parameters.power_supply",
        errors,
    )

    voltage_range = supply_parameters.get("voltage_range_V")
    output_voltage = supply_parameters.get("output_voltage_V")
    frequency = supply_parameters.get("frequency_Hz")

    if _is_number(voltage_range) and voltage_range != 270:
        errors.append(
            f"{prefix}: PCR500M supports the verified 270 V range only."
        )
    if _is_number(output_voltage) and output_voltage > 275:
        errors.append(
            f"{prefix}: PCR500M output_voltage_V cannot exceed 275 V."
        )
    if _is_number(frequency) and not 40 <= frequency <= 500:
        errors.append(
            f"{prefix}: PCR500M frequency_Hz must be between 40 and 500 Hz."
        )


def _validate_pattern_step(parameters: dict, prefix: str, errors: list) -> None:
    minimum = parameters.get("min_length")
    maximum = parameters.get("max_length")
    pattern = parameters.get("pattern")

    is_min_int = isinstance(minimum, int) and not isinstance(minimum, bool)
    is_max_int = isinstance(maximum, int) and not isinstance(maximum, bool)

    if is_min_int and minimum < 0:
        errors.append(f"{prefix}: min_length cannot be negative.")
    if is_max_int and maximum < 0:
        errors.append(f"{prefix}: max_length cannot be negative.")
    if is_min_int and is_max_int and minimum > maximum:
        errors.append(f"{prefix}: min_length cannot exceed max_length.")

    if isinstance(pattern, str):
        try:
            re.compile(pattern)
        except re.error as error:
            errors.append(f"{prefix}: invalid regular expression: {error}.")


def _validate_measurement_step(parameters: dict, prefix: str, errors: list) -> None:
    for key, default in (("duration_s", 10), ("sample_interval_s", 1)):
        value = parameters.get(key, default)
        if not _is_number(value) or value <= 0:
            errors.append(f"{prefix}: {key} must be greater than zero.")

    measurements = parameters.get("measurements")
    validate_string_list(
        measurements,
        f"{prefix}: measurements",
        errors,
        require_non_empty=True,
        unique=True,
    )
    _validate_measurement_element(parameters, prefix, errors)


def _validate_profile_values(
    values: dict,
    required: dict,
    optional: dict,
    prefix: str,
    errors: list,
) -> None:
    for key, definition in required.items():
        if key not in values:
            errors.append(f"{prefix}.{key} is required.")
            continue
        _validate_profile_value(key, values[key], definition[1], prefix, errors)

    for key, definition in optional.items():
        if key in values:
            _validate_profile_value(key, values[key], definition[1], prefix, errors)


def _validate_profile_value(
    key: str,
    value,
    expected_type,
    prefix: str,
    errors: list,
) -> None:
    if expected_type is float:
        if not _is_number(value):
            errors.append(f"{prefix}.{key} must be a number.")
            return
        if key == "lower" and value < 0:
            errors.append(f"{prefix}.{key} cannot be negative.")
        elif key not in ("lower", "simulation_current_mA") and value <= 0:
            errors.append(f"{prefix}.{key} must be greater than zero.")
        elif key == "simulation_current_mA" and value < 0:
            errors.append(f"{prefix}.{key} cannot be negative.")
        return

    if not isinstance(value, expected_type):
        errors.append(
            f"{prefix}.{key} must be {expected_type.__name__}."
        )


def _is_number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_measurement_element(
    parameters: dict,
    prefix: str,
    errors: list,
) -> None:
    element = parameters.get("element")
    if element is not None and (
        isinstance(element, bool)
        or not isinstance(element, int)
        or element < 1
    ):
        errors.append(f"{prefix}: element must be a positive integer.")


def _validate_load_data_step(parameters: dict, prefix: str, errors: list) -> None:
    source = parameters.get("source")
    if not isinstance(source, str) or source not in SUPPORTED_DATA_SOURCES:
        errors.append(f"{prefix}: unsupported data source '{source}'.")

    if source in ("csv", "txt", "json"):
        file_path = parameters.get("file")
        if not isinstance(file_path, str) or not file_path.strip():
            errors.append(f"{prefix}: file is required for {source}.")

    if source == "sqlite":
        for key in ("database", "table"):
            value = parameters.get(key)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{prefix}: {key} is required for sqlite.")
        table = parameters.get("table")
        if isinstance(table, str) and not IDENTIFIER_PATTERN.fullmatch(table):
            errors.append(f"{prefix}: invalid SQLite table identifier.")

    delimiter = parameters.get("delimiter")
    if delimiter is not None and (not isinstance(delimiter, str) or len(delimiter) != 1):
        errors.append(f"{prefix}: delimiter must contain exactly one character.")

    has_header = parameters.get("has_header", True)
    if not isinstance(has_header, bool):
        errors.append(f"{prefix}: has_header must be boolean.")
    elif has_header is False:
        validate_string_list(
            parameters.get("fieldnames"),
            f"{prefix}: fieldnames",
            errors,
            require_non_empty=True,
            unique=True,
        )

    columns = parameters.get("columns")
    if columns is not None:
        validate_string_list(
            columns, f"{prefix}: columns", errors, require_non_empty=True, unique=True
        )


def _validate_validation_data_step(parameters: dict, prefix: str, errors: list) -> None:
    mode = parameters.get("condition_mode", "all")
    if mode not in ("all", "any"):
        errors.append(f"{prefix}: condition_mode must be 'all' or 'any'.")

    conditions = parameters.get("conditions")
    if conditions is None:
        return

    if not isinstance(conditions, list) or not conditions:
        errors.append(f"{prefix}: conditions must be a non-empty list.")
        return

    for index, condition in enumerate(conditions):
        condition_prefix = f"{prefix}: condition {index + 1}"
        if not isinstance(condition, dict):
            errors.append(f"{condition_prefix} must be an object.")
            continue

        reference_column = condition.get("reference_column")
        if not isinstance(reference_column, str) or not reference_column.strip():
            errors.append(f"{condition_prefix}: reference_column is required.")

        has_source = (
            isinstance(condition.get("source"), str) and bool(condition["source"].strip())
        )
        if not has_source and "value" not in condition:
            errors.append(f"{condition_prefix}: source or value is required.")

        operator = condition.get("operator", "equals")
        if not isinstance(operator, str) or operator not in VALIDATION_OPERATORS:
            errors.append(f"{condition_prefix}: unsupported operator '{operator}'.")
