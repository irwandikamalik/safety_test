
import json
from pathlib import Path

from app.utils.json_io import write_json_atomic


class JSONStorage:

    def __init__(self, file_path):

        self.file_path = Path(file_path)

        self.file_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    def _check_duplicate(self, records, test_id):

        for item in records:

            if not isinstance(item, dict):
                continue

            system = item.get("system")

            if not isinstance(system, dict):
                continue

            if system.get("test_id") == test_id:
                raise ValueError(
                    f"Duplicate test ID: {test_id}"
                )

    def save_result(self, result_record):

        records = []

        if self.file_path.exists():

            try:
                with self.file_path.open(
                    "r",
                    encoding="utf-8"
                ) as file:

                    records = json.load(file)

            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Existing JSON storage is invalid: {error}"
                ) from error

            if not isinstance(records, list):
                raise ValueError(
                    "JSON storage root must be an array."
                )

        test_id = result_record["system"]["test_id"]

        self._check_duplicate(
            records,
            test_id
        )

        records.append(result_record)
        write_json_atomic(self.file_path, records, allow_nan=False)
        return test_id
