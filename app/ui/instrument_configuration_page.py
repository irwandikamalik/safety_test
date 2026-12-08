import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.instruments.driver_registry import DriverRegistry
from app.instruments.simulation_instrument import SimulationInstrument
from app.services.config_service import ConfigService
from app.services.model_service import ModelService
from app.ui.instrument_config.json_panel import InstrumentJsonPanel
from app.ui.instrument_config.parameter_forms import ParameterFormsHelper
from app.ui.instrument_config.pcr_panel import PCR500MControlPanel


class InstrumentConfigurationPage(QWidget):
    """UI page for global instrument connections and model-specific settings."""

    CATALOG_PATH = "global/instrument_catalog.json"

    TEST_FUNCTION_LABELS = {
        "acw": "ACW — AC Hipot Test",
        "ecac": "ECAC — Ground Bond Test (AC)",
        "ecdc": "ECDC — Ground Bond Test (DC)",
    }

    def parameter_configuration_path(self):
        if not self.current_model_id:
            raise ValueError("No model selected.")
        return f"models/{self.current_model_id}/parameters.json"

    def model_configuration_path(self):
        if not self.current_model_id:
            raise ValueError("No model selected.")
        return f"models/{self.current_model_id}/instruments.json"

    def __init__(self, parent=None, workflow_is_active=None):
        super().__init__(parent)

        self.workflow_is_active = workflow_is_active
        self.service = ConfigService()
        self.model_service = ModelService()
        self.driver_registry = DriverRegistry()

        self.measurement_checks = {}
        self.function_checks = {}
        self.parameter_form_dirty = False
        self.current_instrument_id = None
        self.current_model_id = None
        self.loading_configuration = False
        self.form_dirty = False

        self.build_ui()
        self.load_configuration()

    # ==========================================
    # USER INTERFACE
    # ==========================================

    def build_ui(self):
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        scroll_area = QScrollArea()
        scroll_area.setObjectName("InstrumentConfigurationScrollArea")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        content_widget = QWidget()
        content_widget.setObjectName("InstrumentConfigurationContent")

        root = QVBoxLayout(content_widget)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        heading = QLabel("Instrument Configuration")
        heading.setObjectName("PageTitle")
        subtitle = QLabel(
            "Manage global instrument connections and "
            "model-specific measurement settings."
        )
        subtitle.setObjectName("Muted")
        root.addWidget(heading)
        root.addWidget(subtitle)

        root.addWidget(self._build_model_selector_group())
        root.addWidget(self._build_instrument_selector_group())
        root.addWidget(self._build_connection_group())

        self.pcr_panel = PCR500MControlPanel(self)
        self.pcr_group = self.pcr_panel.group
        self.pcr_voltage_range_input = self.pcr_panel.voltage_range_input
        self.pcr_voltage_input = self.pcr_panel.voltage_input
        self.pcr_frequency_input = self.pcr_panel.frequency_input
        self.pcr_status_label = self.pcr_panel.status_label
        self.pcr_connect_button = self.pcr_panel.connect_button
        self.pcr_apply_button = self.pcr_panel.apply_button
        self.pcr_read_button = self.pcr_panel.read_button
        self.pcr_disconnect_button = self.pcr_panel.disconnect_button
        root.addWidget(self.pcr_group)

        root.addWidget(self._build_model_settings_group())
        root.addLayout(self._build_action_buttons())
        root.addWidget(self._build_result_group(), 2)

        self.json_panel = InstrumentJsonPanel(self)
        self.json_tabs = self.json_panel.tabs
        self.catalog_editor = self.json_panel.catalog_editor
        self.model_editor = self.json_panel.model_editor
        self.parameter_editor = self.json_panel.parameter_editor
        root.addWidget(self.json_panel.group, 3)

        scroll_area.setWidget(content_widget)
        page_layout.addWidget(scroll_area)

    def _build_model_selector_group(self):
        group = QGroupBox("Model Selection")
        layout = QFormLayout(group)
        self.model_selector = QComboBox()
        self.model_selector.currentIndexChanged.connect(self.on_model_changed)
        layout.addRow("Available Model:", self.model_selector)
        return group

    def _build_instrument_selector_group(self):
        group = QGroupBox("Instrument Selection")
        layout = QFormLayout(group)
        self.instrument_selector = QComboBox()
        self.instrument_selector.currentIndexChanged.connect(
            self.on_instrument_changed
        )
        layout.addRow("Available Instrument:", self.instrument_selector)
        return group

    def _build_connection_group(self):
        self.connection_group = QGroupBox("Global Connection Configuration")
        layout = QFormLayout(self.connection_group)

        self.interface_input = QComboBox()
        self.interface_input.addItems(["USB", "RS232C", "SERIAL", "GPIB", "TCPIP"])
        self.interface_input.currentTextChanged.connect(self.on_interface_changed)

        self.resource_input = QLineEdit()
        self.resource_input.setPlaceholderText(
            "USB0::...::INSTR or GPIB0::...::INSTR"
        )

        self.port_input = QLineEdit()
        self.port_input.setPlaceholderText("COM4")

        self.baudrate_input = QSpinBox()
        self.baudrate_input.setRange(300, 2000000)
        self.baudrate_input.setValue(19200)

        self.timeout_input = QSpinBox()
        self.timeout_input.setRange(100, 120000)
        self.timeout_input.setValue(5000)
        self.timeout_input.setSuffix(" ms")

        self.interface_input.currentTextChanged.connect(self.mark_form_dirty)
        self.resource_input.textChanged.connect(self.mark_form_dirty)
        self.port_input.textChanged.connect(self.mark_form_dirty)
        self.baudrate_input.valueChanged.connect(self.mark_form_dirty)
        self.timeout_input.valueChanged.connect(self.mark_form_dirty)

        layout.addRow("Interface:", self.interface_input)
        layout.addRow("VISA Resource:", self.resource_input)
        layout.addRow("Serial Port:", self.port_input)
        layout.addRow("Baudrate:", self.baudrate_input)
        layout.addRow("Timeout:", self.timeout_input)
        return self.connection_group

    def _build_model_settings_group(self):
        self.model_group = QGroupBox("Model Measurement Configuration")
        model_layout = QVBoxLayout(self.model_group)

        self.element_input = QSpinBox()
        self.element_input.setRange(1, 3)
        self.element_input.setValue(1)
        self.element_input.valueChanged.connect(self.mark_form_dirty)

        element_layout = QFormLayout()
        element_layout.addRow("Measurement Element:", self.element_input)
        model_layout.addLayout(element_layout)

        self.function_group = QGroupBox("Available Test Functions")
        self.function_container = QVBoxLayout(self.function_group)
        model_layout.addWidget(self.function_group)

        self.measurement_group = QGroupBox("Available Measurements")
        self.measurement_container = QVBoxLayout(self.measurement_group)
        model_layout.addWidget(self.measurement_group)

        self.parameter_group = QGroupBox("Test Parameter Configuration")
        parameter_layout = QVBoxLayout(self.parameter_group)
        self.parameter_helper = ParameterFormsHelper(self.mark_parameter_dirty)
        self.parameter_tabs = self.parameter_helper.parameter_tabs
        self.parameter_inputs = self.parameter_helper.parameter_inputs
        self.parameter_focus_order = self.parameter_helper.parameter_focus_order
        parameter_layout.addWidget(self.parameter_tabs)
        model_layout.addWidget(self.parameter_group)

        return self.model_group

    def _build_action_buttons(self):
        action_layout = QHBoxLayout()

        self.save_button = QPushButton("Save Settings")
        self.save_button.setObjectName("PrimaryButton")
        self.connection_button = QPushButton("Test Connection")
        self.read_button = QPushButton("Read Measurement")
        self.simulation_button = QPushButton("Simulation Preview")

        self.save_button.clicked.connect(lambda: self.save_settings())
        self.connection_button.clicked.connect(self.test_connection)
        self.read_button.clicked.connect(self.read_measurement)
        self.simulation_button.clicked.connect(self.simulation_preview)

        action_layout.addWidget(self.save_button)
        action_layout.addWidget(self.connection_button)
        action_layout.addWidget(self.read_button)
        action_layout.addWidget(self.simulation_button)
        return action_layout

    def _build_result_group(self):
        result_group = QGroupBox("Measurement Results")
        result_layout = QVBoxLayout(result_group)

        self.result_table = QTableWidget(0, 3)
        self.result_table.setMinimumHeight(400)
        self.result_table.setHorizontalHeaderLabels(
            ["Measurement", "Value", "Unit"]
        )
        self.result_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        self.result_table.setEditTriggers(QTableWidget.NoEditTriggers)
        result_layout.addWidget(self.result_table)
        return result_group

    def on_interface_changed(self, interface):
        interface = interface.upper()
        is_serial = interface in ("SERIAL", "RS232C")
        self.port_input.setEnabled(interface == "SERIAL")
        self.baudrate_input.setEnabled(is_serial)
        self.resource_input.setEnabled(interface != "SERIAL")

    # ==========================================
    # PCR500M DELEGATES
    # ==========================================

    def create_pcr_instrument(self):
        return self.pcr_panel.create_instrument()

    def get_pcr_parameters(self):
        return self.pcr_panel.get_parameters()

    def pcr_connect_and_identify(self):
        self.pcr_panel.connect_and_identify()

    def pcr_apply_configuration(self):
        self.pcr_panel.apply_configuration()

    def pcr_read_configuration(self):
        self.pcr_panel.read_configuration()

    def pcr_disconnect(self):
        self.pcr_panel.disconnect()

    def display_pcr_configuration(self, result):
        self.pcr_panel.display_configuration(result)

    # ==========================================
    # MODEL SELECTION
    # ==========================================

    def load_model_list(self):
        models = self.model_service.discover_models()
        self.model_selector.blockSignals(True)
        self.model_selector.clear()
        for model in models:
            self.model_selector.addItem(
                f"{model['model_id']} - {model['model_name']}",
                model["model_id"],
            )
        if models:
            self.model_selector.setCurrentIndex(0)
        self.model_selector.blockSignals(False)

        if not models:
            self.current_model_id = None
            QMessageBox.warning(
                self, "No Models Found", "No model configuration was found."
            )
            return

        self.current_model_id = self.model_selector.currentData()

    def refresh_model_list(self):
        models = self.model_service.discover_models()
        previous_model_id = self.current_model_id

        self.model_selector.blockSignals(True)
        self.model_selector.clear()
        for model in models:
            self.model_selector.addItem(
                f"{model['model_id']} - {model['model_name']}",
                model["model_id"],
            )

        if not models:
            self.model_selector.blockSignals(False)
            QMessageBox.warning(
                self, "No Models Found", "No model configuration was found."
            )
            return

        selected_index = self.model_selector.findData(previous_model_id)
        if selected_index < 0:
            selected_index = 0
        self.model_selector.setCurrentIndex(selected_index)
        self.model_selector.blockSignals(False)

        selected_model_id = self.model_selector.currentData()
        if selected_model_id == previous_model_id:
            return

        if not self.confirm_model_switch():
            self.model_selector.blockSignals(True)
            previous_index = self.model_selector.findData(previous_model_id)
            if previous_index >= 0:
                self.model_selector.setCurrentIndex(previous_index)
            self.model_selector.blockSignals(False)
            return

        self.current_model_id = selected_model_id
        self.load_model_configuration()

    def on_model_changed(self, index):
        if index < 0:
            return

        new_model_id = self.model_selector.currentData()
        if new_model_id == self.current_model_id:
            return

        if not self.confirm_model_switch():
            self.model_selector.blockSignals(True)
            previous_index = self.model_selector.findData(self.current_model_id)
            self.model_selector.setCurrentIndex(previous_index)
            self.model_selector.blockSignals(False)
            return

        self.current_model_id = new_model_id
        self.load_model_configuration()

    def confirm_model_switch(self):
        has_unsaved_changes = (
            self.catalog_editor.document().isModified()
            or self.model_editor.document().isModified()
            or self.parameter_editor.document().isModified()
            or self.form_dirty
        )
        if not has_unsaved_changes:
            return True

        answer = QMessageBox.question(
            self,
            "Unsaved Changes",
            "There are unsaved configuration changes.\n\n"
            "Do you want to save before switching models?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if answer == QMessageBox.Save:
            return self.save_settings(show_message=False)
        return answer == QMessageBox.Discard

    def load_model_configuration(self):
        try:
            self.loading_configuration = True
            self.model_editor.setPlainText(
                self.service.read_config(self.model_configuration_path())
            )
            self.model_editor.document().setModified(False)

            parameter_text = self.service.read_config(
                self.parameter_configuration_path()
            )
            self.parameter_editor.setPlainText(parameter_text)
            self.parameter_editor.document().setModified(False)

            self.load_parameter_controls(json.loads(parameter_text))
            self.json_tabs.setTabText(1, f"{self.current_model_id} Mapping")
            self.model_group.setTitle(
                f"{self.current_model_id} Measurement Configuration"
            )

            self.refresh_instrument_list()
            self.form_dirty = False
            self.parameter_form_dirty = False
        except Exception as error:
            QMessageBox.critical(
                self, "Model Configuration Error", str(error)
            )
        finally:
            self.loading_configuration = False

    # ==========================================
    # JSON CONFIGURATION ACCESS
    # ==========================================

    def get_catalog_data(self):
        return json.loads(self.catalog_editor.toPlainText())

    def get_model_data(self):
        return json.loads(self.model_editor.toPlainText())

    def get_catalog_entries(self):
        instruments = self.get_catalog_data().get("instruments", {})
        if not isinstance(instruments, dict):
            raise ValueError("Global instrument catalog must be an object.")
        return instruments

    def get_model_instruments(self):
        instruments = self.get_model_data().get("instruments", {})
        if not isinstance(instruments, dict):
            raise ValueError("Model instruments must be an object.")
        return instruments

    def get_model_entry(self, catalog_id):
        for instrument_id, entry in self.get_model_instruments().items():
            if isinstance(entry, dict) and entry.get("catalog_id") == catalog_id:
                return instrument_id, entry
        return None, None

    def load_configuration(self):
        try:
            self.loading_configuration = True
            self.catalog_editor.setPlainText(
                self.service.read_config(self.CATALOG_PATH)
            )
            self.catalog_editor.document().setModified(False)
            self.loading_configuration = False

            self.load_model_list()
            if self.current_model_id:
                self.load_model_configuration()
        except Exception as error:
            self.loading_configuration = False
            QMessageBox.critical(self, "Configuration Error", str(error))

    # ==========================================
    # INSTRUMENT SELECTION
    # ==========================================

    def refresh_instrument_list(self):
        self.instrument_selector.blockSignals(True)
        self.instrument_selector.clear()
        for catalog_id, configuration in self.get_catalog_entries().items():
            self.instrument_selector.addItem(
                configuration.get("name", catalog_id), catalog_id
            )
        self.instrument_selector.blockSignals(False)

        if self.instrument_selector.count():
            self.instrument_selector.setCurrentIndex(0)
            self.on_instrument_changed(0)

    def current_catalog_id(self):
        return self.instrument_selector.currentData()

    def current_instrument_configuration(self):
        catalog_id = self.current_catalog_id()
        if not catalog_id:
            raise ValueError("No instrument selected.")
        catalog = self.get_catalog_entries().get(catalog_id)
        if not isinstance(catalog, dict):
            raise ValueError(f"Instrument not found: {catalog_id}")
        return catalog_id, catalog

    def on_instrument_changed(self, index):
        if index < 0:
            return

        try:
            catalog_id, catalog = self.current_instrument_configuration()
            self.current_instrument_id = catalog_id

            is_pcr500m = catalog_id == "kikusui_pcr500m"
            self.pcr_group.setVisible(is_pcr500m)
            self.connection_button.setVisible(not is_pcr500m)
            self.read_button.setVisible(not is_pcr500m)
            self.simulation_button.setVisible(not is_pcr500m)
            self.pcr_panel.reset_controls()

            self.loading_configuration = True
            self.refresh_connection_controls(catalog)
            self.refresh_measurement_controls(catalog_id, catalog)
            self.loading_configuration = False

            self.form_dirty = False
            self.result_table.setRowCount(0)

            driver = catalog.get("driver", "")
            self.connection_button.setEnabled(
                driver in self.driver_registry.available_drivers()
                and driver != "simulation"
            )
            self.read_button.setEnabled(driver == "generic_scpi")
        except Exception as error:
            self.loading_configuration = False
            QMessageBox.warning(self, "Instrument Configuration", str(error))

    # ==========================================
    # GLOBAL CONNECTION SETTINGS
    # ==========================================

    def refresh_connection_controls(self, catalog):
        connection = catalog.get("connection", {})
        interface = connection.get("interface", "USB").upper()

        index = self.interface_input.findText(interface)
        if index >= 0:
            self.interface_input.setCurrentIndex(index)

        self.resource_input.setText(connection.get("resource", ""))
        self.port_input.setText(connection.get("port", ""))
        self.baudrate_input.setValue(
            int(connection.get("baud_rate", connection.get("baudrate", 19200)))
        )
        self.timeout_input.setValue(int(connection.get("timeout", 5000)))
        self.on_interface_changed(interface)

    def mark_form_dirty(self, *args):
        if not self.loading_configuration:
            self.form_dirty = True

    def mark_parameter_dirty(self, *args):
        if self.loading_configuration:
            return
        self.parameter_form_dirty = True
        self.form_dirty = True

    # ==========================================
    # MODEL MEASUREMENT SETTINGS
    # ==========================================

    def _clear_layout_widgets(self, layout, store):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        store.clear()

    def clear_function_controls(self):
        self._clear_layout_widgets(self.function_container, self.function_checks)

    def clear_measurement_controls(self):
        self._clear_layout_widgets(
            self.measurement_container, self.measurement_checks
        )

    def refresh_measurement_controls(self, catalog_id, catalog):
        self.clear_function_controls()
        self.clear_measurement_controls()

        _, model_entry = self.get_model_entry(catalog_id)
        enabled = model_entry is not None and model_entry.get("enabled") is True
        self.model_group.setEnabled(enabled)

        if not enabled:
            self.function_group.setVisible(False)
            self.measurement_group.setVisible(False)
            self.measurement_container.addWidget(
                QLabel(
                    f"This instrument is not enabled for {self.current_model_id}."
                )
            )
            self.parameter_group.setVisible(False)
            return

        overrides = model_entry.get("overrides", {})
        self.element_input.setValue(int(overrides.get("element", 1)))

        supported_functions = catalog.get("supported_functions", [])
        available_functions = [
            function_id
            for function_id in self.TEST_FUNCTION_LABELS
            if function_id in supported_functions
        ]
        selected_functions = overrides.get(
            "selected_functions", available_functions
        )

        self.function_group.setVisible(bool(available_functions))
        self.parameter_group.setVisible(bool(available_functions))

        for function_id in available_functions:
            checkbox = QCheckBox(self.TEST_FUNCTION_LABELS[function_id])
            checkbox.setChecked(function_id in selected_functions)
            checkbox.toggled.connect(self.mark_form_dirty)
            self.function_container.addWidget(checkbox)
            self.function_checks[function_id] = checkbox

        definitions = catalog.get("measurements", {})
        selected_measurements = overrides.get(
            "selected_measurements", list(definitions.keys())
        )
        self.measurement_group.setVisible(bool(definitions))

        for measurement_id, definition in definitions.items():
            name = definition.get("name", measurement_id)
            unit = definition.get("unit", "")
            checkbox = QCheckBox(f"{name} ({unit})")
            checkbox.setChecked(measurement_id in selected_measurements)
            checkbox.toggled.connect(self.mark_form_dirty)
            self.measurement_container.addWidget(checkbox)
            self.measurement_checks[measurement_id] = checkbox

        if not available_functions and not definitions:
            self.measurement_group.setVisible(True)
            self.measurement_container.addWidget(
                QLabel(
                    "No measurement or test function definitions available for this instrument."
                )
            )

    def selected_functions(self):
        return [
            function_id
            for function_id, checkbox in self.function_checks.items()
            if checkbox.isChecked()
        ]

    def selected_measurements(self):
        return [
            measurement_id
            for measurement_id, checkbox in self.measurement_checks.items()
            if checkbox.isChecked()
        ]

    # ==========================================
    # SAVE CONFIGURATION
    # ==========================================

    def update_global_connection(self, catalog):
        connection = catalog.setdefault("connection", {})
        interface = self.interface_input.currentText().upper()
        connection["interface"] = interface
        connection["timeout"] = self.timeout_input.value()

        if interface == "SERIAL":
            port = self.port_input.text().strip()
            if not port:
                raise ValueError("Serial port cannot be empty.")
            connection["port"] = port
            connection["baudrate"] = self.baudrate_input.value()
            connection.pop("resource", None)
        else:
            resource = self.resource_input.text().strip()
            if not resource:
                raise ValueError("VISA Resource cannot be empty.")
            connection["resource"] = resource
            if interface == "RS232C":
                connection["baud_rate"] = self.baudrate_input.value()
            connection.pop("port", None)
            connection.pop("baudrate", None)

    def update_model_measurements(self, catalog_id, model_data):
        instruments = model_data.setdefault("instruments", {})
        model_entry = next(
            (
                entry
                for entry in instruments.values()
                if isinstance(entry, dict) and entry.get("catalog_id") == catalog_id
            ),
            None,
        )
        if model_entry is None:
            raise ValueError(
                f"Instrument {catalog_id} is not mapped to {self.current_model_id}."
            )

        catalog = self.get_catalog_data().get("instruments", {}).get(catalog_id, {})
        definitions = catalog.get("measurements", {})
        supported_functions = catalog.get("supported_functions", [])
        overrides = model_entry.setdefault("overrides", {})

        available_functions = [
            function_id
            for function_id in self.TEST_FUNCTION_LABELS
            if function_id in supported_functions
        ]
        if available_functions:
            overrides["selected_functions"] = self.selected_functions()

        if definitions:
            selected = self.selected_measurements()
            if not selected:
                raise ValueError("Select at least one measurement.")
            overrides["selected_measurements"] = selected
            overrides["element"] = self.element_input.value()

    def save_settings(self, show_message=True):
        try:
            catalog_id, catalog = self.current_instrument_configuration()
            catalog_data = self.get_catalog_data()
            model_data = self.get_model_data()
            parameter_data = json.loads(self.parameter_editor.toPlainText())
            if not isinstance(parameter_data, dict):
                raise ValueError(
                    "Parameter configuration must be a JSON object."
                )

            self.update_global_connection(catalog)
            self.update_model_measurements(catalog_id, model_data)
            if self.parameter_form_dirty:
                self.collect_parameter_controls(parameter_data)

            catalog_data["instruments"][catalog_id] = catalog

            catalog_text = json.dumps(catalog_data, indent=4, ensure_ascii=False)
            model_text = json.dumps(model_data, indent=4, ensure_ascii=False)
            parameter_text = json.dumps(parameter_data, indent=4, ensure_ascii=False)

            self.service.save_config(self.CATALOG_PATH, catalog_text)
            self.service.save_config(self.model_configuration_path(), model_text)
            self.service.save_config(
                self.parameter_configuration_path(), parameter_text
            )

            for editor, text in (
                (self.catalog_editor, catalog_text),
                (self.model_editor, model_text),
                (self.parameter_editor, parameter_text),
            ):
                editor.setPlainText(text)
                editor.document().setModified(False)

            self.form_dirty = False
            self.parameter_form_dirty = False

            if show_message:
                QMessageBox.information(
                    self,
                    "Configuration Saved",
                    "Global, model mapping, and test parameter "
                    "configurations saved successfully.",
                )
            return True
        except Exception as error:
            if show_message:
                QMessageBox.critical(self, "Save Error", str(error))
            return False

    # ==========================================
    # HARDWARE DIAGNOSTICS & SIMULATION
    # ==========================================

    def build_driver_configuration(self):
        catalog_id, catalog = self.current_instrument_configuration()
        configuration = dict(catalog)
        _, model_entry = self.get_model_entry(catalog_id)
        if model_entry is not None:
            overrides = model_entry.get("overrides", {})
            configuration["selected_measurements"] = overrides.get(
                "selected_measurements", []
            )
            configuration["element"] = overrides.get("element", 1)
        return configuration

    def test_connection(self):
        if not self.save_settings(show_message=False):
            return

        instrument = None
        try:
            configuration = self.build_driver_configuration()
            instrument = self.driver_registry.create(
                configuration.get("driver"), configuration
            )
            instrument.connect()
            identity = (
                instrument.identify()
                if hasattr(instrument, "identify")
                else "Simulation Instrument (No physical connection)"
            )
            expected_name = configuration.get("name", "Instrument")
            QMessageBox.information(
                self,
                "Connection Successful",
                f"{expected_name} connected successfully.\n\nIdentification:\n{identity}",
            )
        except Exception as error:
            QMessageBox.critical(self, "Connection Failed", str(error))
        finally:
            if instrument is not None:
                try:
                    instrument.disconnect()
                except Exception:
                    pass

    def read_measurement(self):
        if not self.save_settings(show_message=False):
            return

        instrument = None
        try:
            configuration = self.build_driver_configuration()
            driver_id = configuration.get("driver")
            if driver_id != "generic_scpi":
                raise ValueError(
                    "Measurement reading is not supported by this instrument driver."
                )

            selected = configuration.get("selected_measurements", [])
            if not selected:
                raise ValueError("No measurements selected.")

            instrument = self.driver_registry.create(driver_id, configuration)
            instrument.connect()
            result = instrument.read_measurements({
                "measurements": [
                    {
                        "id": measurement_id,
                        **configuration["measurements"][measurement_id],
                    }
                    for measurement_id in selected
                ],
                "element": configuration.get("element", 1),
            })
            self.display_measurements(result)
        except Exception as error:
            QMessageBox.critical(self, "Measurement Error", str(error))
        finally:
            if instrument is not None:
                try:
                    instrument.disconnect()
                except Exception:
                    pass

    def simulation_preview(self):
        try:
            if not self.save_settings(show_message=False):
                return

            configuration = self.build_driver_configuration()
            selected = configuration.get("selected_measurements", [])
            definitions = configuration.get("measurements", {})
            measurement_list = []
            for measurement_id in selected:
                definition = definitions.get(measurement_id)
                if definition is None:
                    raise ValueError(f"Unknown measurement: {measurement_id}")
                measurement_list.append({"id": measurement_id, **definition})

            if not measurement_list:
                raise ValueError("No measurement definitions selected.")

            instrument = SimulationInstrument(configuration)
            instrument.connect()
            try:
                result = instrument.read_measurements(
                    {"measurements": measurement_list}
                )
            finally:
                instrument.disconnect()

            self.display_measurements(result)
        except Exception as error:
            QMessageBox.critical(self, "Simulation Error", str(error))

    def display_measurements(self, result):
        measurements = result.get("measurements", {})
        self.result_table.setRowCount(len(measurements))
        for row, (measurement_id, data) in enumerate(measurements.items()):
            name = measurement_id.replace("_", " ").title()
            self.result_table.setItem(row, 0, QTableWidgetItem(name))
            self.result_table.setItem(row, 1, QTableWidgetItem(str(data.get("value"))))
            self.result_table.setItem(row, 2, QTableWidgetItem(data.get("unit", "")))
        self.result_table.resizeRowsToContents()

    # ==========================================
    # JSON & PARAMETER FORM DELEGATES
    # ==========================================

    def current_editor(self):
        return self.json_panel.current_editor()

    def format_json(self):
        self.json_panel.format_json()

    def validate_json(self):
        self.json_panel.validate_json()

    def save_editor(self, editor, path):
        return self.json_panel.save_editor(editor, path)

    def save_json(self):
        self.json_panel.save_json()

    def focus_next_parameter(self, current_widget):
        self.parameter_helper.focus_next_parameter(current_widget)

    def load_parameter_controls(self, parameter_data):
        self.parameter_helper.load(parameter_data)
        self.parameter_form_dirty = False

    def collect_parameter_controls(self, parameter_data):
        return self.parameter_helper.collect(parameter_data)

    def validate_parameter_group(self, function_id, parameters):
        self.parameter_helper.validate_group(function_id, parameters)
