"""Authentication, RBAC, MFA, user administration, and audit endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import AuditLog, Role, RolePermission, User
from app.schemas.identity import (
    AuditLogRead,
    LoginRequest,
    MFASetupResponse,
    MFAVerifyRequest,
    OrganizationRegisterRequest,
    PermissionRead,
    RefreshTokenRequest,
    RoleCreateRequest,
    RoleRead,
    TokenPairResponse,
    UserCreateRequest,
    UserRead,
)
from app.services.auth_service import (
    authenticate_user,
    create_custom_role,
    create_org_user,
    enable_mfa,
    ensure_default_permissions,
    refresh_session,
    register_organization,
    revoke_user_session,
    serialize_user,
    setup_mfa,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=TokenPairResponse, status_code=status.HTTP_201_CREATED)
async def register_org(
    payload: OrganizationRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Register a new retail organization and bootstrap its admin account."""
    client_ip = request.client.host if request.client else ""
    ua = request.headers.get("User-Agent", "")
    return await register_organization(db, payload, ip_address=client_ip, user_agent=ua)


@router.post("/login", response_model=TokenPairResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Authenticate with email/password (and optional TOTP MFA code)."""
    client_ip = request.client.host if request.client else ""
    ua = request.headers.get("User-Agent", "")
    return await authenticate_user(db, payload, ip_address=client_ip, user_agent=ua)


@router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    payload: RefreshTokenRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Rotate refresh token and issue a fresh token pair."""
    client_ip = request.client.host if request.client else ""
    ua = request.headers.get("User-Agent", "")
    return await refresh_session(db, payload.refresh_token, ip_address=client_ip, user_agent=ua)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: RefreshTokenRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke the provided refresh session."""
    await revoke_user_session(db, current_user, payload.refresh_token)


@router.get("/me", response_model=UserRead)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Return the authenticated user's profile, role, and permission set."""
    return await serialize_user(db, current_user)


@router.post("/mfa/setup", response_model=MFASetupResponse)
async def mfa_setup(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MFASetupResponse:
    """Generate TOTP MFA secret and authenticator provisioning URI."""
    secret, uri = await setup_mfa(db, current_user)
    return MFASetupResponse(secret=secret, provisioning_uri=uri)


@router.post("/mfa/enable", response_model=UserRead)
async def mfa_enable(
    payload: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Verify TOTP code and activate MFA for the current user."""
    await enable_mfa(db, current_user, payload.code)
    return await serialize_user(db, current_user)


@router.get("/permissions", response_model=list[PermissionRead])
async def list_permissions(
    _: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> list[PermissionRead]:
    """List all platform permissions."""
    perm_map = await ensure_default_permissions(db)
    sorted_perms = sorted(perm_map.values(), key=lambda x: x.code)
    return [PermissionRead.model_validate(p) for p in sorted_perms]


@router.get("/roles", response_model=list[RoleRead])
async def list_roles(
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> list[RoleRead]:
    """List all roles defined in the current organization."""
    stmt = (
        select(Role)
        .where(Role.organization_id == current_user.organization_id)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .order_by(Role.name)
    )
    roles = list((await db.execute(stmt)).scalars().all())
    return [
        RoleRead(
            id=r.id,
            organization_id=r.organization_id,
            name=r.name,
            description=r.description,
            is_system=r.is_system,
            permissions=sorted(rp.permission.code for rp in r.role_permissions if rp.permission),
        )
        for r in roles
    ]


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreateRequest,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> RoleRead:
    """Create a custom organization role."""
    role = await create_custom_role(db, current_user, payload)
    stmt = (
        select(Role)
        .where(Role.id == role.id)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
    )
    loaded = (await db.execute(stmt)).scalar_one()
    return RoleRead(
        id=loaded.id,
        organization_id=loaded.organization_id,
        name=loaded.name,
        description=loaded.description,
        is_system=loaded.is_system,
        permissions=sorted(rp.permission.code for rp in loaded.role_permissions if rp.permission),
    )


@router.get("/users", response_model=PaginatedResponse[UserRead])
async def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[UserRead]:
    """List paginated staff users in the current organization."""
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(User)
        .where(User.organization_id == current_user.organization_id)
        .order_by(User.created_at.desc())
    )
    users, total, total_pages = await paginate_scalars(db, stmt, params)
    serialized = [await serialize_user(db, u) for u in users]
    return PaginatedResponse[UserRead](
        items=serialized,
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Create a staff user in the current organization."""
    client_ip = request.client.host if request.client else ""
    return await create_org_user(db, current_user, payload, ip_address=client_ip)


@router.get("/audit-logs", response_model=PaginatedResponse[AuditLogRead])
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogRead]:
    """List immutable security and administrative audit logs."""
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == current_user.organization_id)
        .order_by(desc(AuditLog.created_at))
    )
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[AuditLogRead](
        items=[AuditLogRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )
