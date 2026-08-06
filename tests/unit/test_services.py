import pytest

from src.application.services.auth_service import AuthService
from src.application.services.health_service import HealthService
from src.core.exceptions import AuthenticationException
from src.infrastructure.repositories.user_repository import InMemoryUserRepository


@pytest.mark.anyio
async def test_health_service_metrics() -> None:
    """
    Verifies HealthService correctly gathers details like version, name, and environment.
    """
    service = HealthService()
    status = await service.get_health_status()

    assert status["status"] == "healthy"
    assert "app_name" in status
    assert "version" in status
    assert "uptime_seconds" in status
    assert status["checks"]["database"] == "connected"

    version_info = await service.get_version_info()
    assert version_info["app_name"] == status["app_name"]
    assert version_info["version"] == status["version"]


@pytest.mark.anyio
async def test_auth_service_successful_login() -> None:
    """
    Verifies that valid credentials return a JWT token.
    """
    repo = InMemoryUserRepository()
    # Initial admin seeded automatically: admin@chronos.ai / supersecureadminpassword123
    auth_service = AuthService(user_repository=repo)

    token = await auth_service.authenticate_user(
        email="admin@chronos.ai",
        plain_password="supersecureadminpassword123",
    )
    assert token is not None
    assert isinstance(token, str)


@pytest.mark.anyio
async def test_auth_service_invalid_login() -> None:
    """
    Verifies that incorrect credentials raise an AuthenticationException.
    """
    repo = InMemoryUserRepository()
    auth_service = AuthService(user_repository=repo)

    with pytest.raises(AuthenticationException) as exc_info:
        await auth_service.authenticate_user(
            email="admin@chronos.ai",
            plain_password="incorrect_password",
        )
    assert "Invalid email or password" in str(exc_info.value)


@pytest.mark.anyio
async def test_auth_service_inactive_user() -> None:
    """
    Verifies that inactive user authentication attempt fails.
    """
    repo = InMemoryUserRepository()
    auth_service = AuthService(user_repository=repo)

    # Disable the user
    user = await repo.get_by_email("admin@chronos.ai")
    assert user is not None
    user.is_active = False
    await repo.save(user)

    with pytest.raises(AuthenticationException) as exc_info:
        await auth_service.authenticate_user(
            email="admin@chronos.ai",
            plain_password="supersecureadminpassword123",
        )
    assert "User account is inactive" in str(exc_info.value)


@pytest.mark.anyio
async def test_auth_service_token_validation() -> None:
    """
    Verifies that a generated token can be successfully validated.
    """
    repo = InMemoryUserRepository()
    auth_service = AuthService(user_repository=repo)

    token = await auth_service.authenticate_user(
        email="admin@chronos.ai",
        plain_password="supersecureadminpassword123",
    )

    resolved_user = await auth_service.get_user_from_token(token)
    assert resolved_user is not None
    assert resolved_user.email == "admin@chronos.ai"


@pytest.mark.anyio
async def test_auth_service_invalid_token_validation() -> None:
    """
    Verifies that validating an invalid or garbled token raises AuthenticationException.
    """
    repo = InMemoryUserRepository()
    auth_service = AuthService(user_repository=repo)

    with pytest.raises(AuthenticationException) as exc_info:
        await auth_service.get_user_from_token("garbled.invalid.token")

    assert "Invalid or expired authentication token" in str(exc_info.value)
