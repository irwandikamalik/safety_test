import re

SUPPORTED_STORAGE_TYPES = {
    "sqlite",
    "csv",
    "json",
    "txt",
}

SUPPORTED_APPLICATION_MODES = {
    "SIMULATION",
    "HARDWARE",
}

SUPPORTED_DATA_SOURCES = {
    "csv",
    "txt",
    "json",
    "sqlite",
}

VALIDATION_OPERATORS = {
    "equals",
    "not_equals",
    "contains",
    "starts_with",
    "ends_with",
}

IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

STEP_SCHEMAS = {
    "input": {
        "required": {
            "field": str,
        },
        "optional": {
            "label": str,
            "placeholder": str,
            "required": bool,
            "save_in_result": bool,
        },
    },
    "validate_serial": {
        "required": {
            "source": str,
        },
        "optional": {
            "min_length": int,
            "max_length": int,
            "pattern": str,
        },
    },
    "validate_barcode": {
        "required": {
            "source": str,
        },
        "optional": {
            "min_length": int,
            "max_length": int,
            "pattern": str,
        },
    },
    "approval": {
        "required": {},
        "optional": {
            "message": str,
        },
    },
    "instrument_test": {
        "required": {
            "instrument": str,
            "function": str,
            "test_parameters": dict,
        },
        "optional": {
            "save_fields": list,
        },
    },
    "instrument_measurement": {
        "required": {
            "instrument": str,
            "measurements": list,
        },
        "optional": {
            "duration_s": (int, float),
            "sample_interval_s": (int, float),
            "element": int,
            "save_fields": list,
        },
    },
    "ac_volt_confirmation": {
        "required": {
            "power_supply": str,
            "power_meter": str,
            "measurements": list,
            "test_parameters": dict,
        },
        "optional": {
            "element": int,
            "save_fields": list,
        },
    },
    "pcr500m_power_supply": {
        "required": {
            "power_supply": str,
            "test_parameters": dict,
        },
        "optional": {
            "save_fields": list,
        },
    },
    "pcr500m_power_supply_off": {
        "required": {
            "power_supply": str,
        },
        "optional": {
            "save_fields": list,
        },
    },
    "load_data": {
        "required": {
            "source": str,
            "output": str,
        },
        "optional": {
            "file": str,
            "database": str,
            "table": str,
            "delimiter": str,
            "has_header": bool,
            "fieldnames": list,
            "columns": list,
        },
    },
    "validation_data": {
        "required": {
            "reference": str,
        },
        "optional": {
            "conditions": list,
            "condition_mode": str,
            "case_sensitive": bool,
            "source": str,
            "reference_column": str,
            "operator": str,
            "value": object,
            "output": str,
        },
    },
    "build_result": {
        "required": {},
        "optional": {
            "custom_fields": dict,
        },
    },
    "save_result": {
        "required": {},
        "optional": {
            "source": str,
        },
    },
    "save_to_csv": {
        "required": {},
        "optional": {
            "source": str,
            "file": str,
        },
    },
}


def matches_expected_type(value, expected_type) -> bool:
    """Check value against schema expected_type, excluding bool from int/float."""
    if expected_type is object:
        return True
    if expected_type is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == (int, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, expected_type)


def expected_type_name(expected_type) -> str:
    if isinstance(expected_type, tuple):
        return " or ".join(item.__name__ for item in expected_type)
    return expected_type.__name__
