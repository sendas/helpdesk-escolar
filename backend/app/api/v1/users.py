from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.api.deps import get_db, get_current_user, require_perm
from app.models.group import HelpdeskGroup
from app.models.user import User, UserRole
from app.schemas.user import (
    HelpdeskGroupCreate,
    HelpdeskGroupMembersUpdate,
    HelpdeskGroupRead,
    HelpdeskGroupUpdate,
    UserBulkUpdate,
    UserCreate,
    MeRead,
    ProfileUpdate,
    UserPreferences,
    UserRead,
    UserUpdate,
)
from app.services import azure_import, db_maintenance, passwords, permissions

router = APIRouter(prefix="/users", tags=["users"])


def _me(user: User) -> MeRead:
    data = MeRead.model_validate(user)
    data.permissions = sorted(permissions.permissions_for(user))
    return data


@router.get("/me", response_model=MeRead)
async def get_me(current_user: User = Depends(get_current_user)):
    return _me(current_user)


@router.put("/me/preferences", response_model=MeRead)
async def update_my_preferences(
    data: UserPreferences,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ids = sorted({int(i) for i in data.hidden_category_ids})
    current_user.hidden_category_ids = ",".join(str(i) for i in ids) or None
    await db.commit()
    await db.refresh(current_user)
    return _me(current_user)


class NewsSeen(BaseModel):
    news_id: int


@router.put("/me/news-seen", status_code=status.HTTP_204_NO_CONTENT)
async def mark_news_seen(data: NewsSeen, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """The person closed the "Novidades" popup: do not show this edition again (on any device)."""
    user = await db.get(User, current_user.id)
    user.news_seen = max(user.news_seen or 0, data.news_id)
    await db.commit()


@router.put("/me/profile", response_model=MeRead)
async def update_my_profile(data: ProfileUpdate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Each person edits how their name appears in the tickets (kept by the directory sync) and their phone."""
    user = await db.get(User, current_user.id)
    if data.reset_name:
        if user.directory_name:
            user.display_name = user.directory_name
        user.name_locked = False
    elif data.display_name is not None:
        name = " ".join(data.display_name.split())
        if len(name) < 3:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Indique um nome com pelo menos 3 letras.")
        if len(name) > 200:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="O nome é demasiado longo.")
        if name != user.display_name:
            if not user.directory_name:
                user.directory_name = user.display_name
            user.display_name = name
            user.name_locked = name != user.directory_name
    if data.phone is not None:
        user.phone = data.phone.strip()[:40] or None
    await db.commit()
    await db.refresh(user)
    from app.services import realtime
    realtime.remember_name(user.id, user.display_name)
    return _me(user)


@router.get("/me/notifications")
async def get_my_notifications(current_user: User = Depends(get_current_user)):
    """What this person is told about, by email and by notification (see services/notification_prefs)."""
    from app.services import notification_prefs
    return {"kinds": notification_prefs.catalog(), "prefs": notification_prefs.get_prefs(current_user),
            "defaults": notification_prefs.defaults(current_user)}


@router.put("/me/notifications")
async def update_my_notifications(payload: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    from app.services import notification_prefs
    user = await db.get(User, current_user.id)
    prefs = notification_prefs.set_prefs(user, payload.get("prefs") or {})
    await db.commit()
    return {"kinds": notification_prefs.catalog(), "prefs": prefs, "defaults": notification_prefs.defaults(user)}


@router.get("", response_model=list[UserRead])
async def list_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("tickets.manage", "tickets.view_all", "users.manage")),
):
    result = await db.execute(select(User).where(User.auth_provider != "external").order_by(User.display_name))
    return result.scalars().all()


@router.get("/search", response_model=list[UserRead])
async def search_users(
    q: str = Query("", max_length=100),
    limit: int = Query(20, ge=1, le=100),
    technicians_only: bool = Query(False),
    staff_only: bool = Query(False),
    # Staff plus the Direção (people who see every ticket): who a private message can be sent to
    private_targets: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    term = q.strip()
    # People of the "Sem acesso" form (no account) are never offered to assign, mention or follow
    query = select(User).where(User.is_active.is_(True), User.id != current_user.id, User.auth_provider != "external")
    if technicians_only:
        query = query.where(or_(User.role == UserRole.TECHNICIAN, User.is_technician.is_(True)))
    if staff_only:
        query = query.where(or_(User.role.in_([UserRole.TECHNICIAN, UserRole.ADMIN]), User.is_technician.is_(True)))
    if private_targets:
        supervisor_keys = [k for k in permissions.all_role_keys() if "tickets.view_all" in permissions.role_permissions(k)]
        query = query.where(or_(
            User.role.in_([UserRole.TECHNICIAN, UserRole.ADMIN]), User.is_technician.is_(True),
            User.role_key.in_(supervisor_keys or [""]),
        ))
    if term:
        like = f"%{term}%"
        query = query.where(
            or_(
                User.display_name.ilike(like),
                User.email.ilike(like),
                User.username.ilike(like),
            )
        )
    result = await db.execute(query.order_by(User.display_name).limit(limit))
    return result.scalars().all()


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_manual_user(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    display_name = data.display_name.strip()
    email = data.email.strip().lower()
    password = data.password.strip()
    if not display_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nome é obrigatório")
    if "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email inválido")
    if len(password) < 8:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A palavra-passe deve ter pelo menos 8 caracteres")

    exists = await db.execute(select(User).where(User.email.ilike(email)))
    if exists.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Já existe um utilizador com esse email")

    username = (data.username or email.split("@", 1)[0]).strip().lower()
    if not username:
        username = email.split("@", 1)[0]
    username = await _unique_username(db, username)

    user = User(
        username=username,
        email=email,
        display_name=display_name,
        department=(data.department or "").strip() or None,
        role=data.role,
        role_source="manual",
        role_locked=True,
        auth_provider="manual",
        password_hash=passwords.hash_password(password),
        is_active=data.is_active,
        is_technician=data.is_technician or data.role == UserRole.TECHNICIAN,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/import-azure")
async def import_users_from_azure(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    try:
        return await azure_import.import_azure_users(db)
    except azure_import.AzureImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/groups", response_model=list[HelpdeskGroupRead])
async def list_helpdesk_groups(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("tickets.manage", "tickets.view_all", "users.manage")),
):
    result = await db.execute(
        select(HelpdeskGroup)
        .options(selectinload(HelpdeskGroup.members))
        .order_by(HelpdeskGroup.name)
    )
    return result.scalars().all()


@router.post("/groups", response_model=HelpdeskGroupRead, status_code=status.HTTP_201_CREATED)
async def create_helpdesk_group(
    data: HelpdeskGroupCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Dê um nome ao grupo.")
    exists = await db.execute(select(HelpdeskGroup).where(HelpdeskGroup.name == name))
    if exists.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Já existe um grupo com esse nome.")
    group = HelpdeskGroup(name=name, description=(data.description or "").strip() or None)
    db.add(group)
    await db.commit()
    await db.refresh(group, ["members"])
    return group


@router.patch("/groups/{group_id}", response_model=HelpdeskGroupRead)
async def update_helpdesk_group(
    group_id: int,
    data: HelpdeskGroupUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    result = await db.execute(
        select(HelpdeskGroup)
        .where(HelpdeskGroup.id == group_id)
        .options(selectinload(HelpdeskGroup.members))
    )
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo não encontrado.")
    if data.name is not None:
        name = data.name.strip()
        if not name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Dê um nome ao grupo.")
        group.name = name
    if data.description is not None:
        group.description = data.description.strip() or None
    await db.commit()
    await db.refresh(group)
    return group


@router.put("/groups/{group_id}/members", response_model=HelpdeskGroupRead)
async def update_helpdesk_group_members(
    group_id: int,
    data: HelpdeskGroupMembersUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    result = await db.execute(
        select(HelpdeskGroup)
        .where(HelpdeskGroup.id == group_id)
        .options(selectinload(HelpdeskGroup.members))
    )
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo não encontrado.")
    members = []
    if data.user_ids:
        members = (await db.execute(select(User).where(User.id.in_(data.user_ids)))).scalars().all()
    group.members = list(members)
    await db.commit()
    result = await db.execute(
        select(HelpdeskGroup)
        .where(HelpdeskGroup.id == group_id)
        .options(selectinload(HelpdeskGroup.members))
    )
    return result.scalar_one()


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_helpdesk_group(
    group_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    result = await db.execute(
        select(HelpdeskGroup)
        .where(HelpdeskGroup.id == group_id)
        .options(selectinload(HelpdeskGroup.members))
    )
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo não encontrado.")
    group.members = []
    await db_maintenance.detach(db, "helpdesk_groups", group.id)
    await db.delete(group)
    await db.commit()


@router.patch("/bulk", response_model=list[UserRead])
async def bulk_update_users(
    data: UserBulkUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    if not data.ids:
        return []
    result = await db.execute(select(User).where(User.id.in_(data.ids)))
    users = result.scalars().all()
    for user in users:
        if data.role_key:
            _apply_role_key(user, data.role_key)
        if data.role is not None:
            user.role = data.role
            user.role_key = None
            user.role_source = "manual"
            user.role_locked = True
            if data.role == UserRole.TECHNICIAN:
                user.is_technician = True
        if data.is_technician is not None:
            user.is_technician = data.is_technician
        if data.is_active is not None:
            user.is_active = data.is_active
        if data.role_locked is not None:
            user.role_locked = data.role_locked
            user.role_source = "manual" if data.role_locked else "entra"
    await db.commit()
    return users


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: int,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_perm("users.manage")),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilizador não encontrado.")
    if data.role_key:
        _apply_role_key(user, data.role_key)
    if data.role is not None:
        user.role = data.role
        user.role_key = None
        user.role_source = "manual"
        user.role_locked = True
        if data.role == UserRole.TECHNICIAN:
            user.is_technician = True
    if data.is_technician is not None:
        user.is_technician = data.is_technician
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.department is not None:
        user.department = data.department.strip() or None
    if data.role_locked is not None:
        user.role_locked = data.role_locked
        user.role_source = "manual" if data.role_locked else "entra"
    await db.commit()
    await db.refresh(user)
    return user


def _apply_role_key(user: User, key: str) -> None:
    """Assign a papel: keeps the base role and technician flag consistent (see permissions.sync_user_flags)."""
    if key not in permissions._roles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Papel desconhecido.")
    user.role_source = "manual"
    user.role_locked = True
    if key == "admin":
        user.role = UserRole.ADMIN
        user.role_key = None
        return
    if user.role == UserRole.ADMIN:
        user.role = UserRole.TEACHER
    if key in UserRole._value2member_map_:
        user.role = UserRole(key)
    user.role_key = key
    permissions.sync_user_flags(user)


async def _unique_username(db: AsyncSession, base: str) -> str:
    candidate = base
    suffix = 2
    while True:
        exists = await db.execute(select(User).where(User.username == candidate))
        if not exists.scalar_one_or_none():
            return candidate
        candidate = f"{base}{suffix}"
        suffix += 1
