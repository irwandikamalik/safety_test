from app.core.step_registry import StepRegistry
from app.core.validators.dependency_validator import (
    validate_power_supply_lifecycle,
    validate_sequence_dependencies,
)
from app.core.validators.instrument_validator import (
    validate_instrument_configuration,
    validate_step_instruments,
)
from app.core.validators.schemas import (
    IDENTIFIER_PATTERN,
    STEP_SCHEMAS,
    SUPPORTED_APPLICATION_MODES,
    SUPPORTED_DATA_SOURCES,
    SUPPORTED_STORAGE_TYPES,
    VALIDATION_OPERATORS,
)
from app.core.validators.step_validator import (
    validate_step_parameters,
    validate_step_specific_rules,
    validate_string_list,
)
from app.utils.app_paths import AppPaths


class WorkflowValidator:
    """Static preflight validator for model workflow configuration.

    This validator must not create drivers, connect to instruments, initialize
    storage adapters, execute workflow steps, or mutate files/databases.
    """

    SUPPORTED_STORAGE_TYPES = SUPPORTED_STORAGE_TYPES
    SUPPORTED_APPLICATION_MODES = SUPPORTED_APPLICATION_MODES
    SUPPORTED_DATA_SOURCES = SUPPORTED_DATA_SOURCES
    VALIDATION_OPERATORS = VALIDATION_OPERATORS
    IDENTIFIER_PATTERN = IDENTIFIER_PATTERN
    STEP_SCHEMAS = STEP_SCHEMAS

    def __init__(self):
        self.registry = StepRegistry()
        self.errors = []

    def validate(self, configuration, expected_model_id=None):
        self.errors = []

        if not isinstance(configuration, dict):
            return self._result(["Model configuration must be an object."])

        required_roots = (
            "model",
            "sequence",
            "instruments",
            "parameters",
            "application",
            "instrument_catalog",
        )
        for key in required_roots:
            if key not in configuration:
                self.errors.append(f"Configuration is missing '{key}'.")
            elif not isinstance(configuration[key], dict):
                self.errors.append(f"Configuration '{key}' must be an object.")

        if self.errors:
            return self._result()

        self._validate_model(configuration["model"], expected_model_id)
        self._validate_application(configuration["application"])
        self._validate_parameters(configuration["parameters"])
        validate_instrument_configuration(
            configuration["instruments"],
            configuration["instrument_catalog"],
            configuration["application"],
            self.errors,
        )
        self._validate_sequence(
            configuration["sequence"],
            configuration["instruments"],
            configuration["instrument_catalog"],
        )
        self._validate_storage(configuration["application"])

        return self._result()

    def _result(self, additional_errors=None):
        errors = list(self.errors)
        if additional_errors:
            errors.extend(additional_errors)
        return {"valid": len(errors) == 0, "errors": errors}

    def _validate_model(self, model, expected_model_id):
        model_id = model.get("model_id")
        if not isinstance(model_id, str) or not model_id.strip():
            self.errors.append("model.json: model_id is required.")
        elif expected_model_id is not None and model_id != expected_model_id:
            self.errors.append("model.json: model_id does not match folder name.")

        model_name = model.get("model_name")
        if not isinstance(model_name, str) or not model_name.strip():
            self.errors.append("model.json: model_name is required.")

        if model.get("enabled") is not True:
            self.errors.append("Model is disabled.")

    def _validate_application(self, application):
        mode = application.get("application_mode")
        if not isinstance(mode, str) or mode not in self.SUPPORTED_APPLICATION_MODES:
            self.errors.append("application.json: invalid application_mode.")

        allow_hardware = application.get("allow_hardware_mode")
        if mode == "HARDWARE" and allow_hardware is not True:
            self.errors.append("Hardware mode is not enabled by application policy.")

        if not isinstance(allow_hardware, bool):
            self.errors.append(
                "application.json: allow_hardware_mode must be boolean."
            )

    def _validate_parameters(self, parameters):
        test_parameters = parameters.get("test_parameters")
        if test_parameters is not None and not isinstance(test_parameters, dict):
            self.errors.append(
                "parameters.json: legacy test_parameters must be an object."
            )

        model_id = parameters.get("model_id")
        if model_id is not None and not isinstance(model_id, str):
            self.errors.append("parameters.json: model_id must be a string.")

        hardware_approved = parameters.get("hardware_approved")
        if hardware_approved is not None and not isinstance(hardware_approved, bool):
            self.errors.append(
                "parameters.json: hardware_approved must be boolean."
            )

        configuration_status = parameters.get("configuration_status")
        if configuration_status is not None and configuration_status not in (
            "DRAFT",
            "APPROVED",
            "REJECTED",
        ):
            self.errors.append(
                "parameters.json: invalid configuration_status."
            )

    def _validate_sequence(self, sequence, model_instruments, instrument_catalog):
        sequence_id = sequence.get("sequence_id")
        if not isinstance(sequence_id, str) or not sequence_id.strip():
            self.errors.append("sequence.json: sequence_id is required.")
        elif not self.IDENTIFIER_PATTERN.fullmatch(sequence_id):
            self.errors.append(
                "sequence.json: sequence_id contains invalid characters. "
                "Use letters, numbers, and underscores; "
                "the first character must be a letter or underscore."
            )

        sequence_name = sequence.get("name")
        if not isinstance(sequence_name, str) or not sequence_name.strip():
            self.errors.append("sequence.json: name is required.")

        version = sequence.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            self.errors.append(
                "sequence.json: version must be a positive integer."
            )

        steps = sequence.get("steps")
        if not isinstance(steps, list) or not steps:
            self.errors.append("sequence.json: steps must be a non-empty list.")
            return

        step_ids = set()
        for index, step in enumerate(steps):
            prefix = f"Step {index + 1}"
            if not isinstance(step, dict):
                self.errors.append(f"{prefix}: configuration must be an object.")
                continue

            self._validate_step_id(step, prefix, step_ids)
            if not self._validate_step_enabled(step, prefix):
                continue

            step_type = step.get("type")
            if not isinstance(step_type, str) or not step_type:
                self.errors.append(f"{prefix}: type is required.")
                continue

            if not self.registry.is_registered(step_type):
                self.errors.append(
                    f"{prefix}: unregistered step type '{step_type}'."
                )
                continue

            parameters = step.get("parameters", {})
            if not isinstance(parameters, dict):
                self.errors.append(f"{prefix}: parameters must be an object.")
                continue

            validate_step_parameters(step_type, parameters, prefix, self.errors)
            validate_step_instruments(
                step_type,
                parameters,
                model_instruments,
                instrument_catalog,
                prefix,
                self.errors,
            )

        validate_sequence_dependencies(steps, self.errors)
        validate_power_supply_lifecycle(steps, self.errors)

    def _validate_step_id(self, step, prefix, step_ids):
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id.strip():
            self.errors.append(f"{prefix}: id is required.")
            return
        if step_id in step_ids:
            self.errors.append(f"{prefix}: duplicate step ID '{step_id}'.")
        else:
            step_ids.add(step_id)

    def _validate_step_enabled(self, step, prefix):
        enabled = step.get("enabled", True)
        if not isinstance(enabled, bool):
            self.errors.append(f"{prefix}: enabled must be boolean.")
            return False
        return enabled

    def _validate_storage(self, application):
        storage = application.get(
            "storage",
            {
                "type": "sqlite",
                "path": "data/test_results_v2.db",
                "table": "test_results",
            },
        )
        if not isinstance(storage, dict):
            self.errors.append("application.json: storage must be an object.")
            return

        storage_type = str(storage.get("type", "sqlite")).lower()
        if storage_type not in self.SUPPORTED_STORAGE_TYPES:
            self.errors.append(f"Unsupported storage type: {storage_type}.")
            return

        default_path = (
            "data/test_results_v2.db"
            if storage_type == "sqlite"
            else (
                "data/test_results_export.csv"
                if storage_type == "csv"
                else f"data/test_results.{storage_type}"
            )
        )
        path = storage.get("path", default_path)
        try:
            AppPaths.resolve_app_path(path, label="Storage path")
        except ValueError as error:
            self.errors.append(str(error))

        if storage_type == "sqlite":
            table = storage.get("table", "test_results")
            if not isinstance(table, str) or not self.IDENTIFIER_PATTERN.fullmatch(table):
                self.errors.append("Storage SQLite table name is invalid.")

    # Backward-compatible delegates in case callers invoke private helpers directly.
    def _validate_step_parameters(self, step_type, parameters, prefix):
        validate_step_parameters(step_type, parameters, prefix, self.errors)

    def _validate_step_specific_rules(self, step_type, parameters, prefix):
        validate_step_specific_rules(step_type, parameters, prefix, self.errors)

    def _validate_string_list(
        self, values, label, require_non_empty=False, unique=False
    ):
        validate_string_list(
            values, label, self.errors, require_non_empty=require_non_empty, unique=unique
        )
