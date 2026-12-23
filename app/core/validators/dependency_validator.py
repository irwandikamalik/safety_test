"""Data-flow dependency validation across enabled workflow steps."""

INITIAL_CONTEXT_PATHS = frozenset({
    "operator",
    "model_id",
    "model_name",
    "serial_number",
    "door_top",
    "door_bottom",
    "sequence_id",
    "application_mode",
    "approval",
    "measurements",
    "judgment",
})

VALIDATION_OUTPUT_FIELDS = (
    "valid",
    "reference",
    "condition_mode",
    "matched_index",
    "matched_record",
    "condition_results",
    "evaluated_records",
)


def validate_sequence_dependencies(steps: list, errors: list) -> None:
    """Validate that every enabled step reads only previously available paths."""
    available_paths = set(INITIAL_CONTEXT_PATHS)
    judgment_available = False

    def is_path_available(path) -> bool:
        if not isinstance(path, str) or not path.strip():
            return False
        return path.strip() in available_paths

    def register_output(path, prefix: str) -> None:
        if not isinstance(path, str) or not path.strip():
            errors.append(f"{prefix}: output path must be a non-empty string.")
            return
        available_paths.add(path.strip())

    for index, step in enumerate(steps):
        if not isinstance(step, dict) or step.get("enabled", True) is not True:
            continue

        step_type = step.get("type")
        parameters = step.get("parameters", {})
        if not isinstance(parameters, dict):
            continue

        prefix = f"Step {index + 1}"

        if step_type in ("validate_serial", "validate_barcode"):
            source = parameters.get("source")
            if isinstance(source, str) and source.strip() and not is_path_available(source):
                errors.append(
                    f"{prefix}: source '{source}' is not available. "
                    "Provide it through the initial context or an earlier workflow step."
                )

        elif step_type == "input":
            register_output(parameters.get("field"), prefix)

        elif step_type == "load_data":
            register_output(parameters.get("output"), prefix)

        elif step_type == "validation_data":
            _validate_validation_data_deps(
                parameters, prefix, is_path_available, register_output, available_paths, errors
            )

        elif step_type == "instrument_measurement":
            step_id = step.get("id")
            if step_id:
                register_output(f"measurements.{step_id}", prefix)

        elif step_type in (
            "pcr500m_power_supply",
            "pcr500m_power_supply_off",
        ):
            step_id = step.get("id")
            if step_id:
                register_output(f"measurements.{step_id}", prefix)

        elif step_type in ("instrument_test", "ac_volt_confirmation"):
            step_id = step.get("id")
            if step_id:
                register_output(f"measurements.{step_id}", prefix)
                register_output(f"test_judgments.{step_id}", prefix)
            judgment_available = True

        elif step_type == "build_result":
            _validate_build_result_deps(
                parameters, prefix, judgment_available, is_path_available, errors
            )
            register_output("result", prefix)

        elif step_type == "save_result":
            source = parameters.get("source", "result")
            if isinstance(source, str) and source.strip() and not is_path_available(source):
                errors.append(
                    f"{prefix}: result source '{source}' is not available. "
                    "A preceding step must produce it."
                )
        elif step_type == "save_to_csv":
            source = parameters.get("source", "result")
            if isinstance(source, str) and source.strip() and not is_path_available(source):
                errors.append(
                    f"{prefix}: result source '{source}' is not available. "
                    "A preceding step must produce it."
                )


def validate_power_supply_lifecycle(steps: list, errors: list) -> None:
    active_supply = None
    active_step_number = None
    result_finalization_started = False

    for index, step in enumerate(steps):
        if not isinstance(step, dict) or step.get("enabled", True) is not True:
            continue

        step_type = step.get("type")
        if (
            result_finalization_started
            and step_type in (
                "pcr500m_power_supply",
                "pcr500m_power_supply_off",
            )
        ):
            errors.append(
                f"Step {index + 1}: PCR500M power steps must occur before "
                "building or saving the final result."
            )

        if (
            active_supply is not None
            and step_type in ("build_result", "save_result", "save_to_csv")
        ):
            errors.append(
                f"Step {index + 1}: turn PCR500M '{active_supply}' OFF "
                "before building or saving the final result."
            )

        if step_type in ("build_result", "save_result", "save_to_csv"):
            result_finalization_started = True

        if step_type not in (
            "pcr500m_power_supply",
            "pcr500m_power_supply_off",
        ):
            continue

        parameters = step.get("parameters", {})
        if not isinstance(parameters, dict):
            continue
        power_supply = parameters.get("power_supply")
        prefix = f"Step {index + 1}"

        if step_type == "pcr500m_power_supply":
            if active_supply is not None:
                errors.append(
                    f"{prefix}: PCR500M '{active_supply}' is still ON "
                    f"from step {active_step_number}; turn it OFF first."
                )
            elif isinstance(power_supply, str) and power_supply.strip():
                active_supply = power_supply
                active_step_number = index + 1
            continue

        if active_supply is None:
            errors.append(
                f"{prefix}: PCR500M power-off has no preceding enabled "
                "power-on step."
            )
        elif power_supply != active_supply:
            errors.append(
                f"{prefix}: PCR500M power-off instrument must match "
                f"the active power-on instrument '{active_supply}'."
            )
        else:
            active_supply = None
            active_step_number = None

    if active_supply is not None:
        errors.append(
            f"PCR500M '{active_supply}' turned ON at step "
            f"{active_step_number} has no matching power-off step."
        )


def _validate_validation_data_deps(
    parameters, prefix, is_path_available, register_output, available_paths, errors
):
    reference = parameters.get("reference")
    if isinstance(reference, str) and reference.strip() and not is_path_available(reference):
        errors.append(
            f"{prefix}: reference '{reference}' is not available. "
            "Load or create it before this step."
        )

    conditions = parameters.get("conditions")
    if isinstance(conditions, list):
        for cond_index, condition in enumerate(conditions):
            if not isinstance(condition, dict):
                continue
            source = condition.get("source")
            if isinstance(source, str) and source.strip() and not is_path_available(source):
                errors.append(
                    f"{prefix}: condition {cond_index + 1} source '{source}' "
                    "is not available before this step."
                )
    elif conditions is None:
        source = parameters.get("source")
        if isinstance(source, str) and source.strip() and not is_path_available(source):
            errors.append(
                f"{prefix}: source '{source}' is not available before this step."
            )

    output = parameters.get("output", "validation.result")
    register_output(output, prefix)
    if isinstance(output, str) and output.strip():
        base = output.strip()
        for field in VALIDATION_OUTPUT_FIELDS:
            available_paths.add(f"{base}.{field}")


def _validate_build_result_deps(
    parameters, prefix, judgment_available, is_path_available, errors
):
    if not judgment_available:
        errors.append(
            f"{prefix}: build_result requires a preceding judgment-producing step, "
            "such as instrument_test or ac_volt_confirmation."
        )

    custom_fields = parameters.get("custom_fields", {})
    if not isinstance(custom_fields, dict):
        return

    for field_name, source_path in custom_fields.items():
        if not isinstance(field_name, str) or not field_name.strip():
            errors.append(
                f"{prefix}: custom field name must be a non-empty string."
            )
            continue
        if not isinstance(source_path, str) or not source_path.strip():
            errors.append(
                f"{prefix}: source path for custom field '{field_name}' must be a non-empty string."
            )
            continue
        if not is_path_available(source_path):
            errors.append(
                f"{prefix}: custom field '{field_name}' "
                f"references unavailable source '{source_path}'."
            )
