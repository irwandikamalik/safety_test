"""Editable parameters for instrument operations supported by the drivers."""

TEST_FUNCTION_SCHEMAS = {
    "ir": {
        "label": "IR - Insulation Resistance",
        "required": {
            "test_voltage_V": ("Test Voltage (V)", float),
            "limit_voltage_V": ("Voltage Limit (V)", float),
            "upper": ("Upper Resistance Limit (ohm)", float),
            "test_time_s": ("Test Time (s)", float),
            "rise_time_s": ("Voltage Rise Time (s)", float),
        },
        "optional": {
            "lower": ("Lower Resistance Limit (ohm)", float),
            "judgment_delay_s": ("Judgment Delay (s)", float),
            "simulation_resistance_ohm": (
                "Simulation Resistance (ohm)",
                float,
            ),
            "simulation_voltage_V": ("Simulation Voltage (V)", float),
            "simulation_current_A": ("Simulation Current (A)", float),
        },
    },
    "acw": {
        "label": "ACW - AC withstand / hipot",
        "required": {
            "test_voltage_V": ("Test Voltage (V)", float),
            "limit_voltage_V": ("Voltage Limit (V)", float),
            "frequency_Hz": ("Frequency (Hz)", float),
            "upper": ("Upper Current Limit (mA)", float),
            "test_time_s": ("Test Time (s)", float),
            "rise_time_s": ("Rise Time (s)", float),
        },
        "optional": {
            "lower": ("Lower Current Limit (mA)", float),
            "fall_time_s": ("Fall Time (s)", float),
            "simulation_current_mA": ("Simulation Current (mA)", float),
        },
    },
    "ecac": {
        "label": "ECAC - Earth continuity (AC)",
        "required": {
            "judge_type": ("Judgment Type", str),
            "test_current_A": ("Test Current (A)", float),
            "limit_current_A": ("Current Limit (A)", float),
            "frequency_Hz": ("Frequency (Hz)", float),
            "upper": ("Upper Resistance/Current Limit", float),
            "test_time_s": ("Test Time (s)", float),
            "rise_time_s": ("Rise Time (s)", float),
        },
        "optional": {
            "lower": ("Lower Resistance/Current Limit", float),
            "fall_time_s": ("Fall Time (s)", float),
            "simulation_current_A": ("Simulation Current (A)", float),
        },
    },
    "ecdc": {
        "label": "ECDC - Earth continuity (DC)",
        "required": {
            "judge_type": ("Judgment Type", str),
            "test_current_A": ("Test Current (A)", float),
            "limit_current_A": ("Current Limit (A)", float),
            "upper": ("Upper Resistance/Current Limit", float),
            "test_time_s": ("Test Time (s)", float),
            "rise_time_s": ("Rise Time (s)", float),
        },
        "optional": {
            "lower": ("Lower Resistance/Current Limit", float),
            "fall_time_s": ("Fall Time (s)", float),
            "simulation_current_A": ("Simulation Current (A)", float),
        },
    },
}

JUDGMENT_TYPES = {
    "resistance": "Resistance",
    "current": "Current",
}

MEASUREMENT_STEP_FIELDS = {
    "duration_s": ("Measurement Duration (s)", float),
    "sample_interval_s": ("Sample Interval (s)", float),
}

AC_VOLT_TEST_FIELDS = {
    "evaluation_duration_s": ("Evaluation Duration (s)", float),
    "sample_interval_s": ("Sample Interval (s)", float),
    "lower": ("Minimum Voltage (V)", float),
    "upper": ("Maximum Voltage (V)", float),
}

AC_SUPPLY_FIELDS = {
    "voltage_range_V": ("Voltage Range (V, 270 only)", float),
    "output_voltage_V": ("Output Voltage (V)", float),
    "frequency_Hz": ("Output Frequency (Hz)", float),
}
