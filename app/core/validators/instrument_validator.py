"""Validation of instrument catalog, model instruments, and step references."""


def validate_instrument_configuration(
    model_instruments: dict,
    instrument_catalog: dict,
    application: dict,
    errors: list,
) -> None:
    model_mapping = model_instruments.get("instruments")
    catalog_mapping = instrument_catalog.get("instruments")

    if not isinstance(model_mapping, dict):
        errors.append("instruments.json: instruments must be an object.")
    if not isinstance(catalog_mapping, dict):
        errors.append("instrument_catalog.json: instruments must be an object.")

    if not isinstance(model_mapping, dict):
        return

    for instrument_id, configuration in model_mapping.items():
        if not isinstance(configuration, dict):
            errors.append(f"instruments.json: '{instrument_id}' must be an object.")
            continue
        if not isinstance(configuration.get("enabled"), bool):
            errors.append(f"instruments.json: '{instrument_id}' enabled must be boolean.")
        if not isinstance(configuration.get("overrides", {}), dict):
            errors.append(
                f"instruments.json: '{instrument_id}' overrides must be an object."
            )

    if not isinstance(catalog_mapping, dict):
        return

    is_hardware = application.get("application_mode") == "HARDWARE"
    for catalog_id, configuration in catalog_mapping.items():
        if not isinstance(configuration, dict):
            errors.append(
                f"instrument_catalog.json: '{catalog_id}' must be an object."
            )
            continue
        if is_hardware and configuration.get("driver") is None:
            errors.append(
                f"instrument_catalog.json: driver is required for HARDWARE instrument '{catalog_id}'."
            )


def validate_step_instruments(
    step_type: str,
    parameters: dict,
    model_instruments: dict,
    instrument_catalog: dict,
    prefix: str,
    errors: list,
) -> None:
    if step_type == "instrument_test":
        validate_instrument_reference(
            parameters.get("instrument"),
            "function",
            parameters.get("function"),
            model_instruments,
            instrument_catalog,
            prefix,
            errors,
        )
    elif step_type == "instrument_measurement":
        validate_instrument_reference(
            parameters.get("instrument"),
            "measurements",
            parameters.get("measurements"),
            model_instruments,
            instrument_catalog,
            prefix,
            errors,
        )
    elif step_type == "ac_volt_confirmation":
        validate_instrument_reference(
            parameters.get("power_supply"),
            "function",
            "ac_supply_configuration",
            model_instruments,
            instrument_catalog,
            prefix,
            errors,
        )
        validate_instrument_reference(
            parameters.get("power_meter"),
            "measurements",
            parameters.get("measurements"),
            model_instruments,
            instrument_catalog,
            prefix,
            errors,
        )


def validate_instrument_reference(
    instrument_id,
    capability_type: str,
    requested_capability,
    model_instruments: dict,
    instrument_catalog: dict,
    prefix: str,
    errors: list,
) -> None:
    model_mapping = model_instruments.get("instruments")
    catalog_mapping = instrument_catalog.get("instruments")

    if not isinstance(model_mapping, dict):
        errors.append("instruments.json: instruments must be an object.")
        return
    if not isinstance(catalog_mapping, dict):
        errors.append("instrument_catalog.json: instruments must be an object.")
        return

    if not isinstance(instrument_id, str) or not instrument_id.strip():
        errors.append(f"{prefix}: instrument reference is required.")
        return

    model_instrument = model_mapping.get(instrument_id)
    if not isinstance(model_instrument, dict):
        errors.append(
            f"{prefix}: instrument '{instrument_id}' is not mapped in model instruments.json."
        )
        return

    if model_instrument.get("enabled") is not True:
        errors.append(f"{prefix}: instrument '{instrument_id}' is disabled for this model.")
        return

    catalog_id = model_instrument.get("catalog_id")
    if not isinstance(catalog_id, str) or not catalog_id.strip():
        errors.append(f"{prefix}: catalog_id is missing for '{instrument_id}'.")
        return

    catalog_instrument = catalog_mapping.get(catalog_id)
    if not isinstance(catalog_instrument, dict):
        errors.append(
            f"{prefix}: catalog instrument '{catalog_id}' does not exist."
        )
        return

    driver = catalog_instrument.get("driver")
    if not isinstance(driver, str) or not driver.strip():
        errors.append(f"{prefix}: driver is missing for '{catalog_id}'.")

    if not isinstance(catalog_instrument.get("connection", {}), dict):
        errors.append(
            f"{prefix}: connection configuration for '{catalog_id}' must be an object."
        )

    overrides = model_instrument.get("overrides", {})
    if not isinstance(overrides, dict):
        errors.append(f"{prefix}: overrides for '{instrument_id}' must be an object.")
        return

    if capability_type == "function":
        _validate_function_capability(
            instrument_id, catalog_id, catalog_instrument, overrides, requested_capability, prefix, errors
        )
    elif capability_type == "measurements":
        _validate_measurement_capability(
            instrument_id, catalog_id, catalog_instrument, overrides, requested_capability, prefix, errors
        )


def _validate_function_capability(
    instrument_id, catalog_id, catalog_instrument, overrides, requested, prefix, errors
):
    supported = catalog_instrument.get("supported_functions", [])
    if not isinstance(supported, list):
        errors.append(
            f"{prefix}: supported_functions for '{catalog_id}' must be a list."
        )
        return

    if requested not in supported:
        errors.append(
            f"{prefix}: function '{requested}' is not supported by '{catalog_id}'."
        )
        return

    selected = overrides.get("selected_functions")
    if selected is not None:
        if not isinstance(selected, list):
            errors.append(
                f"{prefix}: selected_functions for '{instrument_id}' must be a list."
            )
        elif requested not in selected:
            errors.append(
                f"{prefix}: function '{requested}' is not selected for '{instrument_id}'."
            )


def _validate_measurement_capability(
    instrument_id, catalog_id, catalog_instrument, overrides, requested, prefix, errors
):
    if requested is None:
        return

    supported = catalog_instrument.get("measurements")
    if isinstance(supported, dict):
        supported_measurements = set(supported.keys())
    elif isinstance(supported, list):
        supported_measurements = set(supported)
    else:
        errors.append(
            f"{prefix}: measurements for '{catalog_id}' must be a dictionary or list."
        )
        return

    requested_measurements = requested if isinstance(requested, list) else [requested]
    for measurement in requested_measurements:
        if not isinstance(measurement, str):
            errors.append(f"{prefix}: measurement name must be a string.")
        elif measurement not in supported_measurements:
            errors.append(
                f"{prefix}: measurement '{measurement}' is not supported by '{catalog_id}'."
            )

    selected = overrides.get("selected_measurements")
    if selected is not None:
        if not isinstance(selected, list):
            errors.append(
                f"{prefix}: selected_measurements for '{instrument_id}' must be a list."
            )
            return
        for measurement in requested_measurements:
            if isinstance(measurement, str) and measurement not in selected:
                errors.append(
                    f"{prefix}: measurement '{measurement}' is not selected for '{instrument_id}'."
                )
