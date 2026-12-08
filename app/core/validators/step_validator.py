"""Step parameter schema and rule validation."""

import re

from app.core.validators.schemas import (
    IDENTIFIER_PATTERN,
    STEP_SCHEMAS,
    SUPPORTED_DATA_SOURCES,
    VALIDATION_OPERATORS,
    expected_type_name,
    matches_expected_type,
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
    if step_type in ("validate_serial", "validate_barcode"):
        _validate_pattern_step(parameters, prefix, errors)
    elif step_type == "instrument_measurement":
        _validate_measurement_step(parameters, prefix, errors)
    elif step_type == "load_data":
        _validate_load_data_step(parameters, prefix, errors)
    elif step_type == "validation_data":
        _validate_validation_data_step(parameters, prefix, errors)
    elif step_type == "save_result":
        source = parameters.get("source", "result")
        if not isinstance(source, str) or not source.strip():
            errors.append(f"{prefix}: source must be a non-empty string.")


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
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            errors.append(f"{prefix}: {key} must be greater than zero.")

    measurements = parameters.get("measurements")
    if measurements is not None:
        validate_string_list(
            measurements, f"{prefix}: measurements", errors, require_non_empty=True
        )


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
