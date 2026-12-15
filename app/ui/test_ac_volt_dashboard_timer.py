import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import app.ui.dashboard as dashboard_module
from app.ui.dashboard import DashboardPage


def test_elapsed_timer_updates_and_stops():

    app = QApplication.instance()

    if app is None:
        app = QApplication(sys.argv)

    page = DashboardPage()
    page.model_configuration = {
        "sequence": {
            "steps": [
                {
                    "type": "ac_volt_confirmation",
                    "parameters": {
                        "test_parameters": {
                            "evaluation_duration_s": 2
                        }
                    },
                }
            ]
        }
    }
    page.current_step_row = 0

    original_monotonic = dashboard_module.time.monotonic
    clock = [100.0]
    dashboard_module.time.monotonic = lambda: clock[0]

    try:
        page.on_ac_volt_status_changed(
            "AC Volt Confirmation is running..."
        )

        assert page.ac_volt_timer_label.text() == (
            "AC Volt Confirmation: 0.0 / 2.0 s"
        )
        assert page.ac_volt_timer.isActive()

        clock[0] = 100.46
        page.update_ac_volt_timer()
        assert page.ac_volt_timer_label.text() == (
            "AC Volt Confirmation: 0.5 / 2.0 s"
        )

        clock[0] = 102.0
        page.update_ac_volt_timer()
        assert page.ac_volt_timer_label.text() == (
            "AC Volt Confirmation: 2.0 / 2.0 s"
        )
        assert not page.ac_volt_timer.isActive()

        page.finish_ac_volt_timer({"elapsed_s": 2.1})
        assert page.ac_volt_timer_label.text() == (
            "AC Volt Confirmation: 2.1 s"
        )

    finally:
        page.ac_volt_timer.stop()
        page.close()
        dashboard_module.time.monotonic = original_monotonic


if __name__ == "__main__":
    test_elapsed_timer_updates_and_stops()
