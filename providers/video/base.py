"""Common VideoProvider interface supporting both browser-based and API-based providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class VideoProvider(ABC):
    """Abstract base class for all video generation providers."""

    provider_id: str = "base"

    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def authenticate(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def get_credit_status(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def submit_generation(self, request: Dict[str, Any]) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def get_generation_status(self, job_id: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def download_result(self, job_id: str, destination: str) -> str:
        pass

    @abstractmethod
    async def cancel_generation(self, job_id: str) -> bool:
        pass
