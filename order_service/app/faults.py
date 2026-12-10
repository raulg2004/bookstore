import os

class SimulatedCrash(Exception):
    """it is for the process dying at an unlucky moment"""

class Faults:
    """switches we can flip while the system runs (PUT /admin/faults) to break things on purpose"""
    def __init__(self) -> None:
        #order service: crash right after the DB commit
        self.crash_after_commit = os.environ.get("CRASH_AFTER_COMMIT", "false").lower() == "true"
        #every service: the outbox relay sends each message twice
        self.duplicate_publish = False
        #payment service: decline every charge
        self.fail_payments = False
        #delivery service: fail every delivery
        self.fail_deliveries = False
        #order service: switch the Redis lock OFF to show the problem it solves
        self.disable_isolation = False

    def as_dict(self) -> dict: #current value of every switch, shown by GET /admin/faults
        return dict(vars(self))
faults = Faults() #one shared instance for the whole service
