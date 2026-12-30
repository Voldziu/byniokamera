"""Errors raised by the core façade."""


class BynioKameraError(Exception):
    """Base class for expected, user-reportable errors."""


class LibraryBusyError(BynioKameraError):
    """Another import or reorganize holds the Library lock."""


class InsufficientSpaceError(BynioKameraError):
    """The Library's volume has less free space than the Import needs."""

    def __init__(self, needed: int, free: int) -> None:
        super().__init__(f"need {needed} bytes, only {free} free")
        self.needed = needed
        self.free = free


class ClearCardRefusedError(BynioKameraError):
    """Clearing the Card is not allowed because the Import had failures."""


class LibraryUnavailableError(BynioKameraError):
    """The Library folder (and so the Index) is not reachable, e.g. its disk is unplugged."""

    def __init__(self, path: object) -> None:
        super().__init__(f"library not available: {path}")
        self.path = path
