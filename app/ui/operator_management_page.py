from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.config_service import ConfigService


class OperatorEditorDialog(QDialog):

    def __init__(self, operator=None, parent=None):

        super().__init__(parent)

        operator = operator or {
            "name": "",
            "id": "",
            "role": "operator",
        }

        self.setWindowTitle(
            "Edit Operator" if operator.get("id") else "Add Operator"
        )
        self.setMinimumWidth(420)

        root = QVBoxLayout(self)
        form_group = QGroupBox("Operator Information")
        form = QFormLayout(form_group)

        self.name_input = QLineEdit(operator["name"])
        self.id_input = QLineEdit(operator["id"])

        self.role_input = QComboBox()
        self.role_input.addItem("Admin", "admin")
        self.role_input.addItem("Operator", "operator")
        self.role_input.setCurrentIndex(
            self.role_input.findData(operator["role"])
        )

        form.addRow("Name:", self.name_input)
        form.addRow("Operator ID:", self.id_input)
        form.addRow("Role:", self.role_input)
        root.addWidget(form_group)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def get_values(self):
        return {
            "name": self.name_input.text().strip(),
            "id": self.id_input.text().strip(),
            "role": self.role_input.currentData(),
        }


class OperatorManagementPage(QWidget):

    operator_updated = Signal(dict, dict)
    operator_deleted = Signal(dict)

    CONFIG_PATH = "global/operator.json"

    def __init__(self, workflow_is_active=None, parent=None):

        super().__init__(parent)

        self.config_service = ConfigService()
        self.workflow_is_active = workflow_is_active
        self.operator_config = {}
        self.operators = []

        self.build_ui()
        self.refresh_operators()

    def build_ui(self):

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        heading = QLabel("Operator Management")
        heading.setObjectName("PageTitle")

        subtitle = QLabel(
            "View and edit operator names, login IDs, and roles."
        )
        subtitle.setObjectName("Muted")

        root.addWidget(heading)
        root.addWidget(subtitle)

        list_group = QGroupBox("Registered Operators")
        list_layout = QVBoxLayout(list_group)

        toolbar = QHBoxLayout()
        toolbar.addStretch()

        self.add_button = QPushButton("Add Operator")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.clicked.connect(self.add_operator)
        toolbar.addWidget(self.add_button)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh_operators)
        toolbar.addWidget(self.refresh_button)

        self.edit_button = QPushButton("Edit Selected")
        self.edit_button.setObjectName("PrimaryButton")
        self.edit_button.clicked.connect(self.edit_selected_operator)
        toolbar.addWidget(self.edit_button)

        self.delete_button = QPushButton("Delete Selected")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.clicked.connect(self.delete_selected_operator)
        toolbar.addWidget(self.delete_button)

        list_layout.addLayout(toolbar)

        self.operator_table = QTableWidget(0, 3)
        self.operator_table.setHorizontalHeaderLabels([
            "Operator ID",
            "Name",
            "Role",
        ])
        self.operator_table.verticalHeader().setVisible(False)
        self.operator_table.setAlternatingRowColors(True)
        self.operator_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.operator_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.operator_table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self.operator_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.operator_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.operator_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.operator_table.cellDoubleClicked.connect(
            self.edit_operator
        )
        list_layout.addWidget(self.operator_table)
        root.addWidget(list_group, 1)

        self.status_label = QLabel("Ready.")
        self.status_label.setObjectName("Muted")
        root.addWidget(self.status_label)

    @staticmethod
    def _normalize_role(operator):

        role = str(
            operator.get("role", operator.get("rule", ""))
        ).strip().lower()

        if role == "user":
            role = "operator"

        if role not in ("admin", "operator"):
            raise ValueError(
                f"Invalid role for operator ID {operator.get('id', '?')}."
            )

        return role

    def _load_operator_config(self):

        configuration = self.config_service.load_json(
            self.CONFIG_PATH
        )

        if not isinstance(configuration, dict):
            raise ValueError("Operator configuration must be an object.")

        operators = configuration.get("operators")

        if not isinstance(operators, list):
            raise ValueError(
                "Operator configuration must contain an operators list."
            )

        normalized_operators = []
        seen_ids = set()

        for operator in operators:
            if not isinstance(operator, dict):
                raise ValueError("Each operator entry must be an object.")

            operator_id = operator.get("id")
            name = operator.get("name")

            if not isinstance(operator_id, str) or not operator_id.strip():
                raise ValueError("Each operator must have a valid ID.")

            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    f"Operator {operator_id} must have a valid name."
                )

            operator_id = operator_id.strip()

            if operator_id in seen_ids:
                raise ValueError(
                    f"Duplicate operator ID: {operator_id}."
                )

            seen_ids.add(operator_id)
            normalized = dict(operator)
            normalized["id"] = operator_id
            normalized["name"] = name.strip()
            normalized["role"] = self._normalize_role(operator)
            normalized_operators.append(normalized)

        return configuration, normalized_operators

    def refresh_operators(self):

        try:
            configuration, operators = self._load_operator_config()
            self.operator_config = configuration
            self.operators = operators
            self.populate_table()
            self.status_label.setText(
                f"{len(self.operators)} operator(s) loaded."
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Operator Management Error",
                str(error)
            )

    def populate_table(self):

        self.operator_table.setRowCount(len(self.operators))

        for row, operator in enumerate(self.operators):
            values = (
                operator["id"],
                operator["name"],
                operator["role"].title(),
            )

            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(
                    item.flags() & ~Qt.ItemFlag.ItemIsEditable
                )
                self.operator_table.setItem(row, column, item)

    def edit_selected_operator(self):
        self.edit_operator(self.operator_table.currentRow(), 0)

    def delete_selected_operator(self):

        if not self.ensure_editing_allowed():
            return

        row = self.operator_table.currentRow()

        if row < 0 or row >= len(self.operators):
            QMessageBox.information(
                self,
                "Select Operator",
                "Select an operator to delete."
            )
            return

        selected = dict(self.operators[row])
        answer = QMessageBox.question(
            self,
            "Delete Operator",
            (
                f'Delete operator "{selected["name"]}" '
                f'(ID: {selected["id"]}, role: {selected["role"]})?'
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            configuration, operators = self._load_operator_config()
            target = next(
                (
                    operator
                    for operator in operators
                    if operator["id"] == selected["id"]
                ),
                None
            )

            if target is None:
                raise RuntimeError(
                    "This operator was changed or removed. Refresh and retry."
                )

            remaining = [
                operator
                for operator in operators
                if operator["id"] != selected["id"]
            ]

            if not any(
                operator["role"] == "admin"
                for operator in remaining
            ):
                raise ValueError(
                    "At least one admin account must remain."
                )

            for operator in remaining:
                operator.pop("rule", None)

            configuration["operators"] = remaining
            self.config_service.save_json(
                self.CONFIG_PATH,
                configuration
            )

            self.operator_config = configuration
            self.operators = remaining
            self.populate_table()
            self.status_label.setText(
                f"Deleted operator {selected['id']}."
            )
            self.operator_deleted.emit(dict(target))

        except Exception as error:
            QMessageBox.critical(
                self,
                "Operator Deletion Failed",
                str(error)
            )

    def ensure_editing_allowed(self):
        if (
            self.workflow_is_active is not None
            and self.workflow_is_active()
        ):
            QMessageBox.warning(
                self,
                "Workflow Running",
                "Operators cannot be edited while a test workflow is running."
            )
            return False

        return True

    def add_operator(self):

        if not self.ensure_editing_allowed():
            return

        dialog = OperatorEditorDialog(parent=self)

        if not dialog.exec():
            return

        values = dialog.get_values()

        if not values["name"] or not values["id"]:
            QMessageBox.warning(
                self,
                "Invalid Operator",
                "Name and operator ID are required."
            )
            return

        try:
            configuration, operators = self._load_operator_config()

            if any(
                operator["id"] == values["id"]
                for operator in operators
            ):
                raise ValueError(
                    f"Operator ID already exists: {values['id']}."
                )

            if (
                values["role"] != "admin"
                and not any(
                    operator["role"] == "admin"
                    for operator in operators
                )
            ):
                raise ValueError(
                    "At least one admin account must exist."
                )

            for operator in operators:
                operator.pop("rule", None)

            operators.append(values)
            configuration["operators"] = operators
            self.config_service.save_json(
                self.CONFIG_PATH,
                configuration
            )

            self.operator_config = configuration
            self.operators = operators
            self.populate_table()
            self.status_label.setText(
                f"Added operator {values['id']}."
            )
            self.operator_updated.emit({}, dict(values))

        except Exception as error:
            QMessageBox.critical(
                self,
                "Operator Creation Failed",
                str(error)
            )

    def edit_operator(self, row, _column):

        if not self.ensure_editing_allowed():
            return

        if row < 0 or row >= len(self.operators):
            QMessageBox.information(
                self,
                "Select Operator",
                "Select an operator to edit."
            )
            return

        original = dict(self.operators[row])
        dialog = OperatorEditorDialog(original, self)

        if not dialog.exec():
            return

        values = dialog.get_values()

        if not values["name"] or not values["id"]:
            QMessageBox.warning(
                self,
                "Invalid Operator",
                "Name and operator ID are required."
            )
            return

        try:
            configuration, operators = self._load_operator_config()
            target = next(
                (
                    operator
                    for operator in operators
                    if operator["id"] == original["id"]
                ),
                None
            )

            if target is None:
                raise RuntimeError(
                    "This operator was changed or removed. Refresh and retry."
                )

            if any(
                operator["id"] == values["id"]
                and operator["id"] != original["id"]
                for operator in operators
            ):
                raise ValueError(
                    f"Operator ID already exists: {values['id']}."
                )

            target.update(values)
            target.pop("rule", None)

            admin_count = sum(
                1 for operator in operators
                if operator["role"] == "admin"
            )

            if admin_count == 0:
                raise ValueError(
                    "At least one admin account must remain."
                )

            configuration["operators"] = operators
            self.config_service.save_json(
                self.CONFIG_PATH,
                configuration
            )

            updated = dict(target)
            self.operator_config = configuration
            self.operators = operators
            self.populate_table()
            self.status_label.setText(
                f"Updated operator {updated['id']}."
            )
            self.operator_updated.emit(original, updated)

        except Exception as error:
            QMessageBox.critical(
                self,
                "Operator Update Failed",
                str(error)
            )
