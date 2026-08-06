from src.core.config import settings
from src.core.security import hash_password
from src.domain.entities import User
from src.domain.repositories.user_repository import UserRepository


class InMemoryUserRepository(UserRepository):
    """
    Concrete implementation of UserRepository utilizing an in-memory dictionary.
    Useful for local testing, development, and bootstrap operations.
    Seeds the initial admin user from env variables on instantiation.
    """

    def __init__(self) -> None:
        self._users: dict[str, User] = {}
        self._seed_initial_admin()

    def _seed_initial_admin(self) -> None:
        """
        Seeds the initial administrator account.
        """
        admin_user = User(
            email=settings.INITIAL_ADMIN_EMAIL,
            hashed_password=hash_password(settings.INITIAL_ADMIN_PASSWORD),
            role="admin",
        )
        self._users[admin_user.email] = admin_user

    async def get_by_email(self, email: str) -> User | None:
        """
        Looks up a user by email in the in-memory map.
        """
        return self._users.get(email)

    async def get_by_id(self, user_id: str) -> User | None:
        """
        Looks up a user by unique identifier.
        """
        for user in self._users.values():
            if user.id == user_id:
                return user
        return None

    async def save(self, user: User) -> User:
        """
        Stores the user domain entity.
        """
        self._users[user.email] = user
        return user
