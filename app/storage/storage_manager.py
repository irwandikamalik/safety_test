
from pathlib import Path

from app.storage.sqlite_storage import SQLiteStorage
from app.storage.csv_storage import CSVStorage
from app.storage.json_storage import JSONStorage
from app.storage.txt_storage import TXTStorage
from app.storage.result_validator import ResultValidator
from app.utils.app_paths import AppPaths


class StorageManager:

    SUPPORTED_TYPES = {
        "sqlite",
        "csv",
        "json",
        "txt"
    }

    def __init__(self, configuration=None):

        self.configuration = dict(configuration or {})
        self.storage = None

        self.initialize()

    def initialize(self):

        storage_type = str(
            self.configuration.get("type", "sqlite")
        ).lower()

        if storage_type not in self.SUPPORTED_TYPES:
            raise ValueError(
                f"Unsupported storage type: {storage_type}"
            )

        if storage_type == "sqlite":

            database_path = self._resolve_path(
                self.configuration.get(
                    "path",
                    "data/test_results_v2.db"
                )
            )

            self.storage = SQLiteStorage(
                database_path=database_path,
                table_name=self.configuration.get(
                    "table",
                    "test_results"
                )
            )

        elif storage_type == "csv":

            file_path = self._resolve_path(
                self.configuration.get(
                    "path",
                    "data/test_results_export.csv"
                )
            )

            self.storage = CSVStorage(file_path)

        elif storage_type == "json":

            file_path = self._resolve_path(
                self.configuration.get(
                    "path",
                    "data/test_results.json"
                )
            )

            self.storage = JSONStorage(file_path)

        elif storage_type == "txt":

            file_path = self._resolve_path(
                self.configuration.get(
                    "path",
                    "data/test_results.txt"
                )
            )

            self.storage = TXTStorage(file_path)

    @staticmethod
    def _resolve_path(path):
        return AppPaths.resolve_app_path(path, label="Storage path")

    def save_result(self, result_record):

        if self.storage is None:
            raise RuntimeError(
                "Storage adapter is not initialized."
            )

        validated_record = ResultValidator.validate(
            result_record
        )

        return self.storage.save_result(
            validated_record
        )