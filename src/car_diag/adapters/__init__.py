"""Vehicle hardware & simulator adapters."""

from car_diag.adapters.base import VehicleAdapter
from car_diag.adapters.can_bus import CanBusAdapter
from car_diag.adapters.obd_serial import ObdSerialAdapter
from car_diag.adapters.simulator import SCENARIOS, SimulatorAdapter

__all__ = [
    "CanBusAdapter",
    "ObdSerialAdapter",
    "SCENARIOS",
    "SimulatorAdapter",
    "VehicleAdapter",
]
