import copy

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.instruments.driver_registry import DriverRegistry
from app.services.config_service import ConfigService


class InstrumentConfigurationPage(QWidget):
    """Configure and test global VISA instrument connections."""

    CATALOG_PATH = "global/instrument_catalog.json"

    def __init__(self, parent=None, workflow_is_active=None):
        super().__init__(parent)

        self.workflow_is_active = workflow_is_active
        self.config_service = ConfigService()
        self.driver_registry = DriverRegistry()
        self.catalog_data = {}
        self.current_instrument_id = None
        self.loading_configuration = False
        self.form_dirty = False

        self.build_ui()
        self.refresh_instrument_list()

    def build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        heading = QLabel("Instrument Configuration")
        heading.setObjectName("PageTitle")
        subtitle = QLabel(
            "Configure global VISA connection settings for each instrument."
        )
        subtitle.setObjectName("Muted")
        root.addWidget(heading)
        root.addWidget(subtitle)

        selection_group = QGroupBox("Instrument Selection")
        selection_layout = QFormLayout(selection_group)
        self.instrument_selector = QComboBox()
        self.instrument_selector.currentIndexChanged.connect(
            self.on_instrument_changed
        )
        selection_layout.addRow("Instrument:", self.instrument_selector)
        root.addWidget(selection_group)

        connection_group = QGroupBox("VISA Connection")
        connection_layout = QFormLayout(connection_group)

        self.interface_input = QComboBox()
        self.interface_input.addItems([
            "USB",
            "RS232C",
            "GPIB",
            "TCPIP",
        ])

        self.resource_input = QLineEdit()
        self.resource_input.setPlaceholderText(
            "USB0::...::INSTR, GPIB0::...::INSTR, or ASRL6::INSTR"
        )

        self.backend_input = QLineEdit()
        self.backend_input.setPlaceholderText(
            "Leave empty to use the default VISA backend"
        )

        self.timeout_input = QSpinBox()
        self.timeout_input.setRange(100, 120000)
        self.timeout_input.setSuffix(" ms")

        self.read_termination_input = self.create_termination_selector()
        self.write_termination_input = self.create_termination_selector()

        connection_layout.addRow("Interface:", self.interface_input)
        connection_layout.addRow("VISA Resource:", self.resource_input)
        connection_layout.addRow("VISA Backend:", self.backend_input)
        connection_layout.addRow("Timeout:", self.timeout_input)
        connection_layout.addRow(
            "Read Termination:",
            self.read_termination_input
        )
        connection_layout.addRow(
            "Write Termination:",
            self.write_termination_input
        )
        root.addWidget(connection_group)

        for widget in (
            self.interface_input,
            self.resource_input,
            self.backend_input,
            self.timeout_input,
            self.read_termination_input,
            self.write_termination_input,
        ):
            signal = (
                widget.currentIndexChanged
                if isinstance(widget, QComboBox)
                else widget.valueChanged
                if isinstance(widget, QSpinBox)
                else widget.textChanged
            )
            signal.connect(self.mark_form_dirty)

        actions = QHBoxLayout()
        actions.addStretch()

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh_instrument_list)
        actions.addWidget(self.refresh_button)

        self.test_connection_button = QPushButton("Test Connection")
        self.test_connection_button.clicked.connect(self.test_connection)
        actions.addWidget(self.test_connection_button)

        self.save_button = QPushButton("Save Connection")
        self.save_button.setObjectName("PrimaryButton")
        self.save_button.clicked.connect(self.save_settings)
        actions.addWidget(self.save_button)
        root.addLayout(actions)

        self.status_label = QLabel("Ready.")
        self.status_label.setObjectName("Muted")
        root.addWidget(self.status_label)
        root.addStretch()

    @staticmethod
    def create_termination_selector():
        selector = QComboBox()
        selector.addItem("LF (\\n)", "\n")
        selector.addItem("CRLF (\\r\\n)", "\r\n")
        selector.addItem("CR (\\r)", "\r")
        selector.addItem("None", "")
        return selector

    def mark_form_dirty(self, *args):
        if not self.loading_configuration:
            self.form_dirty = True

    def ensure_configuration_allowed(self):
        if (
            self.workflow_is_active is not None
            and self.workflow_is_active()
        ):
            QMessageBox.warning(
                self,
                "Workflow Running",
                "Connection settings cannot be changed while a test workflow is running."
            )
            return False
        return True

    def confirm_unsaved_changes(self):
        if not self.form_dirty:
            return True

        answer = QMessageBox.question(
            self,
            "Unsaved Changes",
            "Save connection changes before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if answer == QMessageBox.StandardButton.Save:
            return self.save_settings(show_message=False)
        return answer == QMessageBox.StandardButton.Discard

    def refresh_instrument_list(self):
        if not self.confirm_unsaved_changes():
            return

        try:
            catalog_data = self.config_service.load_json(self.CATALOG_PATH)
            if not isinstance(catalog_data, dict):
                raise ValueError(
                    "Global instrument catalog must be an object."
                )

            instruments = catalog_data.get("instruments")
            if not isinstance(instruments, dict):
                raise ValueError(
                    "Global instrument catalog must contain an instruments object."
                )

            previous_id = self.current_instrument_id
            self.loading_configuration = True
            self.instrument_selector.blockSignals(True)
            self.instrument_selector.clear()

            for instrument_id, configuration in instruments.items():
                if not isinstance(configuration, dict):
                    raise ValueError(
                        f"Instrument {instrument_id} configuration must be an object."
                    )
                self.instrument_selector.addItem(
                    configuration.get("name", instrument_id),
                    instrument_id,
                )

            selected_index = self.instrument_selector.findData(previous_id)
            if selected_index < 0 and self.instrument_selector.count():
                selected_index = 0
            self.instrument_selector.setCurrentIndex(selected_index)
            self.instrument_selector.blockSignals(False)

            self.catalog_data = catalog_data
            self.current_instrument_id = (
                self.instrument_selector.currentData()
            )
            if self.current_instrument_id:
                self.load_connection_controls()
            else:
                self.clear_connection_controls()
                self.status_label.setText("No instruments configured.")

        except Exception as error:
            self.instrument_selector.blockSignals(False)
            QMessageBox.critical(
                self,
                "Instrument Configuration Error",
                str(error)
            )
        finally:
            self.loading_configuration = False

    def clear_connection_controls(self):
        self.interface_input.setCurrentIndex(0)
        self.resource_input.clear()
        self.backend_input.clear()
        self.timeout_input.setValue(5000)
        self.read_termination_input.setCurrentIndex(0)
        self.write_termination_input.setCurrentIndex(0)
        self.form_dirty = False

    def on_instrument_changed(self, index):
        if index < 0:
            return

        new_id = self.instrument_selector.itemData(index)
        if new_id == self.current_instrument_id:
            return

        if not self.confirm_unsaved_changes():
            self.loading_configuration = True
            self.instrument_selector.blockSignals(True)
            old_index = self.instrument_selector.findData(
                self.current_instrument_id
            )
            self.instrument_selector.setCurrentIndex(old_index)
            self.instrument_selector.blockSignals(False)
            self.loading_configuration = False
            return

        self.current_instrument_id = new_id
        self.loading_configuration = True
        try:
            self.load_connection_controls()
        finally:
            self.loading_configuration = False

    def current_instrument_configuration(self):
        instruments = self.catalog_data.get("instruments", {})
        configuration = instruments.get(self.current_instrument_id)
        if not isinstance(configuration, dict):
            raise ValueError(
                f"Instrument not found: {self.current_instrument_id}"
            )
        return configuration

    def load_connection_controls(self):
        configuration = self.current_instrument_configuration()
        connection = configuration.get("connection", {})
        if not isinstance(connection, dict):
            raise ValueError("Instrument connection must be an object.")

        interface = str(connection.get("interface", "USB")).upper()
        interface_index = self.interface_input.findText(interface)
        if interface_index < 0:
            raise ValueError(
                f"Unsupported VISA interface: {interface}"
            )

        self.interface_input.setCurrentIndex(interface_index)
        self.resource_input.setText(
            str(connection.get("resource", ""))
        )
        self.backend_input.setText(
            str(connection.get("backend", ""))
        )
        self.timeout_input.setValue(
            int(connection.get("timeout", 5000))
        )
        self.set_termination_value(
            self.read_termination_input,
            connection.get("read_termination", "\n"),
        )
        self.set_termination_value(
            self.write_termination_input,
            connection.get("write_termination", "\n"),
        )
        self.form_dirty = False
        self.status_label.setText(
            f"Loaded connection settings for {self.current_instrument_id}."
        )

    @staticmethod
    def set_termination_value(selector, value):
        index = selector.findData(value)
        if index < 0:
            selector.addItem(f"Custom ({value!r})", value)
            index = selector.count() - 1
        selector.setCurrentIndex(index)

    def save_settings(self, show_message=True):
        if not self.ensure_configuration_allowed():
            return False

        try:
            if not self.current_instrument_id:
                raise ValueError("No instrument is selected.")

            catalog_data = copy.deepcopy(self.catalog_data)
            instruments = catalog_data.get("instruments", {})
            configuration = instruments.get(self.current_instrument_id)
            if not isinstance(configuration, dict):
                raise ValueError(
                    f"Instrument not found: {self.current_instrument_id}"
                )

            connection = configuration.setdefault("connection", {})
            if not isinstance(connection, dict):
                raise ValueError("Instrument connection must be an object.")

            resource = self.resource_input.text().strip()
            if not resource:
                raise ValueError("VISA Resource cannot be empty.")

            connection["interface"] = self.interface_input.currentText()
            connection["resource"] = resource
            connection["backend"] = self.backend_input.text().strip()
            connection["timeout"] = self.timeout_input.value()
            connection["read_termination"] = (
                self.read_termination_input.currentData()
            )
            connection["write_termination"] = (
                self.write_termination_input.currentData()
            )
            connection.pop("port", None)
            connection.pop("baudrate", None)

            self.config_service.save_json(
                self.CATALOG_PATH,
                catalog_data,
            )
            self.catalog_data = catalog_data
            self.form_dirty = False
            self.status_label.setText(
                f"Connection settings saved for {self.current_instrument_id}."
            )

            if show_message:
                QMessageBox.information(
                    self,
                    "Connection Settings Saved",
                    "VISA connection settings saved successfully."
                )
            return True

        except Exception as error:
            if show_message:
                QMessageBox.critical(
                    self,
                    "Connection Settings Save Error",
                    str(error)
                )
            return False

    def test_connection(self):
        if not self.ensure_configuration_allowed():
            return
        if not self.save_settings(show_message=False):
            return

        instrument = None
        error = None
        identity = None

        try:
            configuration = self.current_instrument_configuration()
            instrument = self.driver_registry.create(
                configuration.get("driver"),
                configuration,
            )
            connected = instrument.connect()
            if connected is False:
                raise RuntimeError("Instrument connection was not established.")

            identify = getattr(instrument, "identify", None)
            identity = (
                identify()
                if callable(identify)
                else "Connected (no identification command available)"
            )

        except Exception as exception:
            error = exception

        finally:
            if instrument is not None and getattr(instrument, "connected", False):
                try:
                    instrument.disconnect()
                except Exception as disconnect_error:
                    if error is None:
                        error = RuntimeError(
                            f"Connection test succeeded, but disconnect failed: "
                            f"{disconnect_error}"
                        )
                    else:
                        error = RuntimeError(
                            f"{error}. Disconnect also failed: {disconnect_error}"
                        )

        if error is not None:
            QMessageBox.critical(
                self,
                "Connection Failed",
                str(error),
            )
            return

        QMessageBox.information(
            self,
            "Connection Successful",
            f'{self.current_instrument_configuration().get("name", self.current_instrument_id)} '
            f"connected successfully.\n\nIdentification:\n{identity}",
        )
