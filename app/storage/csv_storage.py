
import csv

from pathlib import Path

from app.utils.result_export import build_result_export_row


class CSVStorage:

    def __init__(self, file_path):

        self.file_path = Path(file_path)

        self.file_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    def _reject_previous_format(self):
        if not self.file_path.exists():
            return

        with self.file_path.open(
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            reader = csv.reader(file)

            existing_rows = list(reader)

        if existing_rows and (
            existing_rows[0][0:2] == ["test_id", "timestamp"]
            or "result_json" in existing_rows[0]
        ):
            raise ValueError(
                "CSV file uses the previous header format. "
                "Choose a new file path for headerless results."
            )

    def save_result(self, result_record):

        export_row = build_result_export_row(result_record)
        self._reject_previous_format()

        with self.file_path.open(
            "a",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            writer = csv.writer(file)
            writer.writerow(export_row)

            file.flush()

        return result_record["system"]["test_id"]
