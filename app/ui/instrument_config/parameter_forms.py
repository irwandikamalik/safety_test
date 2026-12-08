from PySide6.QtCore import QLocale
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QComboBox, QFormLayout, QLineEdit, QTabWidget, QWidget

PARAMETER_DEFINITIONS = {
    "acw": {
        "title": "ACW — AC Hipot Test",
        "fields": [
            ("test_voltage_V", "Test Voltage (V)"),
            ("limit_voltage_V", "Limit Voltage (V)"),
            ("frequency_Hz", "Frequency (Hz)"),
            ("upper_mA", "Upper Current Limit (mA)"),
            ("lower_mA", "Lower Current Limit (mA)"),
            ("test_time_s", "Test Time (s)"),
            ("rise_time_s", "Rise Time (s)"),
            ("fall_time_s", "Fall Time (s)"),
        ],
    },
    "ecac": {
        "title": "ECAC — Ground Bond Test (AC)",
        "fields": [
            ("test_current_A", "Test Current (A)"),
            ("limit_current_A", "Limit Current (A)"),
            ("frequency_Hz", "Frequency (Hz)"),
            ("upper", "Upper Limit"),
            ("lower", "Lower Limit"),
            ("test_time_s", "Test Time (s)"),
            ("rise_time_s", "Rise Time (s)"),
            ("fall_time_s", "Fall Time (s)"),
        ],
    },
    "ecdc": {
        "title": "ECDC — Ground Bond Test (DC)",
        "fields": [
            ("test_current_A", "Test Current (A)"),
            ("limit_current_A", "Limit Current (A)"),
            ("upper", "Upper Limit"),
            ("lower", "Lower Limit"),
            ("test_time_s", "Test Time (s)"),
            ("rise_time_s", "Rise Time (s)"),
            ("fall_time_s", "Fall Time (s)"),
        ],
    },
}


class ParameterFormsHelper:
    """Manages ACW/ECAC/ECDC test parameter tabs and validation."""

    def __init__(self, on_dirty):
        self.on_dirty = on_dirty
        self.parameter_tabs = QTabWidget()
        self.parameter_inputs = {}
        self.parameter_focus_order = []
        self._build_forms()

    def _build_forms(self):
        for function_id, definition in PARAMETER_DEFINITIONS.items():
            page = QWidget()
            form = QFormLayout(page)
            self.parameter_inputs[function_id] = {}

            for field_id, label in definition["fields"]:
                input_field = QLineEdit()
                input_field.setPlaceholderText("Enter value")

                validator = QDoubleValidator(0.0, 1_000_000_000.0, 6, input_field)
                validator.setNotation(QDoubleValidator.Notation.StandardNotation)
                validator.setLocale(QLocale(QLocale.Language.English))
                input_field.setValidator(validator)

                input_field.textChanged.connect(self.on_dirty)
                input_field.returnPressed.connect(
                    lambda field=input_field: self.focus_next_parameter(field)
                )

                form.addRow(label, input_field)
                self.parameter_inputs[function_id][field_id] = input_field
                self.parameter_focus_order.append((function_id, input_field))

            if function_id in ("ecac", "ecdc"):
                judge_type = QComboBox()
                judge_type.addItem("Resistance (Ω)", "resistance")
                judge_type.addItem("Voltage (V)", "voltage")
                judge_type.currentIndexChanged.connect(self.on_dirty)
                form.addRow("Judge Type:", judge_type)
                self.parameter_inputs[function_id]["judge_type"] = judge_type

            self.parameter_tabs.addTab(page, definition["title"])

    def focus_next_parameter(self, current_widget):
        if not self.parameter_focus_order:
            return

        current_index = next(
            (
                idx
                for idx, (_, widget) in enumerate(self.parameter_focus_order)
                if widget is current_widget
            ),
            None,
        )
        if current_index is None:
            return

        next_index = (current_index + 1) % len(self.parameter_focus_order)
        next_function, next_widget = self.parameter_focus_order[next_index]
        tab_index = list(self.parameter_inputs.keys()).index(next_function)
        self.parameter_tabs.setCurrentIndex(tab_index)
        next_widget.setFocus()
        next_widget.selectAll()

    def load(self, parameter_data):
        test_parameters = parameter_data.get("test_parameters", {})
        for function_id, fields in self.parameter_inputs.items():
            values = test_parameters.get(function_id, {})
            for field_id, widget in fields.items():
                value = values.get(field_id)
                if isinstance(widget, QComboBox):
                    index = widget.findData(value or "resistance")
                    widget.setCurrentIndex(index if index >= 0 else 0)
                else:
                    widget.setText("" if value is None else str(value))

    def collect(self, parameter_data):
        test_parameters = parameter_data.setdefault("test_parameters", {})
        for function_id, fields in self.parameter_inputs.items():
            function_parameters = test_parameters.setdefault(function_id, {})
            for field_id, widget in fields.items():
                if isinstance(widget, QComboBox):
                    function_parameters[field_id] = widget.currentData()
                    continue

                value = widget.text().strip()
                if not value:
                    function_parameters.pop(field_id, None)
                else:
                    try:
                        function_parameters[field_id] = float(value)
                    except ValueError as error:
                        raise ValueError(
                            f"{function_id.upper()}: Invalid numeric value for {field_id}: {value}"
                        ) from error

            self.validate_group(function_id, function_parameters)
        return parameter_data

    @staticmethod
    def validate_group(function_id, parameters):
        if "frequency_Hz" in parameters and parameters["frequency_Hz"] not in (50, 60):
            raise ValueError(
                f"{function_id.upper()}: Frequency must be 50 or 60 Hz."
            )

        if (
            "lower" in parameters
            and "upper" in parameters
            and parameters["lower"] > parameters["upper"]
        ):
            raise ValueError(
                f"{function_id.upper()}: Lower Limit cannot exceed Upper Limit."
            )

        if (
            "lower_mA" in parameters
            and "upper_mA" in parameters
            and parameters["lower_mA"] > parameters["upper_mA"]
        ):
            raise ValueError(
                "ACW: Lower Current Limit cannot exceed Upper Current Limit."
            )
