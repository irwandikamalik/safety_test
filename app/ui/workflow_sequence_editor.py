import copy
import json
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QCheckBox,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,    
    QSplitter,
    QSpinBox,
)

from app.core.step_registry import StepRegistry
from app.core.instrument_profiles import (
    AC_SUPPLY_FIELDS,
    AC_VOLT_TEST_FIELDS,
    JUDGMENT_TYPES,
    MEASUREMENT_STEP_FIELDS,
    TEST_FUNCTION_SCHEMAS,
)
from app.core.validators.schemas import matches_expected_type
from app.core.workflow_validator import WorkflowValidator
from app.utils.result_export import result_fields_for_step


RESULT_FIELD_STEPS = {
    "instrument_test",
    "instrument_measurement",
    "ac_volt_confirmation",
    "pcr500m_power_supply",
    "pcr500m_power_supply_off",
}


class WorkflowSequenceEditor(QWidget):

    sequence_changed = Signal(dict)

    STEP_TYPE_LABELS = {
        "instrument_test": "Kikusui Safety Test",
        "instrument_measurement": "WT310E Measurement",
        "ac_volt_confirmation": (
            "PCR500M AC Supply + WT310E Measurement"
        ),
        "pcr500m_power_supply": "PCR500M Power Supply ON",
        "pcr500m_power_supply_off": "PCR500M Power Supply OFF",
    }

    def __init__(self, parent=None):

        super().__init__(parent)

        self.registry = StepRegistry()
        self.validator = WorkflowValidator()

        self._sequence = {
            "sequence_id": "test_sequence",
            "name": "Test Sequence",
            "version": 1,
            "steps": [],
        }

        self._loading = False
        self.parameter_widgets = {}
        self.instrument_mapping = {}
        self.instrument_catalog = {}
        self._specialized_widgets = {}

        self.build_ui()
        self.refresh_step_list()

    def set_instrument_context(
        self,
        model_instruments,
        instrument_catalog,
    ):
        if not isinstance(model_instruments, dict):
            raise ValueError("Model instruments configuration must be an object.")
        if not isinstance(instrument_catalog, dict):
            raise ValueError("Instrument catalog must be an object.")

        model_mapping = model_instruments.get("instruments")
        catalog_mapping = instrument_catalog.get("instruments")
        if not isinstance(model_mapping, dict):
            raise ValueError("Model instruments must contain an instruments object.")
        if not isinstance(catalog_mapping, dict):
            raise ValueError("Instrument catalog must contain an instruments object.")

        self.instrument_mapping = model_mapping
        self.instrument_catalog = catalog_mapping

        self._refresh_selected_step_form()

    def clear_instrument_context(self):
        self.instrument_mapping = {}
        self.instrument_catalog = {}
        self._refresh_selected_step_form()

    def _refresh_selected_step_form(self):
        row = self.step_list.currentRow()
        if 0 <= row < len(self._sequence["steps"]):
            self.build_parameter_form(self._sequence["steps"][row])

    # ==================================================
    # UI
    # ==================================================

    def build_ui(self):

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #DCE3EB;
                border: none;
                border-radius: 3px;
            }

            QSplitter::handle:hover {
                background-color: #287FC0;
            }
        """)
        main_splitter.setChildrenCollapsible(False)

        # ----------------------------------------------
        # STEP LIST
        # ----------------------------------------------

        step_group = QGroupBox("Workflow Steps")
        step_group.setObjectName("WorkflowStepsGroup")

        step_group.setStyleSheet("""
            QGroupBox#WorkflowStepsGroup {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #E0E6ED;
                border-radius: 8px;
            }
        """)
        step_layout = QVBoxLayout(step_group)

        self.step_list = QListWidget()
        self.step_list.setObjectName("StepList")
        self.step_list.setStyleSheet("""
            QListWidget#StepList {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #E0E6ED;
                border-radius: 7px;
                outline: none;
                padding: 4px;
            }

            QListWidget#StepList::item {
                padding: 9px;
                margin: 2px;
                border-radius: 5px;
            }

            QListWidget#StepList::item:hover {
                background-color: #E8EDF3;
            }

            QListWidget#StepList::item:selected {
                background-color: #1769AA;
                color: #FFFFFF;
            }
        """)

        self.step_list.currentRowChanged.connect(
            self.on_step_selected
        )

        step_layout.addWidget(self.step_list)

        add_layout = QHBoxLayout()

        self.step_type_combo = QComboBox()
        
        self.step_type_combo.setMinimumHeight(38)

        self.step_type_combo.setStyleSheet("""
            QComboBox {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #CCD5E0;
                border-radius: 6px;
                padding: 6px 10px;
                selection-background-color: #1769AA;
                selection-color: #FFFFFF;
            }

            QComboBox:hover {
                border: 1px solid #287FC0;
            }

            QComboBox:focus {
                border: 1px solid #287FC0;
            }

            QComboBox::drop-down {
                background-color: #F3F5F8;
                border: none;
                border-left: 1px solid #D6DEE8;
                border-top-right-radius: 5px;
                border-bottom-right-radius: 5px;
                width: 28px;
            }

            QComboBox QAbstractItemView {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #CCD5E0;
                selection-background-color: #1769AA;
                selection-color: #FFFFFF;
                outline: none;
            }

            QComboBox QAbstractItemView::item {
                min-height: 30px;
                padding: 5px;
            }
        """)

        for step_type in self.registry.available_types():
            self.step_type_combo.addItem(
                self.STEP_TYPE_LABELS.get(
                    step_type,
                    step_type.replace("_", " ").title(),
                ),
                step_type
            )

        self.add_button = QPushButton("Add Step")
        self.add_button.clicked.connect(
            self.add_step
        )

        add_layout.addWidget(self.step_type_combo)
        add_layout.addWidget(self.add_button)

        step_layout.addLayout(add_layout)

        action_layout = QHBoxLayout()

        self.duplicate_button = QPushButton("Duplicate")
        self.duplicate_button.clicked.connect(
            self.duplicate_step
        )

        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(
            self.remove_step
        )

        self.up_button = QPushButton("Move Up")
        self.up_button.clicked.connect(
            lambda: self.move_step(-1)
        )

        self.down_button = QPushButton("Move Down")
        self.down_button.clicked.connect(
            lambda: self.move_step(1)
        )

        action_layout.addWidget(self.duplicate_button)
        action_layout.addWidget(self.remove_button)
        action_layout.addWidget(self.up_button)
        action_layout.addWidget(self.down_button)

        step_layout.addLayout(action_layout)

        step_group.setMinimumWidth(280)
        step_group.setMaximumWidth(420)

        step_layout.setContentsMargins(12, 18, 12, 12)
        step_layout.setSpacing(10)

        main_splitter.addWidget(step_group)

        right_panel = QWidget()
        right_panel.setObjectName("WorkflowRightPanel")

        right_panel.setStyleSheet("""
            QWidget#WorkflowRightPanel {
                background-color: #F3F5F8;
            }
        """)

        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)

        # ----------------------------------------------
        # SEQUENCE METADATA
        # ----------------------------------------------

        metadata_group = QGroupBox("Sequence Metadata")
        metadata_group.setObjectName("SequenceMetadataGroup")

        metadata_group.setStyleSheet("""
            QGroupBox#SequenceMetadataGroup {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #E0E6ED;
                border-radius: 8px;
            }
        """)

        metadata_layout = QFormLayout(metadata_group)

        self.sequence_id_edit = QLineEdit()
        self.sequence_id_edit.setPlaceholderText(
            "e.g. safety_test_sequence"
        )

        self.sequence_name_edit = QLineEdit()
        self.sequence_name_edit.setPlaceholderText(
            "e.g. Product Safety Test"
        )

        self.sequence_version_spin = QSpinBox()
        self.sequence_version_spin.setRange(1, 999999)
        self.sequence_version_spin.setValue(1)

        metadata_layout.addRow(
            "Sequence ID:",
            self.sequence_id_edit
        )

        metadata_layout.addRow(
            "Sequence Name:",
            self.sequence_name_edit
        )

        metadata_layout.addRow(
            "Version:",
            self.sequence_version_spin
        )

        metadata_layout.setContentsMargins(12, 18, 12, 12)
        metadata_layout.setVerticalSpacing(10)
        metadata_layout.setHorizontalSpacing(14)

        right_layout.addWidget(metadata_group)

        # ----------------------------------------------
        # STEP PROPERTIES
        # ----------------------------------------------

        properties_group = QGroupBox("Step Properties")
        properties_group.setObjectName("StepProperties")
        properties_group.setStyleSheet("""
            QGroupBox#StepProperties {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #E0E6ED;
                border-radius: 8px;
            }
        """)

        properties_layout = QFormLayout(properties_group)

        self.step_id_edit = QLineEdit()
        self.step_name_edit = QLineEdit()

        self.step_type_label = QLabel("-")

        self.step_enabled_checkbox = QCheckBox(
            "Enabled"
        )

        self.sequence_id_edit.editingFinished.connect(
            self.update_sequence_metadata
        )

        self.sequence_name_edit.editingFinished.connect(
            self.update_sequence_metadata
        )

        self.sequence_version_spin.valueChanged.connect(
            self.update_sequence_metadata
        )

        properties_layout.addRow(
            "Step ID:",
            self.step_id_edit
        )

        properties_layout.addRow(
            "Step Name:",
            self.step_name_edit
        )

        properties_layout.addRow(
            "Step Type:",
            self.step_type_label
        )

        properties_layout.addRow(
            "",
            self.step_enabled_checkbox
        )

        properties_layout.setContentsMargins(12, 18, 12, 12)
        properties_layout.setVerticalSpacing(10)
        properties_layout.setHorizontalSpacing(14)

        right_layout.addWidget(properties_group)

        # ----------------------------------------------
        # STEP PARAMETERS
        # ----------------------------------------------

        parameter_group = QGroupBox("Step Parameters")
        parameter_group.setObjectName("StepParametersGroup")
        parameter_group.setStyleSheet("""
            QGroupBox#StepParametersGroup {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #E0E6ED;
                border-radius: 8px;
            }
        """)
        
        parameter_layout = QVBoxLayout(parameter_group)

        self.parameter_container = QWidget()
        self.parameter_container.setObjectName("ParameterContainer")

        self.parameter_form = QFormLayout(
            self.parameter_container
        )

        self.parameter_form.setContentsMargins(8, 8, 8, 8)
        self.parameter_form.setVerticalSpacing(12)
        self.parameter_form.setHorizontalSpacing(14)

        self.parameter_container.setStyleSheet("""
            QWidget#ParameterContainer {
                background-color: transparent;
            }

            QWidget#ParameterContainer QPlainTextEdit {
                background-color: #FFFFFF;
                color: #263449;
                border: 1px solid #CCD5E0;
                border-radius: 6px;
                padding: 8px;
                font-family: "Consolas";
                font-size: 9pt;
            }

            QWidget#ParameterContainer QPlainTextEdit:focus {
                background-color: #FFFFFF;
                border: 1px solid #287FC0;
            }
        """)


        parameter_layout.addWidget(
            self.parameter_container
        )

        self.apply_parameters_button = QPushButton(
            "Apply Parameters"
        )

        self.apply_parameters_button.clicked.connect(
            self.apply_step_parameters
        )

        parameter_layout.addWidget(
            self.apply_parameters_button,
            alignment=Qt.AlignmentFlag.AlignRight
        )
        
        right_layout.addWidget(parameter_group, 1)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        right_scroll.setWidget(right_panel)
        right_scroll.setStyleSheet("""
            QScrollArea {
                background-color: #F3F5F8;
                border: none;
            }

            QScrollArea QWidget#qt_scrollarea_viewport {
                background-color: #F3F5F8;
                border: none;
            }

            QScrollBar:vertical {
                background-color: #E8EDF3;
                width: 9px;
                margin: 2px;
                border-radius: 4px;
            }

            QScrollBar::handle:vertical {
                background-color: #AABBCD;
                min-height: 30px;
                border-radius: 4px;
            }

            QScrollBar::handle:vertical:hover {
                background-color: #287FC0;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
                border: none;
            }

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background-color: transparent;
            }
        """)

        main_splitter.addWidget(right_scroll)

        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 2)

        main_layout.addWidget(main_splitter, 1)

        self.apply_parameters_button.setEnabled(False)



        self.step_id_edit.editingFinished.connect(
            self.update_selected_step
        )

        self.step_name_edit.editingFinished.connect(
            self.update_selected_step
        )

        self.step_enabled_checkbox.stateChanged.connect(
            self.update_selected_step
        )

        self.set_properties_enabled(False)




    # ==================================================
    # PARAMETER EDITOR
    # ==================================================

    def clear_parameter_form(self):

        while self.parameter_form.count():

            item = self.parameter_form.takeAt(0)

            widget = item.widget()

            if widget is not None:
                widget.deleteLater()

        self.parameter_widgets.clear()
        self._specialized_widgets = {}

    def create_parameter_widget(
        self,
        expected_type,
        value
    ):

        if isinstance(expected_type, tuple):
            expected_types = expected_type
        else:
            expected_types = (expected_type,)

        if bool in expected_types:

            widget = QCheckBox()
            widget.setChecked(bool(value))

        elif any(
            item in (dict, list, object)
            for item in expected_types
        ):

            widget = QPlainTextEdit()

            widget.setPlainText(
                json.dumps(
                    value,
                    indent=4,
                    ensure_ascii=False
                )
            )

            widget.setMinimumHeight(90)

        else:

            widget = QLineEdit()

            if value is not None:
                widget.setText(str(value))

        return widget

    def _catalog_entry_for_model_instrument(self, instrument_id):
        if not isinstance(instrument_id, str):
            return None

        model_configuration = self.instrument_mapping.get(instrument_id)
        if not isinstance(model_configuration, dict):
            return None

        catalog_id = model_configuration.get("catalog_id")
        catalog_entry = self.instrument_catalog.get(catalog_id)
        return catalog_entry if isinstance(catalog_entry, dict) else None

    def _instrument_options(self, capability):
        options = []
        for instrument_id, _ in self.instrument_mapping.items():
            catalog_entry = self._catalog_entry_for_model_instrument(
                instrument_id
            )
            if catalog_entry is None:
                continue

            functions = catalog_entry.get("supported_functions", [])
            if not isinstance(functions, list):
                functions = []

            measurements = catalog_entry.get("measurements")
            has_measurements = (
                isinstance(measurements, dict) and bool(measurements)
            ) or (
                isinstance(measurements, list) and bool(measurements)
            )

            if capability == "test":
                supported = any(
                    function in TEST_FUNCTION_SCHEMAS
                    for function in functions
                )
            elif capability == "measurement":
                supported = has_measurements
            elif capability == "ac_supply":
                supported = "ac_supply_configuration" in functions
            else:
                supported = False

            if supported:
                name = catalog_entry.get("name", instrument_id)
                options.append((instrument_id, str(name)))

        return options

    def _function_options(self, instrument_id):
        catalog_entry = self._catalog_entry_for_model_instrument(
            instrument_id
        )
        if catalog_entry is None:
            return []

        functions = catalog_entry.get("supported_functions", [])
        if not isinstance(functions, list):
            return []

        return [
            (function, TEST_FUNCTION_SCHEMAS[function]["label"])
            for function in functions
            if function in TEST_FUNCTION_SCHEMAS
        ]

    def _measurement_options(self, instrument_id):
        catalog_entry = self._catalog_entry_for_model_instrument(
            instrument_id
        )
        if catalog_entry is None:
            return []

        measurements = catalog_entry.get("measurements")
        if isinstance(measurements, dict):
            return [
                (measurement_id, str(definition.get("name", measurement_id)))
                for measurement_id, definition in measurements.items()
                if isinstance(definition, dict)
            ]
        if isinstance(measurements, list):
            return [
                (measurement_id, str(measurement_id))
                for measurement_id in measurements
                if isinstance(measurement_id, str)
            ]
        return []

    def _add_choice_field(self, label, options, selected):
        combo = QComboBox()
        combo.addItem("Select...", None)
        for value, display in options:
            combo.addItem(display, value)

        selected_index = combo.findData(selected)
        if selected_index >= 0:
            combo.setCurrentIndex(selected_index)

        self.parameter_form.addRow(label, combo)
        return combo

    @staticmethod
    def _add_numeric_field(form, label, value=None, integer=False):
        if integer:
            widget = QSpinBox()
            widget.setRange(1, 999999)
            try:
                spin_value = int(value) if value is not None else 1
            except (TypeError, ValueError, OverflowError):
                spin_value = 1
            widget.setValue(max(1, spin_value))
        else:
            widget = QLineEdit()
            if value is not None:
                widget.setText(str(value))
        form.addRow(label, widget)
        return widget

    def _add_profile_fields(self, form, schema, values, controls):
        for key, definition in schema.items():
            label, expected_type = definition
            value = values.get(key)

            if expected_type is str:
                widget = QComboBox()
                for choice, choice_label in JUDGMENT_TYPES.items():
                    widget.addItem(choice_label, choice)
                selected_index = widget.findData(value)
                if selected_index >= 0:
                    widget.setCurrentIndex(selected_index)
            else:
                widget = QLineEdit()
                if value is not None:
                    widget.setText(str(value))

            form.addRow(label, widget)
            controls[key] = {
                "widget": widget,
                "type": expected_type,
                "optional": False,
            }

    def _add_optional_profile_fields(
        self,
        form,
        schema,
        values,
        controls,
    ):
        for key, definition in schema.items():
            label, expected_type = definition
            value = values.get(key)

            widget = QLineEdit()
            if value is not None:
                widget.setText(str(value))

            include = QCheckBox("Set")
            include.setChecked(key in values)
            widget.setEnabled(include.isChecked())
            include.toggled.connect(widget.setEnabled)

            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(include)
            row_layout.addWidget(widget)
            form.addRow(label, row)

            controls[key] = {
                "widget": widget,
                "type": expected_type,
                "optional": True,
                "include": include,
            }

    def _build_instrument_test_form(self, parameters):
        instrument_options = self._instrument_options("test")
        instrument_combo = self._add_choice_field(
            "Instrument",
            instrument_options,
            parameters.get("instrument"),
        )

        function_options = self._function_options(
            instrument_combo.currentData()
        )
        function_combo = self._add_choice_field(
            "Test Function",
            function_options,
            parameters.get("function"),
        )

        self._specialized_widgets = {
            "step_type": "instrument_test",
            "instrument": instrument_combo,
            "function": function_combo,
        }
        self._build_test_parameter_group(
            function_combo.currentData(),
            parameters.get("test_parameters", {}),
        )

        instrument_combo.currentIndexChanged.connect(
            self._on_test_instrument_changed
        )
        function_combo.currentIndexChanged.connect(
            self._on_test_function_changed
        )

    def _build_test_parameter_group(self, function, values):
        schema = TEST_FUNCTION_SCHEMAS.get(function)
        if schema is None:
            self.parameter_form.addRow(
                QLabel("Select a supported instrument test function.")
            )
            self._specialized_widgets["test_parameters"] = {}
            return

        group = QGroupBox(schema["label"])
        form = QFormLayout(group)
        controls = {}
        self._add_profile_fields(
            form,
            schema["required"],
            values if isinstance(values, dict) else {},
            controls,
        )
        self._add_optional_profile_fields(
            form,
            schema["optional"],
            values if isinstance(values, dict) else {},
            controls,
        )
        self.parameter_form.addRow(group)
        self._specialized_widgets["test_parameters"] = controls

    def _on_test_instrument_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            "instrument_test", parameters
        )
        update_name = step.get("name") == previous_default_name

        instrument_id = self._specialized_widgets[
            "instrument"
        ].currentData()
        options = self._function_options(instrument_id)
        selected_function = parameters.get("function")
        supported_functions = [value for value, _ in options]
        if selected_function not in supported_functions:
            selected_function = (
                supported_functions[0] if supported_functions else None
            )

        parameters["instrument"] = instrument_id or ""
        parameters["function"] = selected_function or ""
        parameters["test_parameters"] = {}
        if update_name:
            step["name"] = self._default_step_name(
                "instrument_test", parameters
            )
            self._update_step_list_item(row)
        self.build_parameter_form(step)
        self.emit_sequence_changed()

    def _on_ac_volt_supply_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            "ac_volt_confirmation", parameters
        )
        update_name = step.get("name") == previous_default_name
        parameters["power_supply"] = self._specialized_widgets[
            "power_supply"
        ].currentData() or ""
        if update_name:
            step["name"] = self._default_step_name(
                "ac_volt_confirmation", parameters
            )
            self._update_step_list_item(row)
        self.emit_sequence_changed()

    def _on_test_function_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            "instrument_test", parameters
        )
        update_name = step.get("name") == previous_default_name

        function = self._specialized_widgets["function"].currentData()
        parameters["function"] = function or ""
        parameters["test_parameters"] = {}
        if update_name:
            step["name"] = self._default_step_name(
                "instrument_test", parameters
            )
            self._update_step_list_item(row)
        self.build_parameter_form(step)
        self.emit_sequence_changed()

    def _build_instrument_measurement_form(self, parameters):
        options = self._instrument_options("measurement")
        instrument_combo = self._add_choice_field(
            "Instrument",
            options,
            parameters.get("instrument"),
        )
        self._specialized_widgets = {
            "step_type": "instrument_measurement",
            "instrument": instrument_combo,
        }

        fields = {}
        for key, (label, _) in MEASUREMENT_STEP_FIELDS.items():
            fields[key] = self._add_numeric_field(
                self.parameter_form,
                label,
                parameters.get(key, 5 if key == "duration_s" else 1),
            )
        fields["element"] = self._add_numeric_field(
            self.parameter_form,
            "Element",
            parameters.get("element", 1),
            integer=True,
        )
        self._specialized_widgets["measurement_fields"] = fields
        self._add_measurement_checkboxes(
            instrument_combo.currentData(),
            parameters.get("measurements", []),
        )
        instrument_combo.currentIndexChanged.connect(
            self._on_measurement_instrument_changed
        )

    def _add_measurement_checkboxes(self, instrument_id, selected):
        group = QGroupBox("Measurements to perform")
        layout = QVBoxLayout(group)
        controls = {}
        selected_ids = set(selected) if isinstance(selected, list) else set()
        for measurement_id, label in self._measurement_options(instrument_id):
            checkbox = QCheckBox(label)
            checkbox.setChecked(measurement_id in selected_ids)
            layout.addWidget(checkbox)
            controls[measurement_id] = checkbox

        if not controls:
            layout.addWidget(QLabel("No measurements are available."))

        self.parameter_form.addRow(group)
        self._specialized_widgets["measurements"] = controls

    def _on_measurement_instrument_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            "instrument_measurement", parameters
        )
        update_name = step.get("name") == previous_default_name
        parameters["instrument"] = self._specialized_widgets[
            "instrument"
        ].currentData() or ""
        parameters["measurements"] = []
        if update_name:
            step["name"] = self._default_step_name(
                "instrument_measurement", parameters
            )
            self._update_step_list_item(row)
        self.build_parameter_form(step)
        self.emit_sequence_changed()

    def _build_ac_volt_confirmation_form(self, parameters):
        supply_combo = self._add_choice_field(
            "AC Power Supply",
            self._instrument_options("ac_supply"),
            parameters.get("power_supply"),
        )
        meter_combo = self._add_choice_field(
            "Power Meter",
            self._instrument_options("measurement"),
            parameters.get("power_meter"),
        )
        self._specialized_widgets = {
            "step_type": "ac_volt_confirmation",
            "power_supply": supply_combo,
            "power_meter": meter_combo,
        }

        element = self._add_numeric_field(
            self.parameter_form,
            "WT310E Element",
            parameters.get("element", 1),
            integer=True,
        )
        self._specialized_widgets["element"] = element
        self._add_measurement_checkboxes(
            meter_combo.currentData(),
            parameters.get("measurements", []),
        )

        test_parameters = parameters.get("test_parameters", {})
        if not isinstance(test_parameters, dict):
            test_parameters = {}

        supply_group = QGroupBox("PCR500M Output Configuration")
        supply_form = QFormLayout(supply_group)
        supply_controls = {}
        supply_values = test_parameters.get("power_supply", {})
        if not isinstance(supply_values, dict):
            supply_values = {}
        self._add_profile_fields(
            supply_form,
            AC_SUPPLY_FIELDS,
            supply_values,
            supply_controls,
        )
        self.parameter_form.addRow(supply_group)
        self._specialized_widgets["supply_parameters"] = supply_controls

        evaluation_group = QGroupBox("WT310E Voltage Evaluation")
        evaluation_form = QFormLayout(evaluation_group)
        evaluation_controls = {}
        self._add_profile_fields(
            evaluation_form,
            AC_VOLT_TEST_FIELDS,
            test_parameters,
            evaluation_controls,
        )
        self.parameter_form.addRow(evaluation_group)
        self._specialized_widgets[
            "evaluation_parameters"
        ] = evaluation_controls

        meter_combo.currentIndexChanged.connect(
            self._on_ac_volt_meter_changed
        )
        supply_combo.currentIndexChanged.connect(
            self._on_ac_volt_supply_changed
        )

    def _build_pcr500m_power_supply_form(self, parameters):
        supply_combo = self._add_choice_field(
            "PCR500M Power Supply",
            self._instrument_options("ac_supply"),
            parameters.get("power_supply"),
        )
        self._specialized_widgets = {
            "step_type": "pcr500m_power_supply",
            "power_supply": supply_combo,
        }

        test_parameters = parameters.get("test_parameters", {})
        if not isinstance(test_parameters, dict):
            test_parameters = {}
        supply_values = test_parameters.get("power_supply", {})
        if not isinstance(supply_values, dict):
            supply_values = {}

        supply_group = QGroupBox(
            "PCR500M AC Output (remains ON until its OFF step)"
        )
        supply_form = QFormLayout(supply_group)
        supply_controls = {}
        self._add_profile_fields(
            supply_form,
            AC_SUPPLY_FIELDS,
            supply_values,
            supply_controls,
        )
        self.parameter_form.addRow(supply_group)
        self._specialized_widgets["supply_parameters"] = supply_controls
        supply_combo.currentIndexChanged.connect(
            self._on_pcr500m_power_supply_instrument_changed
        )

    def _build_pcr500m_power_supply_off_form(self, parameters):
        supply_combo = self._add_choice_field(
            "PCR500M Power Supply",
            self._instrument_options("ac_supply"),
            parameters.get("power_supply"),
        )
        self._specialized_widgets = {
            "step_type": "pcr500m_power_supply_off",
            "power_supply": supply_combo,
        }
        supply_combo.currentIndexChanged.connect(
            self._on_pcr500m_power_supply_instrument_changed
        )

    def _on_pcr500m_power_supply_instrument_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        step_type = step.get("type")
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            step_type, parameters
        )
        update_name = step.get("name") == previous_default_name
        parameters["power_supply"] = (
            self._specialized_widgets["power_supply"].currentData() or ""
        )
        if update_name:
            step["name"] = self._default_step_name(
                step_type, parameters
            )
            self._update_step_list_item(row)
        self.build_parameter_form(step)
        self.emit_sequence_changed()

    def _on_ac_volt_meter_changed(self, index):
        if index < 0:
            return

        row = self.step_list.currentRow()
        if row < 0:
            return

        step = self._sequence["steps"][row]
        parameters = step.setdefault("parameters", {})
        previous_default_name = self._default_step_name(
            "ac_volt_confirmation", parameters
        )
        update_name = step.get("name") == previous_default_name
        parameters["power_meter"] = self._specialized_widgets[
            "power_meter"
        ].currentData() or ""
        parameters["measurements"] = []
        if update_name:
            step["name"] = self._default_step_name(
                "ac_volt_confirmation", parameters
            )
            self._update_step_list_item(row)
        self.build_parameter_form(step)
        self.emit_sequence_changed()

    def build_parameter_form(self, step):

        self.clear_parameter_form()

        step_type = step.get("type")

        schema = self.validator.STEP_SCHEMAS.get(
            step_type
        )

        if schema is None:

            self.parameter_form.addRow(
                QLabel(
                    "No parameter schema available."
                )
            )

            self.apply_parameters_button.setEnabled(False)
            return

        parameters = step.setdefault(
            "parameters",
            {}
        )

        self.parameter_widgets = {}
        self._specialized_widgets = {}

        specialized_builders = {
            "instrument_test": self._build_instrument_test_form,
            "instrument_measurement": self._build_instrument_measurement_form,
            "ac_volt_confirmation": self._build_ac_volt_confirmation_form,
            "pcr500m_power_supply": (
                self._build_pcr500m_power_supply_form
            ),
            "pcr500m_power_supply_off": (
                self._build_pcr500m_power_supply_off_form
            ),
        }
        builder = specialized_builders.get(step_type)
        if builder is not None:
            builder(parameters)
            if step_type in RESULT_FIELD_STEPS:
                self._build_result_field_selector(
                    step_type,
                    parameters,
                )
            self.apply_parameters_button.setEnabled(True)
            return

        for section in ("required", "optional"):

            fields = schema.get(section, {})

            if not fields:
                continue

            if section == "optional":

                self.parameter_form.addRow(
                    QLabel("Optional Parameters")
                )

            for key, expected_type in fields.items():

                exists = key in parameters

                value = parameters.get(key)

                if not exists:
                    if step_type == "input" and key == "save_in_result":
                        value = True
                    else:
                        value = self.default_parameter_value(
                            expected_type
                        )

                if step_type == "input" and key == "save_in_result":
                    widget = self.create_parameter_widget(
                        expected_type,
                        value,
                    )
                    widget.setToolTip(
                        "Uncheck to keep this input out of saved results."
                    )
                    self.parameter_form.addRow(
                        "Include input in saved result",
                        widget,
                    )
                    self.parameter_widgets[key] = {
                        "widget": widget,
                        "type": expected_type,
                        "optional": False,
                        "include_checkbox": None,
                    }
                    continue

                widget = self.create_parameter_widget(
                    expected_type,
                    value
                )

                field_label = key
                if step_type == "save_to_csv" and key == "file":
                    field_label = "CSV file path"
                    widget.setPlaceholderText(
                        "e.g. data/my_test_results.csv"
                    )
                    widget.setToolTip(
                        "Enter a .csv path relative to the application folder."
                    )

                include_checkbox = None

                if section == "optional":

                    include_checkbox = QCheckBox(
                        (
                            "Use custom CSV file"
                            if step_type == "save_to_csv" and key == "file"
                            else "Include"
                        )
                    )

                    include_checkbox.setChecked(exists)
                    widget.setEnabled(exists)

                    include_checkbox.toggled.connect(
                        widget.setEnabled
                    )

                    row_widget = QWidget()
                    row_layout = QHBoxLayout(row_widget)

                    row_layout.setContentsMargins(
                        0, 0, 0, 0
                    )

                    row_layout.addWidget(include_checkbox)
                    row_layout.addWidget(widget)

                    self.parameter_form.addRow(
                        field_label,
                        row_widget
                    )

                else:

                    self.parameter_form.addRow(
                        field_label,
                        widget
                    )

                self.parameter_widgets[key] = {
                    "widget": widget,
                    "type": expected_type,
                    "optional": section == "optional",
                    "include_checkbox": include_checkbox,
                }

        self.apply_parameters_button.setEnabled(True)

    def _build_result_field_selector(self, step_type, parameters):
        configured_fields = parameters.get("save_fields")
        save_all = configured_fields is None
        selected_fields = (
            set(configured_fields)
            if isinstance(configured_fields, list)
            and all(isinstance(field, str) for field in configured_fields)
            else set()
        )
        available_fields = result_fields_for_step(
            step_type,
            parameters,
        )

        group = QGroupBox("Fields to include in saved results")
        layout = QVBoxLayout(group)
        layout.addWidget(QLabel(
            "Choose fields for this step, or keep all fields selected."
        ))

        save_all_checkbox = QCheckBox("Save all fields from this step")
        save_all_checkbox.setChecked(save_all)
        layout.addWidget(save_all_checkbox)

        field_checkboxes = {}
        for field in available_fields:
            checkbox = QCheckBox(field)
            checkbox.setChecked(save_all or field in selected_fields)
            checkbox.setEnabled(not save_all)
            layout.addWidget(checkbox)
            field_checkboxes[field] = checkbox

        custom_fields = sorted(selected_fields - set(available_fields))
        custom_fields_edit = QLineEdit(", ".join(custom_fields))
        custom_fields_edit.setPlaceholderText(
            "Add field names, separated by commas"
        )
        custom_fields_edit.setEnabled(not save_all)
        layout.addWidget(QLabel("Additional field names"))
        layout.addWidget(custom_fields_edit)

        def set_all_fields(enabled):
            for checkbox in field_checkboxes.values():
                checkbox.setEnabled(not enabled)
                checkbox.setChecked(enabled)
            custom_fields_edit.setEnabled(not enabled)

        save_all_checkbox.toggled.connect(set_all_fields)
        self.parameter_form.addRow(group)
        self._specialized_widgets["result_field_selector"] = {
            "save_all": save_all_checkbox,
            "checkboxes": field_checkboxes,
            "custom_fields": custom_fields_edit,
        }

    def _selected_result_fields(self):
        selector = self._specialized_widgets["result_field_selector"]
        if selector["save_all"].isChecked():
            return None

        selected_fields = [
            field
            for field, checkbox in selector["checkboxes"].items()
            if checkbox.isChecked()
        ]
        custom_fields = selector["custom_fields"].text().split(",")
        selected_fields.extend(
            field.strip()
            for field in custom_fields
            if field.strip()
        )

        return list(dict.fromkeys(selected_fields))

    def default_parameter_value(self, expected_type):

        if isinstance(expected_type, tuple):
            expected_type = expected_type[0]

        if expected_type is str:
            return ""

        if expected_type is bool:
            return False

        if expected_type is int:
            return 0

        if expected_type is float:
            return 0.0

        if expected_type is dict:
            return {}

        if expected_type is list:
            return []

        return None

    def read_parameter_widget(
        self,
        widget,
        expected_type
    ):

        if isinstance(expected_type, tuple):
            expected_types = expected_type
        else:
            expected_types = (expected_type,)

        if bool in expected_types:
            return widget.isChecked()

        if any(
            item in (dict, list, object)
            for item in expected_types
        ):

            content = widget.toPlainText().strip()

            if not content:
                raise ValueError(
                    "JSON parameter cannot be empty."
                )

            return json.loads(content)

        content = widget.text()

        if int in expected_types and float in expected_types:

            number = float(content)

            if number.is_integer():
                return int(number)

            return number

        if int in expected_types:
            return int(content)

        if float in expected_types:
            return float(content)

        if str in expected_types:
            return content

        return content

    def apply_step_parameters(self):

        row = self.step_list.currentRow()

        if row < 0:
            return

        step = self._sequence["steps"][row]

        parameters = step.setdefault(
            "parameters",
            {}
        )

        updated_parameters = copy.deepcopy(parameters)

        try:
            step_type = step.get("type")
            if step_type == "instrument_test":
                updated_parameters["instrument"] = self._selected_choice(
                    "instrument", "Instrument"
                )
                updated_parameters["function"] = self._selected_choice(
                    "function", "Test function"
                )
                updated_parameters["test_parameters"] = (
                    self._read_profile_controls(
                        self._specialized_widgets["test_parameters"],
                        parameters.get("test_parameters", {}),
                    )
                )
            elif step_type == "instrument_measurement":
                updated_parameters["instrument"] = self._selected_choice(
                    "instrument", "Instrument"
                )
                updated_parameters["measurements"] = (
                    self._selected_measurements()
                )
                for key, widget in self._specialized_widgets[
                    "measurement_fields"
                ].items():
                    if key == "element":
                        updated_parameters[key] = widget.value()
                    else:
                        updated_parameters[key] = self._read_number(
                            widget, key
                        )
            elif step_type == "ac_volt_confirmation":
                updated_parameters["power_supply"] = self._selected_choice(
                    "power_supply", "AC power supply"
                )
                updated_parameters["power_meter"] = self._selected_choice(
                    "power_meter", "Power meter"
                )
                updated_parameters["measurements"] = (
                    self._selected_measurements()
                )
                updated_parameters["element"] = (
                    self._specialized_widgets["element"].value()
                )

                test_parameters = copy.deepcopy(
                    parameters.get("test_parameters", {})
                )
                if not isinstance(test_parameters, dict):
                    test_parameters = {}
                test_parameters["power_supply"] = (
                    self._read_profile_controls(
                        self._specialized_widgets["supply_parameters"],
                        test_parameters.get("power_supply", {}),
                    )
                )
                test_parameters.update(
                    self._read_profile_controls(
                        self._specialized_widgets[
                            "evaluation_parameters"
                        ],
                        test_parameters,
                    )
                )
                updated_parameters["test_parameters"] = test_parameters
            elif step_type == "pcr500m_power_supply":
                updated_parameters["power_supply"] = self._selected_choice(
                    "power_supply", "PCR500M power supply"
                )
                test_parameters = copy.deepcopy(
                    parameters.get("test_parameters", {})
                )
                if not isinstance(test_parameters, dict):
                    test_parameters = {}
                test_parameters["power_supply"] = (
                    self._read_profile_controls(
                        self._specialized_widgets["supply_parameters"],
                        test_parameters.get("power_supply", {}),
                    )
                )
                updated_parameters["test_parameters"] = test_parameters
            elif step_type == "pcr500m_power_supply_off":
                updated_parameters["power_supply"] = self._selected_choice(
                    "power_supply", "PCR500M power supply"
                )
            else:
                for key, field in self.parameter_widgets.items():

                    if field["optional"]:

                        include_checkbox = field[
                            "include_checkbox"
                        ]

                        if not include_checkbox.isChecked():

                            updated_parameters.pop(key, None)
                            continue

                    value = self.read_parameter_widget(
                        field["widget"],
                        field["type"]
                    )

                    updated_parameters[key] = value

            if step_type in RESULT_FIELD_STEPS:
                save_fields = self._selected_result_fields()
                if save_fields is None:
                    updated_parameters.pop("save_fields", None)
                else:
                    updated_parameters["save_fields"] = save_fields

            step["parameters"] = updated_parameters

        except (
            ValueError,
            TypeError,
            json.JSONDecodeError
        ) as error:

            QMessageBox.warning(
                self,
                "Invalid Parameter",
                f"Unable to apply parameters:\n{error}"
            )

            return

        self.emit_sequence_changed()

    def _selected_choice(self, key, label):
        value = self._specialized_widgets[key].currentData()
        if not isinstance(value, str) or not value:
            raise ValueError(f"{label} must be selected.")
        return value

    def _selected_measurements(self):
        controls = self._specialized_widgets.get("measurements", {})
        selected = [
            measurement_id
            for measurement_id, checkbox in controls.items()
            if checkbox.isChecked()
        ]
        if not selected:
            raise ValueError("Select at least one measurement.")
        return selected

    @staticmethod
    def _read_number(widget, label):
        content = widget.text().strip()
        if not content:
            raise ValueError(f"{label} is required.")
        value = float(content)
        if not math.isfinite(value):
            raise ValueError(f"{label} must be a finite number.")
        return value

    def _read_profile_controls(self, controls, existing_values):
        values = (
            copy.deepcopy(existing_values)
            if isinstance(existing_values, dict)
            else {}
        )
        for key, field in controls.items():
            if field["optional"] and not field["include"].isChecked():
                values.pop(key, None)
                continue

            widget = field["widget"]
            if field["type"] is str:
                value = widget.currentData()
                if not isinstance(value, str) or not value:
                    raise ValueError(f"{key} must be selected.")
            else:
                value = self._read_number(widget, key)
            values[key] = value

        return values


    def validate_selected_step_parameters(self):

        row = self.step_list.currentRow()

        if row < 0:
            return False, ["No step selected."]

        step = self._sequence["steps"][row]

        step_type = step.get("type")

        schema = self.validator.STEP_SCHEMAS.get(
            step_type
        )

        if schema is None:
            return False, [
                f"Unknown step type: {step_type}"
            ]

        parameters = step.get("parameters", {})

        if not isinstance(parameters, dict):
            return False, [
                "Step parameters must be a dictionary."
            ]

        errors = []

        required = schema.get("required", {})

        for key, expected_type in required.items():

            if key not in parameters:

                errors.append(
                    f"Missing required parameter: {key}"
                )

                continue

            value = parameters[key]

            if not matches_expected_type(value, expected_type):

                errors.append(
                    f"Parameter '{key}' has invalid type."
                )

        optional = schema.get("optional", {})

        for key, value in parameters.items():

            if key in required:
                continue

            if key not in optional:

                errors.append(
                    f"Unknown parameter: {key}"
                )

                continue

            expected_type = optional[key]

            if not matches_expected_type(value, expected_type):

                errors.append(
                    f"Parameter '{key}' has invalid type."
                )

        return not errors, errors

    # ==================================================
    # SEQUENCE API
    # ==================================================

    def set_sequence(self, sequence):

        if not isinstance(sequence, dict):
            raise ValueError(
                "Sequence must be a dictionary."
            )

        steps = sequence.get("steps")

        if not isinstance(steps, list):
            raise ValueError(
                "Sequence steps must be a list."
            )

        self._sequence = copy.deepcopy(sequence)

        self._sequence.setdefault("sequence_id", "")
        self._sequence.setdefault("name", "")
        self._sequence.setdefault("version", 1)

        self.refresh_metadata_fields()
        self.refresh_step_list()

        if self._sequence["steps"]:
            self.step_list.setCurrentRow(0)

        else:
            self.clear_properties()

    def get_sequence(self):

        return copy.deepcopy(self._sequence)

    def refresh_metadata_fields(self):

        self._loading = True

        self.sequence_id_edit.setText(
            str(self._sequence.get("sequence_id", ""))
        )

        self.sequence_name_edit.setText(
            str(self._sequence.get("name", ""))
        )

        try:
            version = int(self._sequence.get("version", 1))
        except (TypeError, ValueError):
            version = 1

        self.sequence_version_spin.setValue(
            max(1, min(version, 999999))
        )

        self._loading = False

    def update_sequence_metadata(self, *args):

        if self._loading:
            return

        self._sequence["sequence_id"] = (
            self.sequence_id_edit.text().strip()
        )

        self._sequence["name"] = (
            self.sequence_name_edit.text().strip()
        )

        self._sequence["version"] = (
            self.sequence_version_spin.value()
        )

        self.emit_sequence_changed()

    # ==================================================
    # STEP LIST
    # ==================================================

    def refresh_step_list(self, selected_row=None):

        self._loading = True

        self.step_list.clear()

        steps = self._sequence.get("steps", [])

        for index, step in enumerate(steps):

            step_name = step.get(
                "name",
                step.get("type", "Unknown Step")
            )

            step_type = step.get(
                "type",
                "unknown"
            )

            enabled = step.get("enabled", True)

            status = "" if enabled else " [Disabled]"

            item = QListWidgetItem(
                f"{index + 1:02d}. {step_name} "
                f"({step_type}){status}"
            )

            self.step_list.addItem(item)

        self._loading = False

        if selected_row is not None and steps:

            selected_row = max(
                0,
                min(selected_row, len(steps) - 1)
            )

            self.step_list.setCurrentRow(
                selected_row
            )

        elif not steps:

            self.clear_properties()

    # ==================================================
    # ADD STEP
    # ==================================================

    def create_default_parameters(self, step_type):

        schema = self.validator.STEP_SCHEMAS.get(
            step_type,
            {}
        )

        parameters = {}

        for key, expected_type in schema.get(
            "required",
            {}
        ).items():

            if isinstance(expected_type, tuple):
                expected_type = expected_type[0]

            if expected_type is str:
                parameters[key] = ""

            elif expected_type is bool:
                parameters[key] = False

            elif expected_type is int:
                parameters[key] = 0

            elif expected_type is float:
                parameters[key] = 0.0

            elif expected_type is dict:
                parameters[key] = {}

            elif expected_type is list:
                parameters[key] = []

            else:
                parameters[key] = None

        return parameters

    def _prepare_instrument_step(self, step_type, parameters):
        if step_type == "instrument_test":
            options = self._instrument_options("test")
            if options:
                instrument_id = options[0][0]
                functions = self._function_options(instrument_id)
                parameters.update({
                    "instrument": instrument_id,
                    "function": functions[0][0] if functions else "",
                    "test_parameters": {},
                })
        elif step_type == "instrument_measurement":
            options = self._instrument_options("measurement")
            if options:
                parameters.update({
                    "instrument": options[0][0],
                    "measurements": [],
                    "duration_s": 5,
                    "sample_interval_s": 1,
                    "element": 1,
                })
        elif step_type == "ac_volt_confirmation":
            supplies = self._instrument_options("ac_supply")
            meters = self._instrument_options("measurement")
            parameters.update({
                "power_supply": supplies[0][0] if supplies else "",
                "power_meter": meters[0][0] if meters else "",
                "measurements": [],
                "element": 1,
                "test_parameters": {
                    "power_supply": {},
                },
            })
        elif step_type in (
            "pcr500m_power_supply",
            "pcr500m_power_supply_off",
        ):
            supplies = self._instrument_options("ac_supply")
            parameters["power_supply"] = (
                supplies[0][0] if supplies else ""
            )
            if step_type == "pcr500m_power_supply":
                parameters["test_parameters"] = {
                    "power_supply": {
                        "voltage_range_V": 270,
                        "output_voltage_V": 230,
                        "frequency_Hz": 50,
                    },
                }

    def _default_step_name(self, step_type, parameters):
        if step_type == "instrument_test":
            instrument_id = parameters.get("instrument")
            entry = self._catalog_entry_for_model_instrument(instrument_id)
            instrument_name = (
                entry.get("name", instrument_id)
                if entry is not None
                else "Instrument"
            )
            function = parameters.get("function")
            function_label = TEST_FUNCTION_SCHEMAS.get(
                function, {}
            ).get("label", function)
            return f"{instrument_name} - {function_label}"

        if step_type == "instrument_measurement":
            instrument_id = parameters.get("instrument")
            entry = self._catalog_entry_for_model_instrument(instrument_id)
            instrument_name = (
                entry.get("name", instrument_id)
                if entry is not None
                else "Instrument"
            )
            return f"{instrument_name} Measurement"

        if step_type == "ac_volt_confirmation":
            supply_id = parameters.get("power_supply")
            meter_id = parameters.get("power_meter")
            supply = self._catalog_entry_for_model_instrument(supply_id)
            meter = self._catalog_entry_for_model_instrument(meter_id)
            supply_name = (
                supply.get("name", supply_id)
                if supply is not None
                else "AC Power Supply"
            )
            meter_name = (
                meter.get("name", meter_id)
                if meter is not None
                else "Power Meter"
            )
            return f"{supply_name} + {meter_name} AC Volt Confirmation"

        if step_type in (
            "pcr500m_power_supply",
            "pcr500m_power_supply_off",
        ):
            supply_id = parameters.get("power_supply")
            supply = self._catalog_entry_for_model_instrument(supply_id)
            supply_name = (
                supply.get("name", supply_id)
                if supply is not None
                else "PCR500M Power Supply"
            )
            action = "ON" if step_type == "pcr500m_power_supply" else "OFF"
            return f"{supply_name} Output {action}"

        return step_type.replace("_", " ").title()

    def _update_step_list_item(self, row):
        if not 0 <= row < len(self._sequence["steps"]):
            return

        step = self._sequence["steps"][row]
        enabled = step.get("enabled", True)
        status = "" if enabled else " [Disabled]"
        item = self.step_list.item(row)
        if item is None:
            return
        item.setText(
            f"{row + 1:02d}. {step.get('name', step.get('type', 'Step'))} "
            f"({step.get('type', 'unknown')}){status}"
        )

    def generate_step_id(self):

        existing_ids = {
            step.get("id")
            for step in self._sequence["steps"]
        }

        number = 1

        while True:

            step_id = f"step_{number:03d}"

            if step_id not in existing_ids:
                return step_id

            number += 1

    def add_step(self):

        step_type = self.step_type_combo.currentData()

        if not self.registry.is_registered(step_type):
            return

        parameters = self.create_default_parameters(step_type)
        self._prepare_instrument_step(step_type, parameters)

        step = {
            "id": self.generate_step_id(),
            "type": step_type,
            "name": self._default_step_name(step_type, parameters),
            "enabled": True,
            "parameters": parameters,
        }

        self._sequence["steps"].append(step)

        row = len(self._sequence["steps"]) - 1

        self.refresh_step_list(row)

        self.emit_sequence_changed()

    # ==================================================
    # DUPLICATE STEP
    # ==================================================

    def duplicate_step(self):

        row = self.step_list.currentRow()

        if row < 0:
            return

        original_step = self._sequence["steps"][row]

        duplicated_step = copy.deepcopy(
            original_step
        )

        # Generate unique ID
        duplicated_step["id"] = self.generate_step_id()

        # Update step name
        original_name = original_step.get(
            "name",
            original_step.get("type", "Unknown Step")
        )

        duplicated_step["name"] = (
            f"{original_name} (Copy)"
        )

        # Insert immediately after original step
        new_row = row + 1

        self._sequence["steps"].insert(
            new_row,
            duplicated_step
        )

        self.refresh_step_list(new_row)

        self.emit_sequence_changed()

    # ==================================================
    # REMOVE STEP
    # ==================================================

    def remove_step(self):

        row = self.step_list.currentRow()

        if row < 0:
            return

        step = self._sequence["steps"][row]

        answer = QMessageBox.question(
            self,
            "Remove Workflow Step",
            f"Remove step '{step.get('name', step.get('id'))}'?"
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self._sequence["steps"].pop(row)

        selected_row = min(
            row,
            len(self._sequence["steps"]) - 1
        )

        self.refresh_step_list(selected_row)

        self.emit_sequence_changed()

    # ==================================================
    # MOVE STEP
    # ==================================================

    def move_step(self, direction):

        row = self.step_list.currentRow()

        if row < 0:
            return

        new_row = row + direction

        if not 0 <= new_row < len(self._sequence["steps"]):
            return

        steps = self._sequence["steps"]

        steps[row], steps[new_row] = (
            steps[new_row],
            steps[row]
        )

        self.refresh_step_list(new_row)

        self.emit_sequence_changed()

    # ==================================================
    # STEP SELECTION
    # ==================================================

    def on_step_selected(self, row):

        if self._loading:
            return

        if row < 0 or row >= len(self._sequence["steps"]):
            self.clear_properties()
            return

        step = self._sequence["steps"][row]

        self._loading = True

        self.step_id_edit.setText(
            str(step.get("id", ""))
        )

        self.step_name_edit.setText(
            str(step.get("name", ""))
        )

        self.step_type_label.setText(
            str(step.get("type", ""))
        )

        self.step_enabled_checkbox.setChecked(
            step.get("enabled", True)
        )

        self._loading = False

        self.set_properties_enabled(True)
        self.build_parameter_form(step)

    # ==================================================
    # UPDATE STEP
    # ==================================================

    def update_selected_step(self, *args):

        if self._loading:
            return

        row = self.step_list.currentRow()

        if row < 0:
            return

        step = self._sequence["steps"][row]

        new_id = self.step_id_edit.text().strip()

        if not new_id:

            QMessageBox.warning(
                self,
                "Invalid Step ID",
                "Step ID cannot be empty."
            )

            self.on_step_selected(row)
            return

        for index, other_step in enumerate(
            self._sequence["steps"]
        ):

            if index != row and other_step.get("id") == new_id:

                QMessageBox.warning(
                    self,
                    "Duplicate Step ID",
                    f"Step ID '{new_id}' already exists."
                )

                self.on_step_selected(row)
                return

        step["id"] = new_id

        step["name"] = (
            self.step_name_edit.text().strip()
        )

        step["enabled"] = (
            self.step_enabled_checkbox.isChecked()
        )

        self.refresh_step_list(row)

        self.emit_sequence_changed()

    # ==================================================
    # PROPERTY HELPERS
    # ==================================================

    def clear_properties(self):

        self._loading = True

        self.step_id_edit.clear()
        self.step_name_edit.clear()
        self.step_type_label.setText("-")
        self.step_enabled_checkbox.setChecked(False)

        self._loading = False

        self.set_properties_enabled(False)
        self.clear_parameter_form()
        self.apply_parameters_button.setEnabled(False)

    def set_properties_enabled(self, enabled):

        self.step_id_edit.setEnabled(enabled)
        self.step_name_edit.setEnabled(enabled)
        self.step_enabled_checkbox.setEnabled(enabled)

        self.duplicate_button.setEnabled(enabled)
        self.remove_button.setEnabled(enabled)
        self.up_button.setEnabled(enabled)
        self.down_button.setEnabled(enabled)

    # ==================================================
    # SIGNAL
    # ==================================================

    def emit_sequence_changed(self):

        self.sequence_changed.emit(
            self.get_sequence()
        )
