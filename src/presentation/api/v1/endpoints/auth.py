from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.application.services.auth_service import AuthService
from src.application.use_cases import LoginUseCase
from src.domain.entities import User
from src.domain.repositories.user_repository import UserRepository
from src.infrastructure.repositories.user_repository import InMemoryUserRepository
from src.presentation.schemas import (
    ErrorResponse,
    LoginRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter()
security = HTTPBearer()

# Singleton mock database repository shared across endpoint handlers
_user_repository = InMemoryUserRepository()


def get_user_repository() -> UserRepository:
    """
    Dependency provider supplying the active UserRepository instance.
    """
    return _user_repository


def get_auth_service(
    repo: UserRepository = Depends(get_user_repository),
) -> AuthService:
    """
    Dependency provider supplying AuthService configured with UserRepository.
    """
    return AuthService(user_repository=repo)


def get_login_use_case(
    service: AuthService = Depends(get_auth_service),
) -> LoginUseCase:
    """
    Dependency provider supplying LoginUseCase.
    """
    return LoginUseCase(auth_service=service)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """
    Dependency resolver that extracts the bearer token, decodes it, and retrieves
    the matching User domain entity. Raises AuthenticationException if invalid.
    """
    token = credentials.credentials
    return await auth_service.get_user_from_token(token)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Authenticate User Credentials",
    description="Verifies user password and returns signed JWT access token.",
)
async def login(
    payload: LoginRequest,
    use_case: LoginUseCase = Depends(get_login_use_case),
) -> TokenResponse:
    token = await use_case.execute(email=payload.email, plain_password=payload.password)
    return TokenResponse(access_token=token, token_type="bearer")


@router.post(
    "/register",
    response_model=UserResponse,
    responses={400: {"model": ErrorResponse}},
    summary="Register New User Account",
    description="Creates a new active user account in the in-memory or persisted store.",
)
async def register_user(
    payload: LoginRequest,
    repo: UserRepository = Depends(get_user_repository),
) -> UserResponse:
    existing_user = await repo.get_by_email(payload.email)
    if existing_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="User with this email already exists")

    from src.core.security import hash_password
    new_user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    saved_user = await repo.save(new_user)
    return UserResponse.model_validate(saved_user)


@router.get(
    "/me",
    response_model=UserResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Get Authenticated User Profile",
    description="Retrieves domain record details of the current authorized request context.",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    return UserResponse.model_validate(current_user)

