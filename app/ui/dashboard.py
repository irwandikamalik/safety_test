
from datetime import datetime
import math
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QShortcut, QKeySequence, QColor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QProgressBar,
    QMessageBox,
    QLineEdit
)

from app.services.config_service import ConfigService
from app.services.logging_service import LoggingService
from app.core.workflow_engine import WorkflowEngine
from app.services.model_service import ModelService

from app.ui.dialogs import (
    InputDialog,
    ApprovalDialog,
    MeasurementDialog,
)


def create_panel(title):

    frame = QFrame()
    frame.setObjectName("Panel")

    layout = QVBoxLayout(frame)

    heading = QLabel(title)
    heading.setStyleSheet(
        "font-weight: bold; font-size: 11pt;"
    )

    layout.addWidget(heading)

    return frame, layout


class DashboardPage(QWidget):

    workflow_stopped = Signal()

    def __init__(self, parent=None):

        super().__init__(parent)

        self.operator = None
        self.engine = None

        self.service = ConfigService()
        self.model_service = ModelService()
        self.logger = LoggingService()
        self.current_step_row = None
        self.ac_volt_timer_started_at = None
        self.ac_volt_timer_duration_s = None

        self._reset_detection_state()
        self.build_ui()

    def _reset_detection_state(self):
        self.selected_model_id = None
        self.model_configuration = None
        self.model_validation = None
        self.serial_mapping_result = None
        self.detected_serial_number = None
        self.detected_field = None

    def build_ui(self):

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)

        title = QLabel("Safety Test")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Test following the Described procedure."
        )
        subtitle.setObjectName("Muted")
        root.addWidget(subtitle)


        # ==========================================
        # SERIAL NUMBER / AUTOMATIC MODEL DETECTION
        # ==========================================
        model_frame, model_layout = create_panel(
            "Product Identification"
        )

        serial_row = QHBoxLayout()

        self.serial_input = QLineEdit()
        self.serial_input.setPlaceholderText(
            "Scan or enter product serial number"
        )
        self.serial_input.setMinimumHeight(38)

        self.check_button = QPushButton(
            "Check"
        )
        self.check_button.setMinimumHeight(38)

        serial_row.addWidget(self.serial_input, 1)
        serial_row.addWidget(self.check_button)

        model_layout.addLayout(serial_row)

        self.model_status_label = QLabel(
            "Enter serial number to detect product model."
        )
        self.model_status_label.setWordWrap(True)

        model_layout.addWidget(
            self.model_status_label
        )

        root.addWidget(model_frame)

        self.serial_input.returnPressed.connect(
            self.detect_model
        )
 
        self.check_button.clicked.connect(
            self.detect_model
        )

        self.serial_input.textChanged.connect(
            self.on_serial_number_changed
        )

        self.serial_label = QLabel("Serial Number: -")
        self.door_top_label = QLabel("Door Top: -")
        self.door_bottom_label = QLabel("Door Bottom: -")

        sequence_frame, sequence_layout = create_panel(
            "Test Sequence"
        )
        sequence_frame.setMinimumHeight(300)
        self.sequence_table = QTableWidget(0, 7)
        self.sequence_table.verticalHeader().setVisible(False)
        self.sequence_table.setGridStyle(Qt.PenStyle.SolidLine)
        self.sequence_table.setShowGrid(True)

        self.sequence_table.setHorizontalHeaderLabels(
            ["NO", "TEST","DESCRIPTION","LOW LIMIT","HIGH LIMIT","MEASUREMENT","JUDGEMENT"]
        )

        self.sequence_table.setColumnWidth(0, 50)
        self.sequence_table.setColumnWidth(1, 300)
        self.sequence_table.setColumnWidth(2, 300)
        self.sequence_table.setColumnWidth(3, 150)
        self.sequence_table.setColumnWidth(4, 150)
        self.sequence_table.setColumnWidth(5, 150)
        self.sequence_table.setColumnWidth(6, 150)

        self.sequence_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.sequence_table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.sequence_table.setEditTriggers(
            QTableWidget.NoEditTriggers
        )
        self.sequence_table.setSelectionMode(
            QTableWidget.NoSelection
        )
        sequence_layout.addWidget(self.sequence_table)

        self.ac_volt_timer_label = QLabel()
        self.ac_volt_timer_label.setStyleSheet(
            "font-weight: bold;"
        )
        self.ac_volt_timer_label.setVisible(False)
        sequence_layout.addWidget(self.ac_volt_timer_label)

        self.ac_volt_timer = QTimer(self)
        self.ac_volt_timer.setInterval(100)
        self.ac_volt_timer.timeout.connect(
            self.update_ac_volt_timer
        )



        self.progress = QProgressBar()
        self.progress.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress.setValue(0)

        sequence_layout.addWidget(self.progress)

        controls = QHBoxLayout()

        self.start_button = QPushButton(
            "Start Sequence (Enter)"
        )

        self.start_button.setObjectName("PrimaryButton")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(
            self.start_sequence
        )

        # BUTTON START
        self.abort_button = QPushButton(
            "Abort (ESC)"
        )

        self.abort_button.setObjectName("DangerButton")
        self.abort_button.setEnabled(False)
        self.abort_button.clicked.connect(
            self.abort_sequence
        )

        controls.addWidget(self.start_button)
        controls.addWidget(self.abort_button)

        sequence_layout.addLayout(controls)

        # ==========================================
        # KEYBOARD SHORTCUTS
        # ==========================================

        # START SEQUENCE - Y

        self.start_shortcut = QShortcut(
            QKeySequence("Return"),
            self
        )

        self.start_shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )

        self.start_shortcut.activated.connect(
            self.handle_enter_shortcut
        )

        # ABORT SEQUENCE - ESC

        self.abort_shortcut = QShortcut(
            QKeySequence("Escape"),
            self
        )

        self.abort_shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )

        self.abort_shortcut.activated.connect(
            self.abort_sequence
        )

        root.addWidget(sequence_frame)


    def handle_enter_shortcut(self):

        # Kondisi 1: Model belum terdeteksi
        if not self.selected_model_id:

            self.check_button.click()
            return

        # Kondisi 2: Model sudah terdeteksi
        if self.start_button.isEnabled():

            self.start_button.click()

    # ==========================================
    # SERIAL NUMBER MODEL DETECTION
    # ==========================================

    def on_serial_number_changed(self, value):

        if self.engine and self.engine.is_running:
            return

        self._reset_detection_state()

        self.model_status_label.setStyleSheet("")
        self.model_status_label.setText(
            "Serial number changed. Detect model again."
        )

        if hasattr(self, "start_button"):
            self.start_button.setEnabled(False)

    def detect_model(self):

        if self.engine and self.engine.is_running:
            return

        serial_number = self.serial_input.text().strip()

        # Reset previous detection
        self._reset_detection_state()

        if hasattr(self, "start_button"):
            self.start_button.setEnabled(False)

        if not serial_number:

            QMessageBox.warning(
                self,
                "Serial Number Required",
                "Scan or enter serial number first."
            )

            self.serial_input.setFocus()
            return

        try:

            # ----------------------------------
            # RESOLVE MODEL
            # ----------------------------------

            mapping = (
                self.model_service.resolve_model_by_serial(
                    serial_number
                )
            )

            model_id = mapping["model_id"]

            # ----------------------------------
            # LOAD MODEL
            # ----------------------------------

            configuration = (
                self.model_service.load_model(model_id)
            )

            # ----------------------------------
            # VALIDATE MODEL
            # ----------------------------------

            validation = (
                self.model_service.validate_model(model_id)
            )

            if not validation["valid"]:

                errors = "\n".join(
                    f"- {error}"
                    for error in validation["errors"]
                )

                raise ValueError(
                    f"Model {model_id} configuration is invalid:\n"
                    f"{errors}"
                )

            # ----------------------------------
            # SAVE DETECTION RESULT
            # ----------------------------------

            self.selected_model_id = model_id
            self.model_configuration = configuration
            self.model_validation = validation

            self.serial_mapping_result = mapping
            self.detected_serial_number = (
                mapping["serial_number"]
            )
            self.detected_field = (
                mapping["matched_value"]
            )
            

            model_name = configuration["model"].get(
                "model_name",
                model_id
            )

            self.model_status_label.setStyleSheet(
                "color: #77D6A5; font-weight: bold;"
            )

            self.model_status_label.setText(
                f"Model Name: {model_name}\n"
                "Configuration validation passed."
            )

            # ----------------------------------
            # LOAD TEST SEQUENCE
            # ----------------------------------

            sequence = self.model_configuration.get(
                "sequence", {}
            )

            steps = sequence.get("steps", [])

            self.load_sequence_table(steps)
            
            self.serial_label.setText(
                f"Serial Number: {self.detected_serial_number}"
            )



            # ----------------------------------
            # ENABLE EXECUTION
            # ----------------------------------

            self.start_button.setEnabled(True)
            self.start_button.setFocus()

            self.add_log(
                "SYSTEM",
                f"Serial number detected: "
                f"{self.detected_serial_number}"
            )

            self.add_log(
                "SUCCESS",
                f"Model automatically selected: {model_id}"
            )


        except Exception as error:

            self._reset_detection_state()

            self.model_status_label.setStyleSheet(
                "color: #FF8585; font-weight: bold;"
            )

            self.model_status_label.setText(
                f"MODEL DETECTION FAILED\n{error}"
            )

            QMessageBox.warning(
                self,
                "Model Detection Failed",
                str(error)
            )

            self.serial_input.setFocus()

    def set_operator(self, operator):
        self.operator = operator

    def set_table_item(self, row, column, value):

        item = QTableWidgetItem(str(value))

        if column in [0, 3, 4, 5, 6]:
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

        if column == 6:

            judgment_colors = {
                "OK": QColor("#7BC78D"),       # Hijau
                # "SKIPPED": QColor("#808080"),  # Abu-abu
                "RUNNING": QColor("#FFDA6D"),  # Kuning
                "NG": QColor("#FF243A"),       # Merah
                "WAITING": QColor("#FFFFFF"),  # Putih
            }

            color = judgment_colors.get(
                str(value).strip().upper()
            )

            if color is not None:
                item.setBackground(color)

                # Warna teks agar kontras
                text_color = (
                    QColor("#263449")
                    if str(value).strip().upper() in ("RUNNING", "WAITING")
                    else QColor("#FFFFFF")
                )

                item.setForeground(text_color)

        self.sequence_table.setItem(row, column, item)

    def on_ac_volt_sample_received(
        self,
        result,
        sample_number,
        elapsed_s,
        simulation,
        phase
    ):

        row = self.current_step_row

        if row is None:
            return

        if not (0 <= row < self.sequence_table.rowCount()):
            return

        measurements = result.get("measurements", {})

        measurement_order = [
            ("voltage", "Voltage", "V"),
            ("current", "Current", "A"),
            ("voltage_frequency", "Frequency", "Hz"),
            ("active_power", "Active Power", "W")
        ]

        display_lines = []

        for measurement_id, label, unit in measurement_order:

            measurement = measurements.get(measurement_id)

            if not isinstance(measurement, dict):
                continue

            value = measurement.get("value")

            if value is None:
                continue

            try:
                numeric_value = float(value)

                if not math.isfinite(numeric_value):
                    display_value = str(value)
                else:
                    display_value = f"{numeric_value:.3f}"

            except (TypeError, ValueError):
                display_value = str(value)

            display_lines.append(
                f"{label}: {display_value} {unit}"
            )

        if not display_lines:
            return

        measurement_text = "\n".join(display_lines)

        self.set_table_item(
            row,
            5,
            measurement_text
        )

        self.sequence_table.resizeRowToContents(row)

    def load_sequence_table(self, steps):

        self.sequence_table.setRowCount(0)

        for step in steps:

            if not isinstance(step, dict):
                raise TypeError(
                    f"Invalid step configuration: "
                    f"expected dict, got {type(step).__name__}: {step}"
                )

            row = self.sequence_table.rowCount()
            self.sequence_table.insertRow(row)

            name = step.get(
                "name",
                step.get("id", "Unnamed Step")
            )

            step_parameters = step.get("parameters", {})
            step_type = step.get("type")
            function = step_parameters.get("function")

            lower = "-"
            upper = "-"
            description = "-"

            if step_type == ("validate_serial"):
                description = self.detected_serial_number or "-"

            if step_type == ("input"):
                description = step_parameters.get(
                    "field",
                    "-"
                )
            if step_type == "instrument_test":
                function_parameters = step_parameters.get(
                    "test_parameters",
                    {}
                )
                if isinstance(function_parameters, dict):
                    lower = function_parameters.get("lower", "-")
                    upper = function_parameters.get("upper", "-")

            if step_type == "ac_volt_confirmation":
                confirmation_parameters = step_parameters.get(
                    "test_parameters",
                    {}
                )
                if isinstance(confirmation_parameters, dict):
                    lower = confirmation_parameters.get("lower", "-")
                    upper = confirmation_parameters.get("upper", "-")

            if step_type == "pcr500m_power_supply":
                test_parameters = step_parameters.get(
                    "test_parameters",
                    {},
                )
                if isinstance(test_parameters, dict):
                    supply_parameters = test_parameters.get(
                        "power_supply",
                        {},
                    )
                    if isinstance(supply_parameters, dict):
                        description = (
                            f"{supply_parameters.get('output_voltage_V', '-')} V, "
                            f"{supply_parameters.get('frequency_Hz', '-')} Hz"
                        )
            elif step_type == "pcr500m_power_supply_off":
                description = "PCR500M output OFF"

            status = (
                "WAITING"
                if step.get("enabled", True)
                else "SKIPPED"
            )

            self.set_table_item(row, 0, row + 1)
            self.set_table_item(row, 1, name)
            self.set_table_item(row, 2, description)
            self.set_table_item(row, 3, lower)
            self.set_table_item(row, 4, upper)
            self.set_table_item(row, 5, "-")
            self.set_table_item(row, 6, status)

    def start_sequence(self):

        if not self.operator:

            QMessageBox.warning(
                self,
                "Operator Required",
                "Login operator terlebih dahulu."
            )

            return

        if self.engine and (
            self.engine.active_power_supply_id is not None
            or self.engine.pcr500m_power_supply_worker is not None
        ):
            QMessageBox.critical(
                self,
                "PCR500M Output State Unknown",
                "A previous PCR500M output was not confirmed OFF. "
                "Inspect the instrument and turn its output OFF before "
                "starting another workflow.",
            )
            return

        # --------------------------------------
        # MODEL VALIDATION
        # --------------------------------------

        if (
            not self.selected_model_id
            or not self.model_configuration
            or not self.detected_serial_number
        ):

            QMessageBox.warning(
                self,
                "Product Identification Required",
                "Detect a valid product model using serial number first."
            )

            return

        if (
            self.serial_input.text().strip().upper()
            != self.detected_serial_number.upper()
        ):

            QMessageBox.warning(
                self,
                "Serial Number Changed",
                "Serial number has changed. Detect the model again."
            )

            return

        try:

            validation = self.model_service.validate_model(
                self.selected_model_id
            )

            self.model_validation = validation

            if not validation["valid"]:

                errors = "\n".join(
                    f"• {error}"
                    for error in validation["errors"]
                )

                QMessageBox.warning(
                    self,
                    "Invalid Model Configuration",
                    "The selected model cannot be executed.\n\n"
                    f"{errors}"
                )

                return

            # Reload configuration before execution.
            self.model_configuration = (
                self.model_service.load_model(
                    self.selected_model_id
                )
            )

            self.door_top_label.setText(
                "Door Top: -"
            )

            self.door_bottom_label.setText(
                "Door Bottom: -"
            )

            # self.terminal.clear()
            self.progress.setValue(0)

            # ----------------------------------
            # CREATE WORKFLOW ENGINE
            # ----------------------------------

            self.engine = WorkflowEngine(
                self.model_configuration,
                self.operator,
                self,
                initial_data={
                    "serial_number": self.detected_serial_number
                }
            )

            self.engine.ac_volt_sample_received.connect(
                self.on_ac_volt_sample_received
            )
            self.engine.ac_volt_status_changed.connect(
                self.on_ac_volt_status_changed
            )
            self.engine.ac_volt_completed.connect(
                self.finish_ac_volt_timer
            )
            self.engine.ac_volt_failed.connect(
                self.finish_ac_volt_timer
            )
            self.engine.measurement_sample.connect(
                self.on_live_measurement_sample
            )

            self.engine.log_message.connect(
                self.add_log
            )

            self.engine.step_started.connect(
                self.on_step_started
            )

            self.engine.step_finished.connect(
                self.on_step_finished
            )

            self.engine.interaction_requested.connect(
                self.handle_interaction
            )

            self.engine.finished.connect(
                self.finish_sequence
            )

            self.engine.failed.connect(
                self.workflow_failed
            )

            self.engine.aborted.connect(
                self.workflow_aborted
            )

            self.start_button.setEnabled(False)
            self.abort_button.setEnabled(True)
            
            self.serial_input.setEnabled(False)
            self.check_button.setEnabled(False)

            self.engine.start()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Workflow Error",
                str(error)
            )


    def on_ac_volt_status_changed(self, message):

        if message == "AC Volt Confirmation is running...":
            steps = (
                self.model_configuration
                .get("sequence", {})
                .get("steps", [])
            )
            parameters = {}
            if (
                isinstance(self.current_step_row, int)
                and 0 <= self.current_step_row < len(steps)
            ):
                step_parameters = steps[self.current_step_row].get(
                    "parameters",
                    {}
                )
                if isinstance(step_parameters, dict):
                    parameters = step_parameters.get(
                        "test_parameters",
                        {}
                    )
            if not isinstance(parameters, dict):
                parameters = {}

            self.ac_volt_timer_duration_s = float(
                parameters.get("evaluation_duration_s", 10)
            )
            self.ac_volt_timer_started_at = time.monotonic()
            self.ac_volt_timer_label.setVisible(True)
            self.update_ac_volt_timer()
            self.ac_volt_timer.start()

    def update_ac_volt_timer(self):

        if (
            self.ac_volt_timer_started_at is None
            or self.ac_volt_timer_duration_s is None
        ):
            return

        elapsed_s = min(
            time.monotonic() - self.ac_volt_timer_started_at,
            self.ac_volt_timer_duration_s
        )

        self.ac_volt_timer_label.setText(
            "AC Volt Confirmation: "
            f"{elapsed_s:.1f} / "
            f"{self.ac_volt_timer_duration_s:.1f} s"
        )

        if elapsed_s >= self.ac_volt_timer_duration_s:
            self.ac_volt_timer.stop()

    def finish_ac_volt_timer(self, result=None):

        if self.ac_volt_timer_started_at is None:
            return

        elapsed_s = time.monotonic() - self.ac_volt_timer_started_at

        if isinstance(result, dict):
            reported_elapsed_s = result.get("elapsed_s")
            if isinstance(reported_elapsed_s, (int, float)):
                elapsed_s = float(reported_elapsed_s)

        self.ac_volt_timer.stop()
        self.ac_volt_timer_started_at = None
        self.ac_volt_timer_duration_s = None
        self.ac_volt_timer_label.setText(
            f"AC Volt Confirmation: {elapsed_s:.1f} s"
        )


    def on_step_started(self, current, total, name):

        self.progress.setMaximum(total)
        self.progress.setValue(current)

        row = current - 1

        self.current_step_row = row

        if not (0 <= row < self.sequence_table.rowCount()):
            return

        # Check whether this step is AC Hipot Test.
        steps = self.model_configuration.get(
            "sequence", {}
        ).get("steps", [])

        configuration = (
            steps[row]
            if row < len(steps)
            else {}
        )

        parameters = configuration.get(
            "parameters", {}
        )

        is_ac_hipot = (
            configuration.get("type") == "instrument_test"
            and parameters.get("function") == "acw"
        )

        self.set_table_item(
            row,
            6,
            "WAITING" if is_ac_hipot else "RUNNING"
        )


    def on_step_finished(self, current, message):

        row = current - 1

        if 0 <= row < self.sequence_table.rowCount():

            self.set_table_item(
                row,
                6,
                "OK"
            )

    def handle_interaction(self, request):

        interaction_type = request.get("type")

        if interaction_type == "input":

            dialog = InputDialog(
                request.get("title", "Input"),
                [
                    (
                        request["field"],
                        request.get("label", "Input"),
                        request.get("placeholder", "")
                    )
                ],
                self
            )

            if not dialog.exec():

                self.abort_sequence()

                QTimer.singleShot(
                    0,
                    self.focus_start_button
                )
                self.workflow_stopped.emit()

                return

            values = dialog.get_values()

            value = values.get(
                request["field"], ""
            )

            if request.get("required", True) and not value:
                QMessageBox.warning(
                    self,
                    "Input Required",
                    "Field tidak boleh kosong."
                )
                self.abort_sequence()
                return

            self.update_product_information(
                request["field"],
                value
            )

            self.update_sequence_input_result(
                request["field"],
                value
            )

            self.engine.submit_interaction({
                "value": value
            })

        elif interaction_type == "approval":

            dialog = ApprovalDialog(
                self,
                request.get("title"),
                request.get("message")
            )

            approved = bool(dialog.exec())

            if not approved:
                self.abort_sequence()
                return

            self.engine.submit_interaction({
                "approved": True
            })

        elif interaction_type in ("instrument_test_result", "tos9302"):

            result = request.get("result", {})

            # Update Sequence Table before opening dialog.
            self.update_instrument_test_measurement(
                result
            )

            dialog = MeasurementDialog(
                result,
                self
            )

            dialog.exec()

            self.engine.submit_interaction({
                "continue": True
            })

        elif interaction_type == "ac_volt_confirmation":

            parameters = request.get("parameters", {})
            self.engine.start_ac_volt_confirmation(
                parameters,
                interactive=False
            )

        elif interaction_type == "pcr500m_power_supply":
            parameters = request.get("parameters", {})
            test_parameters = parameters.get("test_parameters", {})
            supply_parameters = (
                test_parameters.get("power_supply", {})
                if isinstance(test_parameters, dict)
                else {}
            )
            message = (
                "PCR500M output will be energized with these settings:\n\n"
                f"Voltage range: "
                f"{supply_parameters.get('voltage_range_V', '-')} V\n"
                f"Output voltage: "
                f"{supply_parameters.get('output_voltage_V', '-')} V\n"
                f"Frequency: "
                f"{supply_parameters.get('frequency_Hz', '-')} Hz\n\n"
                "The output remains ON until its matching OFF step. "
                "It will also be shut down if the workflow is aborted "
                "or fails. Confirm the test area is clear and the DUT "
                "is connected safely before approving."
            )
            dialog = ApprovalDialog(
                self,
                "PCR500M Power-On Safety Approval",
                message,
            )
            if not dialog.exec():
                self.abort_sequence()
                return
            self.engine.start_pcr500m_power_supply(
                parameters,
                operator_approved=True,
            )

        elif interaction_type == "pcr500m_power_supply_off":
            self.engine.stop_pcr500m_power_supply(
                request.get("parameters", {})
            )

        elif interaction_type == "live_measurement":
            # WorkflowEngine already started MeasurementWorker and will
            # complete the step automatically once measurement finishes.
            pass

        else:

            self.workflow_failed(
                f"Unsupported interaction: {interaction_type}"
            )

    def on_live_measurement_sample(
        self,
        measurements,
        sample_number,
        elapsed_s,
        simulation
    ):
        self.on_ac_volt_sample_received(
            {"measurements": measurements},
            sample_number,
            elapsed_s,
            simulation,
            "live_measurement",
        )

    def update_sequence_input_result(self, field, value):

        if field not in (
            "door_top",
            "door_bottom"
        ):
            return

        row = self.current_step_row

        if row is None:
            return

        if row >= self.sequence_table.rowCount():
            return

        self.set_table_item(
            row,
            2,
            value
        )

    def update_product_information(self, field, value):

        labels = {
            "serial_number": self.serial_label,
            "door_top": self.door_top_label,
            "door_bottom": self.door_bottom_label
        }

        label = labels.get(field)

        if label:
            label.setText(
                f"{field.replace('_', ' ').title()}: {value}"
            )


    # ==========================================
    # UPDATE INSTRUMENT TEST MEASUREMENT
    # ==========================================

    def update_instrument_test_measurement(self, result):

        row = self.current_step_row

        if row is None:
            return

        if not (0 <= row < self.sequence_table.rowCount()):
            return

        function = result.get("function")

        display_lines = []

        # ======================================
        # AC HIPOT TEST
        # ======================================

        if function == "acw":

            current_mA = result.get("measured_current_mA")
            if current_mA is None and result.get("current_A") is not None:
                current_mA = float(result["current_A"]) * 1000

            if current_mA is not None:
                display_lines.append(
                    f"Current: {float(current_mA):.3f} mA"
                )

        elif function == "ir":
            voltage = result.get("voltage_V")
            current = result.get("current_A")
            resistance = result.get("resistance_ohm")
            test_time = result.get("test_time_s")
            if voltage is not None:
                display_lines.append(f"Voltage: {float(voltage):.2f} V")
            if current is not None:
                display_lines.append(f"Current: {float(current):g} A")
            if resistance is not None:
                display_lines.append(
                    f"Insulation resistance: {float(resistance):g} ohm"
                )
            if test_time is not None:
                display_lines.append(f"Test time: {float(test_time):g} s")

        # ======================================
        # GROUND BOND TEST
        # ======================================

        elif function in ("ecac", "ecdc"):

            test_current = result.get("test_current_A")
            frequency = result.get("frequency_Hz")
            resistance = result.get("measured_resistance_mOhm")
            if resistance is None and result.get("resistance_ohm") is not None:
                resistance = float(result["resistance_ohm"]) * 1000

            if test_current is not None:
                display_lines.append(
                    f"Current: {float(test_current):.3f} A"
                )

            if frequency is not None:
                display_lines.append(
                    f"Frequency: {float(frequency):.2f} Hz"
                )

            if resistance is not None:
                display_lines.append(
                    f"Resistance: {float(resistance):.3f} mΩ"
                )

        if not display_lines:
            display_lines.append("No measurement data")

        self.set_table_item(
            row,
            5,
            "\n".join(display_lines)
        )

        self.sequence_table.resizeRowToContents(row)


    def focus_start_button(self):
        if self.start_button.isEnabled():
            self.start_button.setFocus()

    def abort_sequence(self):

        if not self.engine:
            return

        if not self.engine.is_running:
            return

        self.add_log(
            "ABORT",
            "Abort requested. Waiting for safe shutdown..."
        )

        self.start_button.setEnabled(False)
        self.abort_button.setEnabled(False)

        self.serial_input.setEnabled(False)
        self.check_button.setEnabled(False)

        self.engine.stop()

    def workflow_aborted(self, message):

        self.mark_current_step_ng()

        self.add_log("ABORT", message)

        self.start_button.setEnabled(
            self.engine is None
            or (
                self.engine.active_power_supply_id is None
                and self.engine.pcr500m_power_supply_worker is None
            )
        )
        self.abort_button.setEnabled(False)

        self.serial_input.setEnabled(True)
        self.check_button.setEnabled(True)

        QTimer.singleShot(
            0,
            self.focus_start_button
        )
        
    def add_log(self, category, message):
        self.logger.info(f"[UI:{category}] {message}")

    def finish_sequence(self):

        if self.sequence_table.rowCount():

            last = self.sequence_table.rowCount() - 1

            item = self.sequence_table.item(last, 6)

            if item:
                self.set_table_item(
                    last,
                    6,
                    "OK"
                )

        self.add_log(
            "DONE",
            "Workflow completed successfully."
        )

        self.start_button.setEnabled(
            self.engine is None
            or (
                self.engine.active_power_supply_id is None
                and self.engine.pcr500m_power_supply_worker is None
            )
        )
        self.abort_button.setEnabled(False)

        self.serial_input.setEnabled(True)
        self.check_button.setEnabled(True)

        QMessageBox.information(
            self,
            "Workflow Completed",
            "Test sequence completed and result saved."
        )

        self.serial_input.clear()

        QTimer.singleShot(0, self.serial_input.setFocus)
        self.workflow_stopped.emit()

    def workflow_failed(self, message):

        self.mark_current_step_ng(show_dialog=False)

        self.add_log("ERROR", message)

        self.start_button.setEnabled(
            self.engine is None
            or (
                self.engine.active_power_supply_id is None
                and self.engine.pcr500m_power_supply_worker is None
            )
        )
        self.abort_button.setEnabled(False)

        self.serial_input.setEnabled(True)
        self.check_button.setEnabled(True)

        QMessageBox.critical(
            self,
            "Workflow Failed",
            message
        )

        QTimer.singleShot(0, self.serial_input.setFocus)
        self.workflow_stopped.emit()

    def mark_current_step_ng(self, show_dialog=True):

        if self.current_step_row is None:
            return

        row = self.current_step_row
        if not (0 <= row < self.sequence_table.rowCount()):
            return

        self.set_table_item(
            row,
            6,
            "NG"
        )

        if show_dialog:
            QMessageBox.critical(
                self,
                "Workflow Aborted",
                "Workflow aborted. Current step marked as NG."
            )