import json

from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
)


class InstrumentJsonPanel:
    """Manages the Global Catalog, Model Mapping, and Test Parameters JSON tabs."""

    def __init__(self, page):
        self.page = page
        self.group = QGroupBox("Advanced JSON Configuration")
        layout = QVBoxLayout(self.group)

        self.tabs = QTabWidget()
        self.catalog_editor = QPlainTextEdit()
        self.catalog_editor.setMinimumHeight(800)
        self.catalog_editor.setLineWrapMode(QPlainTextEdit.NoWrap)

        self.model_editor = QPlainTextEdit()
        self.model_editor.setMinimumHeight(800)
        self.model_editor.setLineWrapMode(QPlainTextEdit.NoWrap)

        self.parameter_editor = QPlainTextEdit()
        self.parameter_editor.setMinimumHeight(800)

        self.tabs.addTab(self.catalog_editor, "Global Catalog")
        self.tabs.addTab(self.model_editor, "Model Mapping")
        self.tabs.addTab(self.parameter_editor, "Test Parameters")
        layout.addWidget(self.tabs)

        buttons = QHBoxLayout()
        reload_button = QPushButton("Reload JSON")
        format_button = QPushButton("Format JSON")
        validate_button = QPushButton("Validate JSON")
        save_json_button = QPushButton("Save JSON")

        reload_button.clicked.connect(self.page.load_configuration)
        format_button.clicked.connect(self.format_json)
        validate_button.clicked.connect(self.validate_json)
        save_json_button.clicked.connect(self.save_json)

        buttons.addWidget(reload_button)
        buttons.addWidget(format_button)
        buttons.addWidget(validate_button)
        buttons.addStretch()
        buttons.addWidget(save_json_button)
        layout.addLayout(buttons)

    def current_editor(self):
        index = self.tabs.currentIndex()
        if index == 0:
            return self.catalog_editor, self.page.CATALOG_PATH
        if index == 1:
            return self.model_editor, self.page.model_configuration_path()
        return self.parameter_editor, self.page.parameter_configuration_path()

    def format_json(self):
        editor, _ = self.current_editor()
        try:
            parsed = json.loads(editor.toPlainText())
            editor.setPlainText(
                json.dumps(parsed, indent=4, ensure_ascii=False)
            )
        except json.JSONDecodeError as error:
            QMessageBox.warning(
                self.page, "Invalid JSON", f"Line {error.lineno}: {error.msg}"
            )

    def validate_json(self):
        editor, _ = self.current_editor()
        valid, message = self.page.service.validate_json(editor.toPlainText())
        if valid:
            QMessageBox.information(self.page, "JSON Validation", message)
        else:
            QMessageBox.warning(self.page, "JSON Validation Error", message)

    def save_editor(self, editor, path):
        valid, message = self.page.service.validate_json(editor.toPlainText())
        if not valid:
            QMessageBox.warning(self.page, "Invalid JSON", message)
            return False

        try:
            parsed = json.loads(editor.toPlainText())
            if not isinstance(parsed, dict):
                raise ValueError("JSON root must be an object.")

            if path == self.page.model_configuration_path():
                if not isinstance(parsed.get("instruments"), dict):
                    raise ValueError(
                        "JSON must contain an 'instruments' object."
                    )
            elif path == self.page.parameter_configuration_path():
                if "limits" in parsed and not isinstance(parsed["limits"], dict):
                    raise ValueError("'limits' must be a JSON object.")
                if "test_parameters" in parsed and not isinstance(
                    parsed["test_parameters"], dict
                ):
                    raise ValueError("'test_parameters' must be a JSON object.")

            self.page.service.save_config(path, editor.toPlainText())
            editor.document().setModified(False)
            return True
        except Exception as error:
            QMessageBox.critical(self.page, "Save Error", str(error))
            return False

    def save_json(self):
        editor, path = self.current_editor()
        if not self.save_editor(editor, path):
            return

        QMessageBox.information(
            self.page, "JSON Saved", f"Saved successfully:\n{path}"
        )

        if editor in (self.catalog_editor, self.model_editor):
            self.page.refresh_instrument_list()
        elif editor == self.parameter_editor:
            parameter_data = json.loads(self.parameter_editor.toPlainText())
            self.page.loading_configuration = True
            try:
                self.page.load_parameter_controls(parameter_data)
            finally:
                self.page.loading_configuration = False
