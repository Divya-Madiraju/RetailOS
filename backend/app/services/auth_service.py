"""Authentication, organization onboarding, RBAC, MFA, and audit logging service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_mfa_secret,
    get_mfa_provisioning_uri,
    hash_password,
    verify_mfa_code,
    verify_password,
)
from app.models.identity import (
    AuditLog,
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    UserSession,
)
from app.schemas.identity import (
    LoginRequest,
    OrganizationRegisterRequest,
    RoleCreateRequest,
    TokenPairResponse,
    UserCreateRequest,
    UserRead,
)

DEFAULT_PERMISSIONS: list[tuple[str, str, str]] = [
    ("pos:operate", "pos", "Operate POS terminal, scan items, and process checkouts"),
    ("pos:refund", "pos", "Process POS voids and refunds"),
    ("pos:close_register", "pos", "Close cash registers and daily settlements"),
    ("inventory:read", "inventory", "View stock levels, warehouses, and movements"),
    ("inventory:write", "inventory", "Adjust stock, create transfers, and reconcile counts"),
    ("catalog:read", "catalog", "View products, categories, variants, and pricing"),
    ("catalog:write", "catalog", "Create and edit products, bundles, and prices"),
    ("sales:read", "sales", "View sales history and orders"),
    ("sales:write", "sales", "Create, cancel, and manage sales orders"),
    ("returns:approve", "returns", "Approve or reject customer return requests"),
    ("customers:read", "crm", "View customer profiles and loyalty balances"),
    ("customers:write", "crm", "Create and update customer records and rewards"),
    ("suppliers:read", "procurement", "View suppliers and purchase orders"),
    ("suppliers:write", "procurement", "Manage suppliers, POs, and goods receiving"),
    ("workforce:read", "workforce", "View employees, shifts, and attendance"),
    ("workforce:write", "workforce", "Manage staff, shifts, and payroll records"),
    ("finance:read", "finance", "View invoices, expenses, and P&L statements"),
    ("finance:write", "finance", "Record expenses, tax entries, and settlements"),
    ("analytics:read", "analytics", "Access BI dashboards, forecasts, and ML insights"),
    ("automation:manage", "automation", "Configure rules, alerts, and approval workflows"),
    ("admin:users", "admin", "Manage users, roles, and organization settings"),
]

SYSTEM_ROLE_DEFINITIONS: dict[str, tuple[str, list[str]]] = {
    "Organization Admin": (
        "Full enterprise administrative access",
        [p[0] for p in DEFAULT_PERMISSIONS],
    ),
    "Store Manager": (
        "Branch operations, inventory, staff, and returns approval",
        [
            "pos:operate",
            "pos:refund",
            "pos:close_register",
            "inventory:read",
            "inventory:write",
            "catalog:read",
            "catalog:write",
            "sales:read",
            "sales:write",
            "returns:approve",
            "customers:read",
            "customers:write",
            "suppliers:read",
            "suppliers:write",
            "workforce:read",
            "workforce:write",
            "finance:read",
            "analytics:read",
        ],
    ),
    "Cashier": (
        "Point-of-sale terminal and customer lookup",
        ["pos:operate", "catalog:read", "sales:read", "customers:read", "customers:write"],
    ),
    "Inventory Analyst": (
        "Warehouse stock control, procurement, and analytics",
        [
            "inventory:read",
            "inventory:write",
            "catalog:read",
            "suppliers:read",
            "suppliers:write",
            "analytics:read",
        ],
    ),
}


async def record_audit_log(
    db: AsyncSession,
    *,
    organization_id: str,
    actor_user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    ip_address: str = "",
    details: dict[str, Any] | None = None,
    notes: str = "",
) -> AuditLog:
    """Append an immutable audit log entry."""
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=details or {},
        notes=notes,
    )
    db.add(entry)
    await db.flush()
    return entry


async def ensure_default_permissions(db: AsyncSession) -> dict[str, Permission]:
    """Ensure all canonical system permissions exist and return code->Permission map."""
    existing = list((await db.execute(select(Permission))).scalars().all())
    by_code = {p.code: p for p in existing}
    for code, module, description in DEFAULT_PERMISSIONS:
        if code not in by_code:
            perm = Permission(code=code, module=module, description=description)
            db.add(perm)
            by_code[code] = perm
    await db.flush()
    return by_code


async def serialize_user(db: AsyncSession, user: User) -> UserRead:
    """Load user's role & permissions and return UserRead schema."""
    role_name: str | None = None
    perms: list[str] = []
    if user.role_id:
        stmt = (
            select(Role)
            .where(Role.id == user.role_id)
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
        role = (await db.execute(stmt)).scalar_one_or_none()
        if role:
            role_name = role.name
            perms = sorted({rp.permission.code for rp in role.role_permissions if rp.permission})
    if user.is_superuser and not perms:
        perms = [p[0] for p in DEFAULT_PERMISSIONS]
    return UserRead(
        id=user.id,
        organization_id=user.organization_id,
        role_id=user.role_id,
        role_name=role_name,
        permissions=perms,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        mfa_enabled=user.mfa_enabled,
        default_branch_id=user.default_branch_id,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


async def issue_token_pair(
    db: AsyncSession,
    user: User,
    *,
    ip_address: str = "",
    user_agent: str = "",
) -> TokenPairResponse:
    """Create access/refresh tokens and persist tracked refresh session."""
    settings = get_settings()
    user_read = await serialize_user(db, user)
    claims = {
        "org_id": user.organization_id,
        "role": user_read.role_name,
        "perms": user_read.permissions,
        "su": user.is_superuser,
    }
    access_token = create_access_token(user.id, claims=claims)
    refresh_token = create_refresh_token(user.id, claims={"org_id": user.organization_id})
    refresh_payload = decode_token(refresh_token, expected_type="refresh") or {}
    session_row = UserSession(
        organization_id=user.organization_id,
        user_id=user.id,
        refresh_token_jti=refresh_payload["jti"],
        ip_address=ip_address,
        user_agent=user_agent[:255],
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session_row)
    user.last_login_at = datetime.now(UTC)
    await db.flush()
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=user_read,
    )


async def register_organization(
    db: AsyncSession,
    payload: OrganizationRegisterRequest,
    *,
    ip_address: str = "",
    user_agent: str = "",
) -> TokenPairResponse:
    """Provision a new organization, system roles, and initial admin user."""
    existing_org = (
        await db.execute(select(Organization).where(Organization.slug == payload.organization_slug))
    ).scalar_one_or_none()
    if existing_org:
        raise ConflictError(f"Organization slug '{payload.organization_slug}' is already in use.")

    org = Organization(
        name=payload.organization_name,
        slug=payload.organization_slug,
        default_currency=payload.default_currency.upper(),
        timezone=payload.timezone,
    )
    db.add(org)
    await db.flush()

    perm_map = await ensure_default_permissions(db)
    admin_role: Role | None = None
    for role_name, (desc, codes) in SYSTEM_ROLE_DEFINITIONS.items():
        role = Role(
            organization_id=org.id,
            name=role_name,
            description=desc,
            is_system=True,
        )
        db.add(role)
        await db.flush()
        for code in codes:
            db.add(RolePermission(role_id=role.id, permission_id=perm_map[code].id))
        if role_name == "Organization Admin":
            admin_role = role

    admin_user = User(
        organization_id=org.id,
        role_id=admin_role.id if admin_role else None,
        email=payload.admin_email.lower(),
        full_name=payload.admin_full_name,
        password_hash=hash_password(payload.admin_password),
        is_superuser=True,
    )
    db.add(admin_user)
    await db.flush()

    await record_audit_log(
        db,
        organization_id=org.id,
        actor_user_id=admin_user.id,
        action="organization.registered",
        resource_type="organization",
        resource_id=org.id,
        ip_address=ip_address,
        details={"slug": org.slug},
    )
    return await issue_token_pair(db, admin_user, ip_address=ip_address, user_agent=user_agent)


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    *,
    ip_address: str = "",
    user_agent: str = "",
) -> TokenPairResponse:
    """Authenticate user credentials, verify MFA if enabled, and return tokens."""
    stmt = select(User).where(User.email == payload.email.lower())
    if payload.organization_slug:
        org = (
            await db.execute(
                select(Organization).where(Organization.slug == payload.organization_slug)
            )
        ).scalar_one_or_none()
        if not org:
            raise UnauthorizedError("Invalid credentials.")
        stmt = stmt.where(User.organization_id == org.id)

    users = list((await db.execute(stmt)).scalars().all())
    if len(users) != 1:
        raise UnauthorizedError("Invalid credentials.")
    user = users[0]

    if not user.is_active or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid credentials.")

    if user.mfa_enabled:
        if not payload.mfa_code or not user.mfa_secret or not verify_mfa_code(
            user.mfa_secret, payload.mfa_code
        ):
            raise UnauthorizedError("Valid MFA verification code is required.")

    await record_audit_log(
        db,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    return await issue_token_pair(db, user, ip_address=ip_address, user_agent=user_agent)


async def refresh_session(
    db: AsyncSession,
    refresh_token: str,
    *,
    ip_address: str = "",
    user_agent: str = "",
) -> TokenPairResponse:
    """Validate and rotate an active refresh session."""
    payload = decode_token(refresh_token, expected_type="refresh")
    if not payload or "jti" not in payload or "sub" not in payload:
        raise UnauthorizedError("Invalid or expired refresh token.")

    session_row = (
        await db.execute(
            select(UserSession).where(UserSession.refresh_token_jti == payload["jti"])
        )
    ).scalar_one_or_none()
    if not session_row or session_row.revoked_at is not None:
        raise UnauthorizedError("Session has been revoked.")

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        raise UnauthorizedError("Refresh token has expired.")

    user = (
        await db.execute(select(User).where(User.id == session_row.user_id))
    ).scalar_one_or_none()
    if not user or not user.is_active:
        raise UnauthorizedError("User account is inactive.")

    session_row.revoked_at = datetime.now(UTC)
    return await issue_token_pair(db, user, ip_address=ip_address, user_agent=user_agent)


async def revoke_user_session(db: AsyncSession, user: User, refresh_token: str) -> None:
    """Revoke a specific refresh token belonging to the current user."""
    payload = decode_token(refresh_token, expected_type="refresh")
    if not payload or payload.get("sub") != user.id:
        raise ForbiddenError("Cannot revoke another user's session.")
    session_row = (
        await db.execute(
            select(UserSession).where(UserSession.refresh_token_jti == payload.get("jti"))
        )
    ).scalar_one_or_none()
    if session_row and session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(UTC)
        await record_audit_log(
            db,
            organization_id=user.organization_id,
            actor_user_id=user.id,
            action="auth.logout",
            resource_type="user_session",
            resource_id=session_row.id,
        )


async def setup_mfa(db: AsyncSession, user: User) -> tuple[str, str]:
    """Generate and stage a TOTP secret for the user prior to confirmation."""
    secret = generate_mfa_secret()
    user.mfa_secret = secret
    await db.flush()
    return secret, get_mfa_provisioning_uri(secret, user.email)


async def enable_mfa(db: AsyncSession, user: User, code: str) -> None:
    """Confirm TOTP code and enable MFA on the user account."""
    if not user.mfa_secret:
        raise ValidationError("MFA setup must be initialized before verification.")
    if not verify_mfa_code(user.mfa_secret, code):
        raise ValidationError("Invalid TOTP verification code.")
    user.mfa_enabled = True
    await record_audit_log(
        db,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        action="auth.mfa_enabled",
        resource_type="user",
        resource_id=user.id,
    )


async def create_org_user(
    db: AsyncSession,
    actor: User,
    payload: UserCreateRequest,
    *,
    ip_address: str = "",
) -> UserRead:
    """Create a new staff user within the actor's organization."""
    existing = (
        await db.execute(
            select(User).where(
                User.organization_id == actor.organization_id,
                User.email == payload.email.lower(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"User '{payload.email}' already exists in this organization.")

    if payload.role_id:
        role = (
            await db.execute(
                select(Role).where(
                    Role.id == payload.role_id,
                    Role.organization_id == actor.organization_id,
                )
            )
        ).scalar_one_or_none()
        if not role:
            raise NotFoundError("Specified role was not found in this organization.")

    new_user = User(
        organization_id=actor.organization_id,
        role_id=payload.role_id,
        default_branch_id=payload.default_branch_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(new_user)
    await db.flush()
    await record_audit_log(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.id,
        action="user.created",
        resource_type="user",
        resource_id=new_user.id,
        ip_address=ip_address,
        details={"email": new_user.email},
    )
    return await serialize_user(db, new_user)


async def create_custom_role(
    db: AsyncSession,
    actor: User,
    payload: RoleCreateRequest,
) -> Role:
    """Create a custom organization role mapped to validated permission codes."""
    existing = (
        await db.execute(
            select(Role).where(
                Role.organization_id == actor.organization_id,
                Role.name == payload.name,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Role '{payload.name}' already exists.")

    perm_map = await ensure_default_permissions(db)
    unknown = [c for c in payload.permission_codes if c not in perm_map]
    if unknown:
        raise ValidationError(f"Unknown permission codes: {', '.join(unknown)}")

    role = Role(
        organization_id=actor.organization_id,
        name=payload.name,
        description=payload.description,
        is_system=False,
    )
    db.add(role)
    await db.flush()
    for code in sorted(set(payload.permission_codes)):
        db.add(RolePermission(role_id=role.id, permission_id=perm_map[code].id))
    await db.flush()
    return role
