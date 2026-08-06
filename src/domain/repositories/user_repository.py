from abc import ABC, abstractmethod

from src.domain.entities import User


class UserRepository(ABC):
    """
    Interface/Abstract Base Class defining required operations
    for storing, retrieving, and updating User domain entities.
    """

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None:
        """Retrieves a user entity by their unique email."""
        pass

    @abstractmethod
    async def get_by_id(self, user_id: str) -> User | None:
        """Retrieves a user entity by their unique identifier."""
        pass

    @abstractmethod
    async def save(self, user: User) -> User:
        """Saves/Persists a user entity. Returns the persisted instance."""
        pass
