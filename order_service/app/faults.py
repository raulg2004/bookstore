import os

class SimulatedCrash(Exception):
    """for the process dying at an unlucky moment"""

class Faults:
    crash_after_commit: bool = os.environ.get("CRASH_AFTER_COMMIT", "false").lower() == "true"
faults = Faults()