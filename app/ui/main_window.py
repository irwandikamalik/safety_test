from PySide6.QtGui import QIcon

from PySide6.QtCore import QTimer, QSize

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QLabel,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QMessageBox
)

from app.services.logging_service import LoggingService
from app.ui.dashboard import DashboardPage
from app.utils.app_paths import AppPaths
from app.ui.configuration_page import ConfigurationPage
from app.ui.dialogs import OperatorDialog
from app.ui.history_page import HistoryPage
from app.ui.instrument_configuration_page import InstrumentConfigurationPage
from app.ui.model_management_page import ModelManagementPage
from app.ui.operator_management_page import OperatorManagementPage
from app.ui.serial_mapping_page import SerialMappingPage

class MainWindow(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "Industrial Safety Test Platform"
        )

        self.asset_root = AppPaths.assets_dir()
        self.icon_root = AppPaths.icons_dir()
        self.logger = LoggingService()

        self.resize(1440, 900)
        self.setMinimumSize(1100, 720)

        self.operator = None
        self.nav_buttons = []
        self.configuration_caption = None
        self._close_after_workflow = False

        self.build_ui()

        self.show_operator_login()

    def build_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # SIDEBAR

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(225)

        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 20, 14, 16)

        brand = QLabel("INDUSTRIAL\nSAFETY TEST")
        brand.setObjectName("Brand")
        side_layout.addWidget(brand)

        version = QLabel("PLATFORM  |  WORKFLOW ENGINE")
        version.setStyleSheet(
            "color: #8295AD; font-size: 8pt;"
        )
        side_layout.addWidget(version)

        side_layout.addSpacing(25)

        caption = QLabel("WORKSPACE")
        caption.setObjectName("SidebarCaption")
        side_layout.addWidget(caption)

        self.create_nav_button(
            "Safety Test", 0, side_layout, "test-execution.svg"
        )

        self.create_nav_button(
            "Test History", 1, side_layout, "test-history.svg"
        )

        side_layout.addSpacing(15)

        caption = QLabel("CONFIGURATION")
        caption.setObjectName("SidebarCaption")
        side_layout.addWidget(caption)
        self.configuration_caption = caption

        self.create_nav_button(
            "Model Management", 2, side_layout,
            "model-management.svg"
        )

        self.create_nav_button(
            "Serial Mapping", 3, side_layout, "serial-mapping.svg"
        )

        self.create_nav_button(
            "Sequence JSON", 4, side_layout, "workflow-editor.svg"
        )

        self.create_nav_button(
            "Instrument Configuration", 5, side_layout,
            "instrument-configuration.svg"
        )

        self.create_nav_button(
            "Operator Management", 6, side_layout
        )

        side_layout.addStretch()

        self.operator_side_label = QLabel(
            "Operator: Not logged in"
        )

        self.operator_side_label.setStyleSheet(
            "color: #BDC9D8; padding: 7px;"
        )

        self.operator_side_label.setWordWrap(True)

        side_layout.addWidget(
            self.operator_side_label
        )

        logout_button = QPushButton("Logout")

        logout_icon = self.icon_root / "logout.svg"

        if logout_icon.is_file():
            logout_button.setIcon(QIcon(str(logout_icon)))
            logout_button.setIconSize(QSize(20, 20))

        logout_button.clicked.connect(self.logout)

        logout_button.setStyleSheet("""
            background: #263A55;
            color: white;
            border: 1px solid #344B68;
            text-align: left;
            padding: 10px;
        """)

        side_layout.addWidget(logout_button)

        # MAIN CONTENT

        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(58)

        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(22, 0, 22, 0)

        self.page_heading = QLabel("Test Execution")

        self.page_heading.setStyleSheet(
            "font-weight: bold; font-size: 11pt;"
        )

        top_layout.addWidget(self.page_heading)
        top_layout.addStretch()
        
        right_layout.addWidget(topbar)

        # PAGE STACK

        self.stack = QStackedWidget()

        self.dashboard = DashboardPage()
        self.dashboard.workflow_stopped.connect(
            self._close_after_workflow_stop
        )
        self.history_page = HistoryPage()

        # ==========================================
        # CONFIGURATION PAGES
        # ==========================================

        self.model_management_page = ModelManagementPage()

        self.model_management_page.dashboard = self.dashboard

        self.mapping_page = SerialMappingPage()

        self.sequence_page = ConfigurationPage(
            "Sequence Configuration",
            [],
            dynamic_model=True
        )

        self.instrument_page = InstrumentConfigurationPage(
            workflow_is_active=self.is_workflow_active
        )

        self.operator_management_page = OperatorManagementPage(
            workflow_is_active=self.is_workflow_active
        )
        self.operator_management_page.operator_updated.connect(
            self.on_operator_updated
        )
        self.operator_management_page.operator_deleted.connect(
            self.on_operator_deleted
        )

        pages = [
            self.dashboard,
            self.history_page,
            self.model_management_page,
            self.mapping_page,
            self.sequence_page,
            self.instrument_page,
            self.operator_management_page,
        ]

        for page in pages:
            self.stack.addWidget(page)

        right_layout.addWidget(self.stack, 1)

        main_layout.addWidget(sidebar)
        main_layout.addLayout(right_layout, 1)

        # STATUS BAR

        status = QStatusBar()

        status.showMessage(
            "Workflow Engine | Simulation Mode | No Hardware Connected"
        )

        self.setStatusBar(status)

    # ==========================================
    # WORKFLOW STATUS
    # ==========================================

    def is_workflow_active(self):

        dashboard = getattr(
            self,
            "dashboard",
            None
        )

        if dashboard is None:
            return False

        engine = getattr(
            dashboard,
            "engine",
            None
        )

        if engine is None:
            return False

        # --------------------------------------
        # CHECK WORKFLOW STATE
        # --------------------------------------

        if getattr(engine, "running", False):
            return True

        if getattr(engine, "waiting", False):
            return True

        # --------------------------------------
        # CHECK AC VOLT CONFIRMATION WORKER
        # --------------------------------------

        ac_volt_worker = getattr(
            engine,
            "ac_volt_worker",
            None
        )

        if (
            ac_volt_worker is not None
            and ac_volt_worker.isRunning()
        ):
            return True

        # --------------------------------------
        # CHECK OTHER MEASUREMENT WORKERS
        # --------------------------------------

        measurement_workers = getattr(
            engine,
            "measurement_workers",
            []
        )

        for worker in measurement_workers:

            if worker.isRunning():
                return True

        if getattr(engine, "active_power_supply_id", None) is not None:
            return True

        power_supply_worker = getattr(
            engine,
            "pcr500m_power_supply_worker",
            None
        )
        if power_supply_worker is not None:
            return True

        return False

    def create_nav_button(
        self,
        text,
        index,
        layout,
        icon_filename=None
    ):
        button = QPushButton(text)
        button.setObjectName("NavButton")
        button.setCheckable(True)

        if icon_filename:
            icon_path = self.icon_root / icon_filename

            if icon_path.is_file():
                button.setIcon(QIcon(str(icon_path)))
                button.setIconSize(QSize(20, 20))
            else:
                self.logger.warning(f"Icon not found: {icon_path}")

        button.clicked.connect(
            lambda checked=False, i=index: self.navigate(i)
        )

        layout.addWidget(button)
        self.nav_buttons.append(button)

    def navigate(self, index):

        if not self.operator:

            QMessageBox.warning(
                self,
                "Operator Required",
                "Please login first."
            )

            return

        if (
            index not in (0, 1)
            and self.operator.get("role") != "admin"
        ):
            QMessageBox.warning(
                self,
                "Admin Required",
                "Halaman konfigurasi hanya dapat diakses oleh admin."
            )
            return

        self.stack.setCurrentIndex(index)

        if index == 1:
            self.history_page.refresh_history()

        if index == 2:
            self.model_management_page.refresh_models()
        
        if index == 3:
            self.mapping_page.refresh_models()

        if index == 4:
            self.sequence_page.refresh_model_list()

        if index == 5:
            self.instrument_page.refresh_instrument_list()

        if index == 6:
            self.operator_management_page.refresh_operators()

        titles = [
            "Test Execution",
            "Test History",
            "Model Management",
            "Serial Mapping Configuration",
            "Sequence Configuration",
            "Instrument Configuration",
            "Operator Management",
        ]
        
        self.page_heading.setText(titles[index])

        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)

    def apply_role_permissions(self):

        is_admin = (
            self.operator is not None
            and self.operator.get("role") == "admin"
        )

        for index, button in enumerate(self.nav_buttons):
            button.setVisible(is_admin or index < 2)

        if self.configuration_caption is not None:
            self.configuration_caption.setVisible(is_admin)

    def show_operator_login(self):

        dialog = OperatorDialog(self)

        if dialog.exec():
            self.operator = dialog.operator

            self.apply_role_permissions()

            self.dashboard.set_operator(
                self.operator
            )

            self.operator_side_label.setText(
                f'Operator: {self.operator["name"]}\n'
                f'ID: {self.operator["id"]}\n'
                f'Role: {self.operator["role"].title()}'
            )

            self.navigate(0)

            QTimer.singleShot(
                0,
                self.dashboard.serial_input.setFocus
            )

        elif self.operator is None:

            self.close()

    def on_operator_updated(self, previous, updated):

        if (
            self.operator is None
            or self.operator.get("id") != previous.get("id")
        ):
            return

        self.operator = updated
        self.dashboard.set_operator(self.operator)
        self.operator_side_label.setText(
            f'Operator: {self.operator["name"]}\n'
            f'ID: {self.operator["id"]}\n'
            f'Role: {self.operator["role"].title()}'
        )
        self.apply_role_permissions()

        if self.operator["role"] != "admin":
            self.navigate(0)

    def on_operator_deleted(self, deleted):

        if (
            self.operator is None
            or self.operator.get("id") != deleted.get("id")
        ):
            return

        self.operator = None
        self.operator_side_label.setText(
            "Operator: Not logged in"
        )
        self.apply_role_permissions()
        self.show_operator_login()

    def logout(self):

        engine = self.dashboard.engine

        if engine and self.is_workflow_active():

            QMessageBox.warning(
                self,
                "Sequence Running",
                "Abort sequence before logout."
            )

            return

        answer = QMessageBox.question(
            self,
            "Logout",
            "End current operator session?",
            QMessageBox.Yes | QMessageBox.No
        )

        if answer == QMessageBox.Yes:

            self.operator = None

            self.operator_side_label.setText(
                "Operator: Not logged in"
            )

            self.show_operator_login()

    def _close_after_workflow_stop(self):
        if self._close_after_workflow:
            QTimer.singleShot(0, self.close)

    def closeEvent(self, event):
        engine = self.dashboard.engine
        if self._close_after_workflow and (
            engine is None
            or (
                engine.pcr500m_power_supply_worker is None
                and not engine.is_running
            )
        ):
            event.accept()
            return

        if engine and (
            engine.is_running
            or engine.pcr500m_power_supply_worker is not None
            or engine.active_power_supply_id is not None
        ):
            self._close_after_workflow = True
            event.ignore()
            if engine.is_running:
                self.dashboard.abort_sequence()
            else:
                engine.stop()
            return

        event.accept()