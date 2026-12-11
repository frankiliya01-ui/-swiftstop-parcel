"""v4_interfaces.py — the framework for the parts Version 4 does not fully implement.

The prototype simulates hardware and outside services. Each one has an interface (Protocol) here and a
simulated class that the demo uses. A later version swaps the simulated class for a real one without
touching cedar_core.py.

  Interface         Real thing it stands for                       Simulated by
  ----------------  ---------------------------------------------  -----------------------------
  MessageGateway    SMS provider, app push, printed paper slips    SimMessageGateway
  LockerController  The locker hardware (open, status, master key)  SimLockerController
  SensorFeed        Temperature / sound / door / camera heartbeats SimSensorFeed
  PlatformClient    The courier platform's API (claims, reports)   SimPlatformClient
  FootageArchive    Camera recorder with retention and holds       SimFootageArchive
  OnCallPager       Phones of the attendant, manager, welfare      SimOnCallPager
"""
from __future__ import annotations

from typing import Protocol


class MessageGateway(Protocol):
    def send(self, resident: str, channel: str, text: str) -> bool:
        """Return True only when delivery is confirmed (an SMS receipt, a slip handed over)."""


class LockerController(Protocol):
    def unlock(self, locker_id: str) -> bool: ...
    def status(self, locker_id: str) -> str: ...          # "closed" | "open" | "forced" | "offline"


class SensorFeed(Protocol):
    def read(self) -> list[dict]:
        """[{sensor_id, kind, locker, value, minute}] — missing heartbeats mean UNKNOWN, not safe."""


class PlatformClient(Protocol):
    def file_report(self, evidence_pack: dict) -> str: ...  # returns a case number
    def sync(self, actions: list[dict]) -> int: ...          # returns how many were accepted


class FootageArchive(Protocol):
    def hold(self, start_minute: int, end_minute: int, case_id: str) -> str: ...
    def purge_older_than(self, days: int) -> int: ...


class OnCallPager(Protocol):
    def page(self, who: str, message: str) -> bool: ...


# ---------------------------------------------------------------- simulated versions used by the demo
class SimMessageGateway:
    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()
        self.outbox: list[tuple[str, str, str]] = []

    def send(self, resident: str, channel: str, text: str) -> bool:
        self.outbox.append((resident, channel, text))
        return not (channel == "SMS" and resident in self.failing)


class SimLockerController:
    def __init__(self, online: bool = True) -> None:
        self.online = online
        self.opened: list[str] = []

    def unlock(self, locker_id: str) -> bool:
        if not self.online:
            return False                      # the procedure then sends the master-key holder
        self.opened.append(locker_id)
        return True

    def status(self, locker_id: str) -> str:
        return "open" if locker_id in self.opened else ("closed" if self.online else "offline")


class SimSensorFeed:
    def __init__(self, readings: list[dict] | None = None) -> None:
        self.readings = readings or []

    def read(self) -> list[dict]:
        return list(self.readings)


class SimPlatformClient:
    def __init__(self) -> None:
        self.reports: list[dict] = []
        self.synced: list[dict] = []

    def file_report(self, evidence_pack: dict) -> str:
        self.reports.append(evidence_pack)
        return f"CASE-{len(self.reports):04d}"

    def sync(self, actions: list[dict]) -> int:
        self.synced.extend(actions)
        return len(actions)


class SimFootageArchive:
    def __init__(self) -> None:
        self.holds: list[tuple[int, int, str]] = []

    def hold(self, start_minute: int, end_minute: int, case_id: str) -> str:
        self.holds.append((start_minute, end_minute, case_id))
        return f"clip {start_minute}-{end_minute} held for {case_id}"

    def purge_older_than(self, days: int) -> int:
        return 0


class SimOnCallPager:
    def __init__(self, answering: set[str] | None = None) -> None:
        self.answering = answering if answering is not None else {"Attendant on duty"}
        self.pages: list[tuple[str, str]] = []

    def page(self, who: str, message: str) -> bool:
        self.pages.append((who, message))
        return who in self.answering
