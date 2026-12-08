import json

from PySide6.QtCore import QLocale
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.instruments.simulation_instrument import SimulationInstrument
from app.services.logging_service import LoggingService


class PCR500MControlPanel:
    """Builds and manages the Kikusui PCR500M manual configuration panel."""

    def __init__(self, page):
        self.page = page
        self.logger = LoggingService()
        self.group = QGroupBox("Kikusui PCR500M - AC Power Supply")

        layout = QVBoxLayout(self.group)
        form = QFormLayout()

        self.voltage_range_input = QComboBox()
        self.voltage_range_input.addItem("270 V", 270.0)

        self.voltage_input = QLineEdit("230.0")
        self.frequency_input = QLineEdit("50.0")

        for widget in (self.voltage_input, self.frequency_input):
            validator = QDoubleValidator(0.0, 1000.0, 2, widget)
            validator.setLocale(QLocale(QLocale.Language.English))
            widget.setValidator(validator)

        form.addRow("Voltage Range:", self.voltage_range_input)
        form.addRow("Output Voltage (V):", self.voltage_input)
        form.addRow("Frequency (Hz):", self.frequency_input)
        layout.addLayout(form)

        self.status_label = QLabel("Status: Not Connected")
        self.status_label.setObjectName("Muted")
        layout.addWidget(self.status_label)

        button_layout = QHBoxLayout()
        self.connect_button = QPushButton("Connect & Identify")
        self.apply_button = QPushButton("Apply Configuration")
        self.read_button = QPushButton("Read Configuration")
        self.disconnect_button = QPushButton("Disconnect")

        self.connect_button.clicked.connect(self.connect_and_identify)
        self.apply_button.clicked.connect(self.apply_configuration)
        self.read_button.clicked.connect(self.read_configuration)
        self.disconnect_button.clicked.connect(self.disconnect)

        for button in (
            self.connect_button,
            self.apply_button,
            self.read_button,
            self.disconnect_button,
        ):
            button_layout.addWidget(button)

        layout.addLayout(button_layout)
        self.group.setVisible(False)

    def reset_controls(self):
        self.apply_button.setEnabled(False)
        self.read_button.setEnabled(False)
        self.disconnect_button.setEnabled(False)
        self.voltage_range_input.setCurrentIndex(
            self.voltage_range_input.findData(270.0)
        )
        self.voltage_input.setText("230.0")
        self.frequency_input.setText("50.0")
        self.status_label.setText("Status: Not Connected")

    def require_workflow_idle(self):
        workflow_is_active = self.page.workflow_is_active
        if not callable(workflow_is_active):
            raise RuntimeError(
                "Cannot verify workflow status. "
                "PCR500M access is blocked for safety."
            )

        try:
            workflow_active = bool(workflow_is_active())
        except Exception as error:
            raise RuntimeError(
                "Failed to verify workflow status. "
                "PCR500M access is blocked for safety."
            ) from error

        if workflow_active:
            raise RuntimeError(
                "PCR500M access is blocked while the "
                "production workflow is active.\n\n"
                "Please finish or stop the workflow "
                "before accessing PCR500M configuration."
            )

    def create_instrument(self):
        self.require_workflow_idle()
        configuration = self.page.build_driver_configuration()

        if configuration.get("driver") != "kikusui_pcr500m":
            raise ValueError("Selected instrument is not Kikusui PCR500M.")

        application_config = json.loads(
            self.page.service.read_config("global/application.json")
        )
        application_mode = application_config.get("application_mode", "SIMULATION")

        if application_mode == "SIMULATION":
            return SimulationInstrument(configuration)

        if application_mode == "HARDWARE":
            if application_config.get("allow_hardware_mode") is not True:
                raise RuntimeError(
                    "Hardware mode is disabled by application policy."
                )
            return self.page.driver_registry.create("kikusui_pcr500m", configuration)

        raise ValueError(f"Invalid application mode: {application_mode}")

    def get_parameters(self):
        voltage_text = self.voltage_input.text().strip()
        frequency_text = self.frequency_input.text().strip()
        if not voltage_text or not frequency_text:
            raise ValueError("Voltage and frequency cannot be empty.")

        voltage = float(voltage_text)
        frequency = float(frequency_text)

        if not 0 < voltage <= 275:
            raise ValueError(
                "Output voltage must be greater than 0 and not exceed 275 V."
            )
        if not 40 <= frequency <= 500:
            raise ValueError("Frequency must be between 40 and 500 Hz.")

        return {
            "voltage_range_V": float(self.voltage_range_input.currentData()),
            "output_voltage_V": voltage,
            "frequency_Hz": frequency,
        }

    def connect_and_identify(self):
        try:
            self.require_workflow_idle()
        except Exception as error:
            QMessageBox.warning(self.page, "PCR500M Access Blocked", str(error))
            return

        if not self.page.save_settings(show_message=False):
            return

        instrument = None
        try:
            instrument = self.create_instrument()
            instrument.connect()
            identity = (
                instrument.identify()
                if hasattr(instrument, "identify")
                else "Simulation Instrument - Kikusui PCR500M profile"
            )
            self.status_label.setText(f"Status: Connection Verified - {identity}")
            self.apply_button.setEnabled(True)
            self.read_button.setEnabled(True)
            QMessageBox.information(
                self.page,
                "PCR500M Connection",
                f"Connection successful.\n\n{identity}",
            )
        except Exception as error:
            self.status_label.setText("Status: Connection Failed")
            self.apply_button.setEnabled(False)
            self.read_button.setEnabled(False)
            QMessageBox.critical(
                self.page, "PCR500M Connection Failed", str(error)
            )
        finally:
            self._safe_disconnect(instrument)

    def apply_configuration(self):
        try:
            self.require_workflow_idle()
        except Exception as error:
            QMessageBox.warning(self.page, "PCR500M Access Blocked", str(error))
            return

        if not self.page.save_settings(show_message=False):
            return

        instrument = None
        try:
            parameters = self.get_parameters()
            instrument = self.create_instrument()
            instrument.connect()
            result = instrument.configure(parameters)
            self.display_configuration(result)
            QMessageBox.information(
                self.page,
                "PCR500M Configuration",
                "Configuration applied and verified successfully.\n\n"
                "Output status: OFF",
            )
        except Exception as error:
            QMessageBox.critical(
                self.page, "PCR500M Configuration Error", str(error)
            )
        finally:
            self._safe_disconnect(instrument)

    def read_configuration(self):
        instrument = None
        try:
            instrument = self.create_instrument()
            instrument.connect()
            result = instrument.read_configuration()
            self.display_configuration(result)
            QMessageBox.information(
                self.page, "PCR500M", "Configuration read successfully."
            )
        except Exception as error:
            self.logger.error(f"PCR500M read configuration error: {error}")
            QMessageBox.critical(
                self.page, "PCR500M Read Configuration Error", str(error)
            )
        finally:
            self._safe_disconnect(instrument)

    def disconnect(self):
        self.status_label.setText("Status: Disconnected")
        self.apply_button.setEnabled(False)
        self.read_button.setEnabled(False)

    def display_configuration(self, result):
        rows = [
            ("Output Mode", result.get("output_mode", "-"), ""),
            ("Output Status", result.get("output_status", "-"), ""),
            ("Voltage Range", result.get("voltage_range_V", "-"), "V"),
            ("Output Voltage", result.get("output_voltage_V", "-"), "V"),
            ("Frequency", result.get("frequency_Hz", "-"), "Hz"),
        ]

        table = self.page.result_table
        table.setRowCount(len(rows))
        for row, (name, value, unit) in enumerate(rows):
            table.setItem(row, 0, QTableWidgetItem(name))
            table.setItem(row, 1, QTableWidgetItem(str(value)))
            table.setItem(row, 2, QTableWidgetItem(unit))
        table.resizeRowsToContents()

        mode_text = "SIMULATION" if result.get("simulation", False) else "HARDWARE"
        self.status_label.setText(f"Status: Configuration Read - {mode_text}")

    def _safe_disconnect(self, instrument):
        if instrument is None:
            return
        try:
            instrument.disconnect()
        except Exception as error:
            self.logger.warning(f"PCR500M disconnect warning: {error}")
