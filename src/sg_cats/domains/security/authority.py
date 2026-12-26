from enum import Enum


class Actor(Enum):
    REVIEWER = "local-operator"
    WORKER = "worker"
    CLI = "cli"
    IMPORTER = "importer"


def require_reviewer(actor):
    if actor is not Actor.REVIEWER:
        raise PermissionError("Interactive review required")
