from app.storage.csv_storage import CSVStorage
from app.storage.result_validator import ResultValidator
from app.utils.app_paths import AppPaths
from app.workflows.base_step import BaseStep, StepOutcome


class SaveToCSVStep(BaseStep):

    step_type = "save_to_csv"

    def execute(self, context):
        source = self.parameters.get("source", "result")

        if not isinstance(source, str) or not source.strip():
            return StepOutcome(
                success=False,
                message="Result source must be a non-empty context path."
            )

        if not context.has(source):
            return StepOutcome(
                success=False,
                message=f"Result data not found: {source}"
            )

        result_record = context.get(source)

        try:
            validated_record = ResultValidator.validate(result_record)
            file_path = AppPaths.resolve_app_path(
                self.parameters.get(
                    "file",
                    "data/test_results_export.csv"
                ),
                label="CSV file"
            )

            if file_path.suffix.lower() != ".csv":
                raise ValueError("CSV file path must have a .csv extension.")

            record_id = CSVStorage(file_path).save_result(validated_record)

            context.set("csv.record_id", record_id)
            context.set("csv.status", "SAVED")

            return StepOutcome(
                success=True,
                message=f"Result saved to CSV: {file_path}",
                data={
                    "record_id": record_id,
                    "file": str(file_path),
                    "status": "SAVED"
                }
            )

        except Exception as error:
            context.set("csv.status", "FAILED")

            return StepOutcome(
                success=False,
                message=f"Save to CSV failed: {error}"
            )
