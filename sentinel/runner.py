"""Telemetry publisher runtime.

Author: HAMAILI Ahmed-Imad

The runner owns the simulated shop-floor devices used by the live digital twin.
Each device publishes periodic sensor readings to the MQTT broker. Devices can
be added at runtime from the dashboard, and any device can be switched between a
healthy profile and a fault profile without restarting the process.
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Iterable, List, Set

import numpy as np

from .sensors import fault_reading, normal_reading

_MACHINE_ID_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,23}$")


class SensorRunner:
    """Publishes device telemetry to MQTT at a fixed interval.

    The class deliberately keeps the state small and explicit: a list of device
    identifiers, a fault set, and one MQTT client. This makes it easy to reason
    about what the dashboard controls are doing.
    """

    def __init__(self, mqtt_client, machines: Iterable[str], interval: float = 0.4, seed: int = 7):
        self.client = mqtt_client
        self.interval = interval
        self._machines: List[str] = []
        self._faulting: Set[str] = set()
        self._lock = threading.RLock()
        self._rng = np.random.default_rng(seed)
        self._running = False

        for machine in machines:
            self.add_machine(machine, persist=False)

    def add_machine(self, machine: str, persist: bool = True) -> bool:
        """Add a new device identifier to the publishing loop.

        Returns ``True`` when the machine was added, and ``False`` when it was
        already present. The validation is intentionally strict because the
        identifier becomes part of the MQTT topic path.
        """

        machine = self._normalise_machine_id(machine)
        with self._lock:
            if machine in self._machines:
                return False
            self._machines.append(machine)
            self._machines.sort(key=self._natural_machine_sort)
            if not persist:
                self._faulting.discard(machine)
            return True

    def remove_machine(self, machine: str) -> bool:
        """Remove a device from the publishing loop."""

        machine = self._normalise_machine_id(machine)
        with self._lock:
            if machine not in self._machines:
                return False
            self._machines.remove(machine)
            self._faulting.discard(machine)
            return True

    def inject(self, machine: str) -> None:
        """Mark a machine as faulting."""

        machine = self._normalise_machine_id(machine)
        with self._lock:
            if machine in self._machines:
                self._faulting.add(machine)

    def clear(self, machine: str) -> None:
        """Clear the fault flag for one machine."""

        machine = self._normalise_machine_id(machine)
        with self._lock:
            self._faulting.discard(machine)

    def faulting(self) -> Set[str]:
        """Return a snapshot of the currently faulting machines."""

        with self._lock:
            return set(self._faulting)

    def machines(self) -> List[str]:
        """Return a snapshot of the known machines."""

        with self._lock:
            return list(self._machines)

    def start(self):
        """Start publishing telemetry in the background."""

        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()
        return self

    def stop(self) -> None:
        """Stop the publishing loop and close the MQTT client."""

        self._running = False
        try:
            self.client.disconnect()
        except Exception:
            pass

    def _loop(self) -> None:
        while self._running:
            with self._lock:
                machines = list(self._machines)
                faulting = set(self._faulting)
            for machine in machines:
                reading = fault_reading(self._rng) if machine in faulting else normal_reading(self._rng)
                reading["machine"] = machine
                reading["status"] = "fault" if machine in faulting else "healthy"
                topic = f"factory/{machine}/telemetry"
                self.client.publish(topic, json.dumps(reading), qos=1)
            time.sleep(self.interval)

    @staticmethod
    def _normalise_machine_id(machine: str) -> str:
        machine = str(machine or "").strip().lower()
        if not _MACHINE_ID_PATTERN.match(machine):
            raise ValueError("machine id must start with a letter and contain only letters, digits, '_' or '-'")
        return machine

    @staticmethod
    def _natural_machine_sort(machine: str):
        match = re.match(r"^([a-zA-Z_-]+)(\d+)$", machine)
        if not match:
            return (machine, -1)
        return (match.group(1), int(match.group(2)))
