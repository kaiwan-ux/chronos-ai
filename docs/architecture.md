# Chronos AI - Architectural Blueprint

This document details the architectural foundation of **Chronos AI**. The platform is structured around **Clean Architecture** principles to separate core business logic from delivery mechanisms, databases, and frameworks.

## Core Principles

1. **Independent of Frameworks**: The business rules (Domain & Application layers) do not depend on FastAPI, database drivers, or any other library. FastAPI is treated as a delivery mechanism.
2. **Testable**: Business rules can be tested in isolation without spinning up databases, web servers, or external services.
3. **Independent of UI**: The presentation layer (REST API endpoints) is decoupled and could easily be swapped for a CLI or gRPC interface in the future.
4. **Independent of Database**: Data storage is abstracted via Repository Interfaces. Switching from the current in-memory store to Postgres, MongoDB, or Qdrant requires zero changes to the Core Application layer.

---

## Architectural Layers

```mermaid
graph TD
    subgraph Presentation ["Presentation Layer"]
        Routers[API Routers]
        Schemas[Pydantic Schemas]
    end

    subgraph Application ["Application Layer"]
        Services[AuthService / HealthService]
        UseCases[LoginUseCase]
        Interfaces[UserRepository ABC]
    end

    subgraph Domain ["Domain Layer"]
        Entities[User Dataclass]
    end

    subgraph Infrastructure ["Infrastructure Layer"]
        InMemory[InMemoryUserRepository]
        Database[Database Session Skeleton]
        Security[JWT / Hashing helpers]
        Config[Pydantic Settings]
        Logging[JSON Log Formatter]
    end

    Routers --> Services
    Routers --> Schemas
    Services --> Entities
    Services --> Interfaces
    InMemory -.-> Interfaces
    InMemory --> Entities
    Security -.-> Services
```

### 1. Domain Layer (`src/domain/`)
The centermost layer. Contains pure business logic representation.
- **Entities**: Core business objects (e.g. `User`). Modeled as Python standard `dataclasses` with no external dependencies.
- **Repository Interfaces**: Abstract base classes (e.g. `UserRepository`) defining required operations. The domain layer dictates *how* storage should behave, but doesn't implement it.

### 2. Application Layer (`src/application/`)
Implements specific operations or use cases of the platform.
- **Services**: Classes (e.g. `AuthService`, `HealthService`) orchestrating logical sequences.
- **Use Cases**: Commands/handlers encapsulating a single action (e.g. `LoginUseCase`).
- **Dependencies**: Interacts with the Domain layer and utilizes Repository Interfaces via Dependency Injection.

### 3. Infrastructure Layer (`src/infrastructure/`)
Contains concrete implementations of the abstract interfaces defined in the Domain/Application layers, along with framework configuration.
- **Repositories**: Database access modules (e.g. `InMemoryUserRepository`) inheriting from the domain repository interface.
- **Security**: Cryptography operations (e.g. bcrypt hashing, JWT tokens).
- **Database**: Database session management (e.g. `Database` engine skeleton).

### 4. Presentation Layer (`src/presentation/`)
Responsible for exposing core capabilities to clients.
- **Routers / Endpoints**: FastAPI router paths (e.g. `GET /health`, `POST /login`).
- **Schemas**: Request validation and response DTO definitions utilizing Pydantic V2.

---

## Data and Control Flow

When a client queries a protected endpoint (e.g., `GET /me`):

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Presentation as Router / Middleware (Presentation)
    participant Application as AuthService (Application)
    participant Domain as UserRepository (Interface)
    participant Infrastructure as InMemoryUserRepository (Infra)

    Client->>Presentation: GET /me (Bearer Token)
    Note over Presentation: Middleware generates Correlation ID & logs request
    Presentation->>Application: get_user_from_token(token)
    Note over Application: Decodes JWT claims
    Application->>Domain: get_by_email(email)
    Domain->>Infrastructure: get_by_email(email) (Dynamic Override)
    Infrastructure-->>Domain: User Entity (Data Class)
    Domain-->>Application: User Entity
    Application-->>Presentation: User Entity
    Note over Presentation: Maps User entity to UserResponse Schema
    Presentation-->>Client: 200 OK (User Profile JSON)
```
