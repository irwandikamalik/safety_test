from copy import deepcopy
from datetime import datetime


_MEASUREMENT_METADATA_FIELDS = {
    "instrument",
    "instrument_function",
    "function",
    "simulation",
}
_NO_FIELD_VALUE = object()

INSTRUMENT_TEST_RESULT_FIELDS = {
    "ir": (
        "voltage_V",
        "current_A",
        "resistance_ohm",
        "test_time_s",
        "judgment",
        "result",
    ),
    "acw": (
        "voltage_V",
        "current_A",
        "resistance_ohm",
        "test_voltage_V",
        "limit_voltage_V",
        "frequency_Hz",
        "measured_current_mA",
        "upper_current_mA",
        "lower_current_mA",
        "test_time_s",
        "rise_time_s",
        "fall_time_s",
        "judgment",
        "result",
    ),
    "ecac": (
        "measured_resistance_mOhm",
        "lower_resistance_mOhm",
        "upper_resistance_mOhm",
        "measured_current_A",
        "lower_current_A",
        "upper_current_A",
        "test_current_A",
        "test_time_s",
        "rise_time_s",
        "fall_time_s",
        "judgment",
        "result",
    ),
    "ecdc": (
        "measured_resistance_mOhm",
        "lower_resistance_mOhm",
        "upper_resistance_mOhm",
        "measured_current_A",
        "lower_current_A",
        "upper_current_A",
        "test_current_A",
        "test_time_s",
        "rise_time_s",
        "fall_time_s",
        "judgment",
        "result",
    ),
}

STEP_RESULT_FIELDS = {
    "instrument_measurement": (
        "measurements",
        "samples",
        "sample_count",
        "duration_s",
        "sample_interval_s",
        "partial",
    ),
    "ac_volt_confirmation": (
        "measured_voltage_V",
        "average_voltage_V",
        "minimum_voltage_V",
        "maximum_voltage_V",
        "voltage_min_V",
        "voltage_max_V",
        "sample_count",
        "elapsed_s",
        "judgment",
        "final_sample",
        "evaluation_samples",
    ),
    "pcr500m_power_supply": (
        "action",
        "output_voltage_V",
        "frequency_Hz",
        "output_mode",
        "judgment",
        "output_off_verified",
    ),
    "pcr500m_power_supply_off": (
        "action",
        "output_voltage_V",
        "frequency_Hz",
        "output_mode",
        "judgment",
        "output_off_verified",
    ),
}


def format_result_timestamp(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Result timestamp must be a non-empty string.")

    value = value.strip()

    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            timestamp = datetime.strptime(value, "%Y/%m/%d %H:%M:%S")
        except ValueError as error:
            raise ValueError(
                f"Unsupported result timestamp format: {value}"
            ) from error

    return timestamp.strftime("%Y/%m/%d %H:%M:%S")


def build_result_export_row(result_record):
    system = result_record.get("system")
    operator = result_record.get("operator")
    product = result_record.get("product")
    result = result_record.get("result")

    if not all(isinstance(section, dict) for section in (
        system,
        operator,
        product,
        result,
    )):
        raise ValueError("Result record is missing required sections.")

    row = [
        format_result_timestamp(system.get("timestamp")),
        _format_value(system.get("model_name")),
        _format_value(operator.get("id")),
        _format_value(operator.get("name")),
        _format_value(product.get("serial_number")),
        _format_value(result.get("judgment")),
    ]

    inputs = result_record.get("inputs", {})
    if not isinstance(inputs, dict):
        raise ValueError("Result inputs must be a dictionary.")

    for input_id, input_data in inputs.items():
        if (
            isinstance(input_data, dict)
            and "field" in input_data
            and "value" in input_data
        ):
            field = input_data["field"]
            value = input_data["value"]
            label = f"{input_id}.{field}"
        else:
            label = input_id
            value = input_data

        _append_value(row, f"input.{label}", value)

    measurements = result_record.get("measurements", {})
    if not isinstance(measurements, dict):
        raise ValueError("Result measurements must be a dictionary.")

    test_judgments = result_record.get("test_judgments", {})
    if not isinstance(test_judgments, dict):
        raise ValueError("Test judgments must be a dictionary.")

    measurement_save_fields = result_record.get(
        "measurement_save_fields",
        {},
    )
    if not isinstance(measurement_save_fields, dict):
        raise ValueError("Measurement save fields must be a dictionary.")

    for step_id, measurement in measurements.items():
        selected_fields = measurement_save_fields.get(step_id)
        if selected_fields is not None:
            if (
                not isinstance(selected_fields, list)
                or not all(
                    isinstance(field, str) and field.strip()
                    for field in selected_fields
                )
            ):
                raise ValueError(
                    f"Saved fields for step '{step_id}' must be "
                    "a list of non-empty strings."
                )
            selected_fields = set(selected_fields)

        if isinstance(measurement, dict):
            for field, value in measurement.items():
                if (
                    field in _MEASUREMENT_METADATA_FIELDS
                    and selected_fields is None
                ):
                    continue
                for nested_field, nested_value in _iter_values(field, value):
                    if _is_selected(nested_field, selected_fields):
                        _append_value(
                            row,
                            f"{step_id}.{nested_field}",
                            nested_value,
                        )

            if (
                step_id in test_judgments
                and "judgment" not in measurement
                and _is_selected("judgment", selected_fields)
            ):
                row.append(
                    f"{step_id}.judgment="
                    f"{_format_value(test_judgments[step_id])}"
                )
        else:
            if _is_selected("result", selected_fields):
                _append_value(row, f"{step_id}.result", measurement)

    custom = result_record.get("custom", {})
    if not isinstance(custom, dict):
        raise ValueError("Result custom fields must be a dictionary.")

    for field, value in custom.items():
        _append_value(row, f"custom.{field}", value)

    return row


def filter_measurements_by_saved_fields(measurements, save_fields):
    if not isinstance(measurements, dict):
        raise ValueError("Result measurements must be a dictionary.")
    if not isinstance(save_fields, dict):
        raise ValueError("Measurement save fields must be a dictionary.")

    normalized_fields = {
        step_id: _normalize_field_selection(step_id, fields)
        for step_id, fields in save_fields.items()
    }

    filtered_measurements = {}
    for step_id, measurement in measurements.items():
        selected_fields = normalized_fields.get(step_id)
        if selected_fields is None:
            filtered_measurements[step_id] = deepcopy(measurement)
            continue

        if isinstance(measurement, dict):
            filtered_measurement = {}
            for field, value in measurement.items():
                filtered_value = _filter_value(
                    value,
                    field,
                    selected_fields,
                )
                if filtered_value is not _NO_FIELD_VALUE:
                    filtered_measurement[field] = filtered_value
            filtered_measurements[step_id] = filtered_measurement
        elif _is_selected("result", selected_fields):
            filtered_measurements[step_id] = deepcopy(measurement)
        else:
            filtered_measurements[step_id] = {}

    return filtered_measurements


def filter_test_judgments_by_saved_fields(test_judgments, save_fields):
    if not isinstance(test_judgments, dict):
        raise ValueError("Test judgments must be a dictionary.")
    if not isinstance(save_fields, dict):
        raise ValueError("Measurement save fields must be a dictionary.")

    normalized_fields = {
        step_id: _normalize_field_selection(step_id, fields)
        for step_id, fields in save_fields.items()
    }

    return {
        step_id: deepcopy(judgment)
        for step_id, judgment in test_judgments.items()
        if (
            normalized_fields.get(step_id) is None
            or _is_selected("judgment", normalized_fields[step_id])
        )
    }


def result_fields_for_step(step_type, parameters):
    if step_type == "instrument_test":
        function = parameters.get("function")
        return INSTRUMENT_TEST_RESULT_FIELDS.get(function, ())

    fields = STEP_RESULT_FIELDS.get(step_type, ())
    if step_type == "instrument_measurement":
        requested = parameters.get("measurements", [])
        if isinstance(requested, list):
            fields = (
                *fields,
                *(f"measurements.{field}" for field in requested),
            )

    return tuple(fields)


def _filter_value(value, path, selected_fields):
    if _is_selected(path, selected_fields):
        return deepcopy(value)

    if isinstance(value, dict):
        filtered = {}
        for field, nested_value in value.items():
            filtered_value = _filter_value(
                nested_value,
                f"{path}.{field}",
                selected_fields,
            )
            if filtered_value is not _NO_FIELD_VALUE:
                filtered[field] = filtered_value
        return filtered if filtered else _NO_FIELD_VALUE

    if isinstance(value, (list, tuple)):
        filtered = []
        found_value = False
        for index, nested_value in enumerate(value):
            filtered_value = _filter_value(
                nested_value,
                f"{path}[{index}]",
                selected_fields,
            )
            if filtered_value is _NO_FIELD_VALUE:
                filtered.append(None)
            else:
                found_value = True
                filtered.append(filtered_value)
        if found_value:
            return filtered

    return _NO_FIELD_VALUE


def _normalize_field_selection(step_id, fields):
    if fields is None:
        return None
    if (
        not isinstance(fields, list)
        or not all(
            isinstance(field, str) and field.strip()
            for field in fields
        )
    ):
        raise ValueError(
            f"Saved fields for step '{step_id}' must be "
            "a list of non-empty strings."
        )
    return set(fields)


def _iter_values(field, value):
    if isinstance(value, dict):
        for nested_field, nested_value in value.items():
            yield from _iter_values(
                f"{field}.{nested_field}",
                nested_value,
            )
        return

    if isinstance(value, (list, tuple)):
        for index, nested_value in enumerate(value):
            yield from _iter_values(
                f"{field}[{index}]",
                nested_value,
            )
        return

    yield field, value


def _is_selected(field, selected_fields):
    if selected_fields is None:
        return True

    return any(
        field == selected
        or field.startswith(f"{selected}.")
        or field.startswith(f"{selected}[")
        for selected in selected_fields
    )


def _append_value(row, label, value):
    if isinstance(value, dict):
        for field, nested_value in value.items():
            _append_value(row, f"{label}.{field}", nested_value)
        return

    if isinstance(value, (list, tuple)):
        for index, nested_value in enumerate(value):
            _append_value(row, f"{label}[{index}]", nested_value)
        return

    row.append(f"{label}={_format_value(value)}")


def _format_value(value):
    if value is None:
        return ""
    return str(value)
