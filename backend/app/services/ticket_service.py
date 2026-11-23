from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import random
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.group import HelpdeskGroup
from app.models.ticket import Ticket, Comment, TicketEvent, TicketRoutingRule, TicketStatus
from app.models.user import User, UserRole
from app.models.school import School
from app.models.category import Category
from app.schemas.ticket import TicketCreate, TicketUpdate, CommentCreate


class TicketValidationError(ValueError):
    pass


def is_staff_user(user: User) -> bool:
    return user.role in {UserRole.ADMIN, UserRole.TECHNICIAN} or user.is_technician


def hides_demo_content(user: User | None) -> bool:
    """Real users don't see tickets/comments created by demo accounts unless the admin allows it."""
    from app.api.v1.settings import _read_settings
    if user is not None and user.auth_provider == "demo":
        return False
    return not _read_settings().get("demo_content_visible", False)


def not_demo_creator():
    return Ticket.creator.has(or_(User.auth_provider.is_(None), User.auth_provider != "demo"))


_LISBON = ZoneInfo("Europe/Lisbon")
_DONE_STATUSES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)


def ticket_due_at(ticket: Ticket) -> datetime | None:
    """Same rule as the frontend SlaBadge: created + SLA hours; a deadline on a weekend moves to Monday 09:00."""
    hours = ticket.category.sla_hours if ticket.category else None
    if not hours or not ticket.created_at:
        return None
    due = ticket.created_at.replace(tzinfo=timezone.utc).astimezone(_LISBON) + timedelta(hours=hours)
    while due.weekday() >= 5:
        due = (due + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return due


def is_overdue(ticket: Ticket, now: datetime | None = None) -> bool:
    if ticket.status in _DONE_STATUSES:
        return False
    due = ticket_due_at(ticket)
    return bool(due and due < (now or datetime.now(_LISBON)))


def is_expiring(ticket: Ticket, now: datetime | None = None) -> bool:
    """Not yet overdue, but less than 25% of the SLA left (the SlaBadge "critical" state)."""
    if ticket.status in _DONE_STATUSES:
        return False
    due = ticket_due_at(ticket)
    if not due:
        return False
    remaining_h = (due - (now or datetime.now(_LISBON))).total_seconds() / 3600
    return 0 <= remaining_h < ticket.category.sla_hours * 0.25


def is_assignable_technician(user: User | None) -> bool:
    return bool(user and user.is_active and (user.role == UserRole.TECHNICIAN or user.is_technician))


async def create_ticket(db: AsyncSession, data: TicketCreate, creator: User, allow_assignment: bool = False) -> Ticket:
    """allow_assignment: keep data.assignee_ids even if the creator is not an admin (planned maintenance, set up
    by the support team)."""
    group_id, assignee_id = await _resolve_route(db, data.category_id, data.school_id)
    assignee_ids = [uid for uid in dict.fromkeys([*data.assignee_ids, assignee_id] if allow_assignment else [assignee_id, *data.assignee_ids]) if uid is not None]
    if creator.role != UserRole.ADMIN and not allow_assignment:
        assignee_ids = [uid for uid in assignee_ids if uid == assignee_id]
    assignees = await validate_active_technicians(db, assignee_ids)
    if not assignee_id and assignees:
        assignee_id = assignees[0].id
    selected_groups: list[HelpdeskGroup] = []
    if creator.role == UserRole.ADMIN and data.group_ids:
        group_ids = list(dict.fromkeys(data.group_ids))
        selected_groups = (
            await db.execute(
                select(HelpdeskGroup)
                .where(HelpdeskGroup.id.in_(group_ids))
                .options(selectinload(HelpdeskGroup.members))
            )
        ).scalars().all()
        if selected_groups and group_id is None:
            group_id = selected_groups[0].id
    ticket = Ticket(
        title=data.title,
        description=data.description,
        category_id=data.category_id,
        school_id=data.school_id,
        room_id=data.room_id,
        priority=data.priority,
        creator_id=creator.id,
        creator_email_notifications=data.creator_email_notifications,
        group_id=group_id,
        assignee_id=assignee_id,
        status=TicketStatus.ASSIGNED if group_id or assignee_id or assignees else TicketStatus.OPEN,
    )
    if assignees:
        ticket.assignees = assignees
    watcher_ids = [uid for uid in dict.fromkeys(data.watcher_ids) if uid != creator.id]
    if selected_groups:
        for group in selected_groups:
            for member in group.members:
                if member.id != creator.id and member.id not in watcher_ids:
                    watcher_ids.append(member.id)
    if watcher_ids:
        watchers = (
            await db.execute(
                select(User).where(User.id.in_(watcher_ids), User.is_active.is_(True))
            )
        ).scalars().all()
        ticket.watchers = list(watchers)
    db.add(ticket)
    db.add(TicketEvent(ticket=ticket, actor_id=creator.id, event_type="created", message="Ticket criado"))
    if ticket.watchers:
        db.add(
            TicketEvent(
                ticket=ticket,
                actor_id=creator.id,
                event_type="watchers_added",
                message=f"Adicionado conhecimento a {len(ticket.watchers)} pessoa(s)",
            )
        )
    if selected_groups:
        db.add(
            TicketEvent(
                ticket=ticket,
                actor_id=creator.id,
                event_type="groups_added",
                message=f"Encaminhado para {len(selected_groups)} equipa(s) interna(s)",
            )
        )
    await db.commit()
    await db.refresh(ticket)
    created = await get_ticket(db, ticket.id)
    from app.services import teams_service
    teams_service.ticket_created(created)
    return created


async def get_ticket(db: AsyncSession, ticket_id: int) -> Ticket | None:
    result = await db.execute(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .options(
            selectinload(Ticket.creator),
            selectinload(Ticket.assignee),
            selectinload(Ticket.assignees),
            selectinload(Ticket.group).selectinload(HelpdeskGroup.members),
            selectinload(Ticket.watchers),
            selectinload(Ticket.category),
            selectinload(Ticket.school),
            selectinload(Ticket.comments.and_(Comment.deleted_at.is_(None))).selectinload(Comment.author),
            selectinload(Ticket.attachments),
            selectinload(Ticket.events).selectinload(TicketEvent.actor),
        )
    )
    return result.scalar_one_or_none()


async def get_ticket_for_access(db: AsyncSession, ticket_id: int) -> Ticket | None:
    """The ticket with only what access checks need (creator, assignees, followers): much lighter than get_ticket,
    which also loads every reply, event and attachment."""
    result = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id).options(selectinload(Ticket.assignees), selectinload(Ticket.watchers))
    )
    return result.scalar_one_or_none()


def private_visible_to(user_id: int):
    """SQL condition: the comment is not private, or this user is its author or one of its recipients."""
    from app.models.ticket import comment_private_recipients as cpr
    return or_(
        Comment.private_to_id.is_(None),
        Comment.author_id == user_id,
        Comment.private_to_id == user_id,
        Comment.id.in_(select(cpr.c.comment_id).where(cpr.c.user_id == user_id)),
    )


def search_condition(search: str, user: User):
    """Search by ticket number (12, T-12, #12), subject, description, requester, school, category and the
    replies the user may see — ignoring accents and capitals."""
    import re
    from sqlalchemy import and_
    from app.database import fold_text
    text = search.strip()
    term = f"%{fold_text(text)}%"
    fold = func.hd_fold
    visible_comment = and_(
        fold(Comment.body).like(term), Comment.deleted_at.is_(None),
        private_visible_to(user.id),
    )
    if not is_staff_user(user):
        visible_comment = and_(visible_comment, Comment.is_internal.is_(False))
    conditions = [
        fold(Ticket.title).like(term),
        fold(Ticket.description).like(term),
        Ticket.creator.has(or_(fold(User.display_name).like(term), fold(User.email).like(term))),
        Ticket.school.has(or_(fold(School.name).like(term), fold(School.short_name).like(term))),
        Ticket.category.has(fold(Category.name).like(term)),
        Ticket.comments.any(visible_comment),
    ]
    number = re.fullmatch(r"(?:t-?|#)?\s*(\d+)", text, flags=re.IGNORECASE)
    if number:
        conditions.append(Ticket.id == int(number.group(1)))
    return or_(*conditions)


async def list_tickets(
    db: AsyncSession,
    user: User,
    page: int = 1,
    size: int = 20,
    status: TicketStatus | None = None,
    category_id: int | None = None,
    search: str | None = None,
    exclude_category_ids: list[int] | None = None,
    status_in: list[TicketStatus] | None = None,
    overdue: bool = False,
    expiring: bool = False,
) -> tuple[list[Ticket], int]:
    query = select(Ticket).options(
        selectinload(Ticket.creator),
        selectinload(Ticket.assignee),
        selectinload(Ticket.assignees),
        selectinload(Ticket.group).selectinload(HelpdeskGroup.members),
        selectinload(Ticket.watchers),
        selectinload(Ticket.category),
        selectinload(Ticket.school),
    ).where(Ticket.archived_at.is_(None))
    if hides_demo_content(user):
        query = query.where(not_demo_creator())
    if exclude_category_ids:
        query = query.where(Ticket.category_id.not_in(exclude_category_ids))
    if not is_staff_user(user):
        query = query.where(or_(Ticket.creator_id == user.id, Ticket.watchers.any(User.id == user.id), Ticket.assignees.any(User.id == user.id)))
    if status:
        query = query.where(Ticket.status == status)
    if status_in:
        query = query.where(Ticket.status.in_(status_in))
    if category_id:
        query = query.where(Ticket.category_id == category_id)
    if search and search.strip():
        query = query.where(search_condition(search, user))

    if overdue or expiring:
        from app.models.category import Category
        query = query.where(Ticket.status.not_in(_DONE_STATUSES))
        # In SQL, only tickets old enough to be late or nearly late (the weekend rule only moves deadlines later),
        # loading just their category; the exact rule is then applied in Python and only one page is fully loaded
        share = 1.0 if overdue else 0.75
        old_enough = (
            select(Ticket.id).join(Category, Category.id == Ticket.category_id)
            .where(Category.sla_hours > 0,
                   func.julianday("now") - func.julianday(Ticket.created_at) > Category.sla_hours * share / 24.0)
        )
        ids_query = query.with_only_columns(Ticket.id).where(Ticket.id.in_(old_enough))
        candidates = (await db.execute(
            select(Ticket).options(selectinload(Ticket.category)).where(Ticket.id.in_(ids_query)).order_by(Ticket.created_at.desc())
        )).scalars().all()
        check = is_overdue if overdue else is_expiring
        matching = [t.id for t in candidates if check(t)]
        page_ids = matching[(page - 1) * size: page * size]
        if not page_ids:
            return [], len(matching)
        rows = {t.id: t for t in (await db.execute(query.where(Ticket.id.in_(page_ids)))).scalars().all()}
        return [rows[i] for i in page_ids if i in rows], len(matching)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar_one()

    query = query.order_by(Ticket.created_at.desc()).offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    return result.scalars().all(), total


_STATUS_PT: dict[str, str] = {
    "open": "Aberto",
    "assigned": "Atribuído",
    "in_progress": "Em Curso",
    "waiting_user": "A aguardar utilizador",
    "resolved": "Resolvido",
    "closed": "Fechado",
}
_PRIORITY_PT: dict[str, str] = {
    "low": "Baixa",
    "medium": "Média",
    "high": "Alta",
    "urgent": "Urgente",
}


async def update_ticket(db: AsyncSession, ticket: Ticket, data: TicketUpdate) -> Ticket:
    changes: list[str] = []
    if "room_id" in data.model_fields_set and data.room_id != ticket.room_id:
        from app.models.room import Room
        room = await db.get(Room, data.room_id) if data.room_id is not None else None
        if data.room_id is not None and (not room or room.school_id != ticket.school_id):
            raise TicketValidationError("A sala escolhida não pertence à escola do ticket.")
        ticket.room_id = data.room_id
        ticket.room = room
        changes.append(f"Sala alterada para {room.label}" if room else "Sala removida")
    if data.status is not None:
        changes.append(f"Estado alterado para {_STATUS_PT.get(data.status.value, data.status.value)}")
        ticket.status = data.status
    if "assignee_id" in data.model_fields_set:
        await validate_active_technician(db, data.assignee_id)
        ticket.assignee_id = data.assignee_id
        if data.assignee_id is None:
            ticket.assignees = []
        else:
            current = {u.id: u for u in ticket.assignees}
            if data.assignee_id not in current:
                user = (await db.execute(select(User).where(User.id == data.assignee_id))).scalar_one()
                ticket.assignees = [*ticket.assignees, user]
        if data.assignee_id is not None and ticket.status == TicketStatus.OPEN:
            ticket.status = TicketStatus.ASSIGNED
        changes.append("Responsável atualizado")
    if "assignee_ids" in data.model_fields_set and data.assignee_ids is not None:
        assignees = await validate_active_technicians(db, data.assignee_ids)
        ticket.assignees = assignees
        ticket.assignee_id = assignees[0].id if assignees else None
        if assignees and ticket.status == TicketStatus.OPEN:
            ticket.status = TicketStatus.ASSIGNED
        changes.append("Responsáveis atualizados")
    if "group_id" in data.model_fields_set:
        ticket.group_id = data.group_id
        if data.group_id is not None:
            if ticket.status == TicketStatus.OPEN:
                ticket.status = TicketStatus.ASSIGNED
            group = await db.get(HelpdeskGroup, data.group_id, options=[selectinload(HelpdeskGroup.members)])
            if group and group.members and ticket.assignee_id is None:
                chosen = random.choice(group.members)
                ticket.assignee_id = chosen.id
                changes.append(f"Responsável atribuído aleatoriamente: {chosen.display_name}")
        changes.append("Grupo interno atualizado")
    if data.priority is not None:
        ticket.priority = data.priority
        changes.append(f"Prioridade alterada para {_PRIORITY_PT.get(data.priority.value, data.priority.value)}")
    if "creator_email_notifications" in data.model_fields_set and data.creator_email_notifications is not None:
        ticket.creator_email_notifications = data.creator_email_notifications
        changes.append("Preferência de notificações por email atualizada")
    # Bulk changes (TicketBulkUpdate) have no subject/description
    if getattr(data, "title", None) is not None:
        ticket.title = data.title
        changes.append("Assunto do ticket alterado")
    if getattr(data, "description", None) is not None:
        ticket.description = data.description
        changes.append("Descrição do ticket alterada")
    for message in changes:
        db.add(TicketEvent(ticket_id=ticket.id, event_type="updated", message=message))
    ticket.updated_at = datetime.utcnow()
    await db.commit()
    return await get_ticket(db, ticket.id)


async def add_comment(db: AsyncSession, ticket: Ticket, data: CommentCreate, author: User, private_recipients: list[User] | None = None, mention_ids: list[int] | None = None) -> Comment:
    remind_at = None
    if data.remind_at:
        remind_at = data.remind_at
        if remind_at.tzinfo is not None:
            remind_at = remind_at.astimezone(timezone.utc).replace(tzinfo=None)
    comment = Comment(
        body=data.body,
        is_internal=data.is_internal,
        ticket_id=ticket.id,
        author_id=author.id,
        remind_at=remind_at,
        private_to_id=(private_recipients[0].id if private_recipients else None),
        private_recipients=list(private_recipients or []),
        mention_ids=",".join(str(i) for i in (mention_ids or [])) or None,
    )
    db.add(comment)
    ticket.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(comment)
    result = await db.execute(
        select(Comment).where(Comment.id == comment.id).options(selectinload(Comment.author))
    )
    return result.scalar_one()


async def update_comment(db: AsyncSession, comment: Comment, body: str) -> Comment:
    comment.body = body
    comment.updated_at = datetime.utcnow()
    comment.ticket.updated_at = datetime.utcnow()
    if not comment.private_to_id and not comment.is_internal:
        db.add(TicketEvent(ticket_id=comment.ticket_id, actor_id=comment.author_id, event_type="comment_edited", message="Resposta editada"))
    await db.commit()
    result = await db.execute(
        select(Comment).where(Comment.id == comment.id).options(selectinload(Comment.author))
    )
    return result.scalar_one()


async def delete_comment(db: AsyncSession, comment: Comment) -> None:
    comment.deleted_at = datetime.utcnow()
    comment.ticket.updated_at = datetime.utcnow()
    if not comment.private_to_id and not comment.is_internal:
        db.add(TicketEvent(ticket_id=comment.ticket_id, actor_id=comment.author_id, event_type="comment_deleted", message="Resposta apagada"))
    await db.commit()


async def _resolve_route(db: AsyncSession, category_id: int, school_id: int | None) -> tuple[int | None, int | None]:
    result = await db.execute(
        select(TicketRoutingRule)
        .where(
            (TicketRoutingRule.category_id == category_id) | (TicketRoutingRule.category_id.is_(None)),
            (TicketRoutingRule.school_id == school_id) | (TicketRoutingRule.school_id.is_(None)),
        )
        .order_by(TicketRoutingRule.priority.asc())
    )
    rule = result.scalars().first()
    if not rule:
        return None, None
    if rule.assignee_id:
        try:
            await validate_active_technician(db, rule.assignee_id)
        except TicketValidationError:
            return rule.group_id, None
    return rule.group_id, rule.assignee_id


async def validate_active_technician(db: AsyncSession, assignee_id: int | None) -> None:
    if assignee_id is None:
        return
    result = await db.execute(select(User).where(User.id == assignee_id))
    user = result.scalar_one_or_none()
    if not is_assignable_technician(user):
        raise TicketValidationError("O responsável tem de ser um técnico ativo.")


async def validate_active_technicians(db: AsyncSession, assignee_ids: list[int] | None) -> list[User]:
    ids = [uid for uid in dict.fromkeys(assignee_ids or []) if uid is not None]
    if not ids:
        return []
    result = await db.execute(select(User).where(User.id.in_(ids)))
    users = result.scalars().all()
    by_id = {user.id: user for user in users}
    ordered = [by_id.get(uid) for uid in ids]
    if any(not is_assignable_technician(user) for user in ordered):
        raise TicketValidationError("Todos os responsáveis têm de ser técnicos ativos.")
    return [user for user in ordered if user is not None]
