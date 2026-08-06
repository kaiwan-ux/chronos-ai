from src.core.exceptions import AuthenticationException
from src.core.security import create_access_token, decode_access_token, verify_password
from src.domain.entities import User
from src.domain.repositories.user_repository import UserRepository


class AuthService:
    """
    Orchestrates identity and authentication operations.
    Relies on Dependency Inversion (UserRepository abstract class).
    """

    def __init__(self, user_repository: UserRepository) -> None:
        self.user_repository = user_repository

    async def authenticate_user(self, email: str, plain_password: str) -> str:
        """
        Validates login credentials and returns a JWT token.
        Raises AuthenticationException on failure.
        """
        user = await self.user_repository.get_by_email(email)
        if not user:
            raise AuthenticationException("Invalid email or password")

        if not verify_password(plain_password, user.hashed_password):
            raise AuthenticationException("Invalid email or password")

        if not user.is_active:
            raise AuthenticationException("User account is inactive")

        # Return access token
        return create_access_token(subject=user.email)

    async def get_user_from_token(self, token: str) -> User:
        """
        Validates JWT access token, resolves matching User domain entity.
        Raises AuthenticationException on failure.
        """
        payload = decode_access_token(token)
        if not payload or "sub" not in payload:
            raise AuthenticationException("Invalid or expired authentication token")

        email = payload["sub"]
        user = await self.user_repository.get_by_email(email)
        if not user:
            raise AuthenticationException("User credentials could not be verified")

        if not user.is_active:
            raise AuthenticationException("User account is inactive")

        return user
