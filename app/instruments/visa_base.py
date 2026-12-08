import pyvisa
from pyvisa.constants import ControlFlow, Parity, StopBits

from app.instruments.base_instrument import BaseInstrument


_PARITY_MAP = {
    "NONE": Parity.none,
    "ODD": Parity.odd,
    "EVEN": Parity.even,
    "MARK": Parity.mark,
    "SPACE": Parity.space,
}

_STOP_BITS_MAP = {
    1: StopBits.one,
    "1": StopBits.one,
    1.5: StopBits.one_and_a_half,
    "1.5": StopBits.one_and_a_half,
    2: StopBits.two,
    "2": StopBits.two,
}

_FLOW_CONTROL_MAP = {
    "NONE": ControlFlow.none,
    "XON_XOFF": ControlFlow.xon_xoff,
    "RTS_CTS": ControlFlow.rts_cts,
    "DTR_DSR": ControlFlow.dtr_dsr,
}


class BaseVisaInstrument(BaseInstrument):
    """Shared PyVISA connection and SCPI communication helpers."""

    instrument_label = "Instrument"

    def __init__(self, configuration):
        self.configuration = configuration
        self.connection_config = configuration.get("connection", {})
        self.command_config = configuration.get("commands", {})
        self.resource_manager = None
        self.instrument = None
        self.connected = False

    def _open_visa_resource(
        self,
        *,
        default_timeout=5000,
        default_read_termination="\n",
        default_write_termination="\n",
        missing_resource_message="VISA resource is not configured.",
        mark_connected_early=False,
    ):
        resource = self.connection_config.get("resource")
        if not resource:
            raise ValueError(missing_resource_message)

        backend = str(self.connection_config.get("backend", "")).strip()
        if backend:
            self.resource_manager = pyvisa.ResourceManager(backend)
        else:
            self.resource_manager = pyvisa.ResourceManager()

        self.instrument = self.resource_manager.open_resource(resource)
        if mark_connected_early:
            self.connected = True

        self.instrument.timeout = int(
            self.connection_config.get("timeout", default_timeout)
        )
        self.instrument.read_termination = self.connection_config.get(
            "read_termination", default_read_termination
        )
        self.instrument.write_termination = self.connection_config.get(
            "write_termination", default_write_termination
        )

    def _apply_serial_settings(
        self,
        *,
        default_baud_rate=19200,
        default_data_bits=8,
        default_parity="NONE",
        default_stop_bits=1,
        default_flow_control="XON_XOFF",
    ):
        self._require_connection()
        self.instrument.baud_rate = int(
            self.connection_config.get("baud_rate", default_baud_rate)
        )
        self.instrument.data_bits = int(
            self.connection_config.get("data_bits", default_data_bits)
        )

        parity_key = str(
            self.connection_config.get("parity", default_parity)
        ).strip().upper()
        if parity_key not in _PARITY_MAP:
            raise ValueError(f"Unsupported serial parity: {parity_key}")
        self.instrument.parity = _PARITY_MAP[parity_key]

        stop_bits_raw = self.connection_config.get("stop_bits", default_stop_bits)
        stop_bits_key = (
            str(stop_bits_raw).strip()
            if isinstance(stop_bits_raw, str)
            else stop_bits_raw
        )
        if stop_bits_key not in _STOP_BITS_MAP:
            raise ValueError(f"Unsupported serial stop_bits: {stop_bits_raw}")
        self.instrument.stop_bits = _STOP_BITS_MAP[stop_bits_key]

        flow_key = str(
            self.connection_config.get("flow_control", default_flow_control)
        ).strip().upper()
        if flow_key not in _FLOW_CONTROL_MAP:
            raise ValueError(f"Unsupported serial flow_control: {flow_key}")
        self.instrument.flow_control = _FLOW_CONTROL_MAP[flow_key]

    def _close_visa_resources(self):
        instrument = self.instrument
        resource_manager = self.resource_manager
        try:
            if instrument is not None:
                instrument.close()
        finally:
            self.instrument = None
            self.connected = False
            self.resource_manager = None
            if resource_manager is not None:
                resource_manager.close()

    def _require_connection(self):
        if not self.connected or self.instrument is None:
            raise RuntimeError(f"{self.instrument_label} is not connected.")

    def _write(self, command):
        self._require_connection()
        self.instrument.write(command)

    def _query(self, command):
        self._require_connection()
        return self.instrument.query(command).strip()
