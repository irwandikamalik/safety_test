from app.workflows.base_step import BaseStep, StepOutcome


class PCR500MPowerSupplyStep(BaseStep):

    step_type = "pcr500m_power_supply"

    def execute(self, context):
        parameters = self.parameters
        power_supply = parameters.get("power_supply")

        if not power_supply:
            return StepOutcome(
                success=False,
                message="PCR500M power_supply is missing."
            )

        return StepOutcome(
            success=True,
            message="PCR500M power-on requested.",
            interaction={
                "type": self.step_type,
                "step_id": self.step_id,
                "name": self.name,
                "parameters": parameters,
            },
        )


class PCR500MPowerSupplyOffStep(BaseStep):

    step_type = "pcr500m_power_supply_off"

    def execute(self, context):
        power_supply = self.parameters.get("power_supply")

        if not power_supply:
            return StepOutcome(
                success=False,
                message="PCR500M power_supply is missing."
            )

        return StepOutcome(
            success=True,
            message="PCR500M power-off requested.",
            interaction={
                "type": self.step_type,
                "step_id": self.step_id,
                "name": self.name,
                "parameters": self.parameters,
            },
        )
