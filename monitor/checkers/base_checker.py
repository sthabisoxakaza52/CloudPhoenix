import abc
from typing import Dict, Any

class BaseChecker(abc.ABC):
    """
    Abstract base class for all infrastructure checkers.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    @abc.abstractmethod
    def check(self, resource: Dict[str, Any]) -> bool:
        """
        Check the health/state of the resource.
        Returns True if healthy/expected, False otherwise.
        """
        pass

    @abc.abstractmethod
    def remediate(self, resource: Dict[str, Any]) -> bool:
        """
        Attempt to remediate an unhealthy resource.
        Returns True if remediation was successful, False otherwise.
        """
        pass
