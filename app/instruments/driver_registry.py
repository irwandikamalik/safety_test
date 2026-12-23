
from app.instruments.simulation_instrument import (
    SimulationInstrument
)

from app.instruments.generic_scpi_instrument import (
    GenericSCPIInstrument
)

from app.instruments.kikusui_tos9302_instrument import (
    KikusuiTOS9302Instrument
)

from app.instruments.kikusui_tos7301_instrument import (
    KikusuiTOS7301Instrument
)

from app.instruments.kikusui_pcr500m_instrument import (
    KikusuiPCR500MInstrument
)


class DriverRegistry:

    def __init__(self):

        self._drivers = {}

        self.register(
            "simulation",
            SimulationInstrument
        )

        self.register(
            "generic_scpi",
            GenericSCPIInstrument
        )

        self.register(
            "kikusui_tos9302",
            KikusuiTOS9302Instrument
        )

        self.register(
            "kikusui_tos7301",
            KikusuiTOS7301Instrument
        )

        self.register(
            "kikusui_pcr500m",
            KikusuiPCR500MInstrument
        )

    def register(self, driver_id, driver_class):

        if not isinstance(driver_id, str) or not driver_id:
            raise ValueError(
                "Driver ID must be a non-empty string."
            )

        if not isinstance(driver_class, type):
            raise TypeError(
                "Driver class must be a class."
            )

        self._drivers[driver_id] = driver_class

    def get_driver(self, driver_id):

        driver_class = self._drivers.get(driver_id)

        if driver_class is None:
            raise ValueError(
                f"Driver is not registered: {driver_id}"
            )

        return driver_class

    def create(self, driver_id, configuration):

        driver_class = self.get_driver(driver_id)

        return driver_class(configuration)

    def available_drivers(self):

        return list(self._drivers.keys())
