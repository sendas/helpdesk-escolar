"""Requests from the "Sem acesso" form on the login screen (no access to the institutional email or to Inovar).

Each request becomes a ticket in its own category, so it is handled like any other: assigned (also by the routing
rules of Definições → Encaminhamento), private messages, sent to the support company, board, statistics… The person
has no account they can log in with: they get an "external" user that can never log in (no password; Microsoft or
LDAP login turns it into a normal account), so that answers reach them by email and their email replies come back
into the ticket. Who they are (student number, class, phone…) is kept in Ticket.external_contact.
"""
from __future__ import annotations

import json
import logging
import unicodedata
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category
from app.models.school import School
from app.models.ticket import Ticket, TicketStatus
from app.models.user import User, UserRole

logger = logging.getLogger(__name__)

# access_kind → (category name, description, colour, icon)
KINDS: dict[str, tuple[str, str, str, str]] = {
    "mail": ("Sem acesso ao mail institucional", "Pedidos do formulário de entrada: email institucional e Microsoft Teams "
             "(não consegue entrar, palavra-passe, conta bloqueada).", "#B91C1C", "no_accounts"),
    "inovar": ("Sem acesso ao Inovar", "Pedidos do formulário de entrada: não consegue entrar no Inovar (professor, aluno "
               "ou encarregado de educação).", "#7C3AED", "lock_person"),
}
PROFILES = {"docente": "Docente", "nao_docente": "Não docente", "aluno": "Aluno"}
NO_EMAIL_DOMAIN = "sem-email.invalid"


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


async def ensure_categories(db: AsyncSession) -> dict[str, Category]:
    """The two categories of the form (created once; an existing category with the same name is adopted)."""
    out: dict[str, Category] = {}
    changed = False
    for kind, (name, desc, color, icon) in KINDS.items():
        cat = (await db.execute(select(Category).where(Category.access_kind == kind))).scalars().first()
        if not cat:
            cat = (await db.execute(select(Category).where(Category.name == name))).scalars().first()
            if cat:
                cat.access_kind = kind
            else:
                cat = Category(name=name, description=desc, color=color, icon=icon, sla_hours=24, access_kind=kind)
                db.add(cat)
            changed = True
        out[kind] = cat
    if changed:
        await db.commit()
    return out


async def match_school(db: AsyncSession, text: str) -> School | None:
    """"Secundária Eça de Queirós", "EB Vasco da Gama"… → the school set up in the app."""
    from app.services.room_service import _SCHOOL_HINTS, _match_school
    schools = list((await db.execute(select(School))).scalars())
    words = set(_fold(text).replace("-", " ").split())
    for key, hints in _SCHOOL_HINTS.items():
        if any(h in words for h in hints) or key.lower() in words:
            school = _match_school(key, schools)
            if school:
                return school
    folded = _fold(text)
    return next((s for s in schools if folded and (_fold(s.name) in folded or folded in _fold(s.name))), None)


async def requester(db: AsyncSession, name: str, email: str) -> User:
    """The account that "opens" the ticket: the person's own account if their email is known, otherwise a new
    external one (which can never log in)."""
    if email:
        existing = (await db.execute(select(User).where(func.lower(User.email) == email.lower()))).scalars().first()
        if existing:
            return existing
    tag = uuid.uuid4().hex[:10]
    user = User(username=f"ext-{tag}", email=email.lower() if email else f"{tag}@{NO_EMAIL_DOMAIN}", display_name=name.strip()[:200],
                role=UserRole.TEACHER, auth_provider="external", is_active=True, is_technician=False)
    db.add(user)
    await db.flush()
    return user


def describe(fields: dict) -> str:
    lines = [fields.get("message", "").strip(), "", "— Dados indicados no formulário —",
             f"Perfil: {PROFILES.get(fields.get('profile'), fields.get('profile') or '—')}"]
    if fields.get("student_number"):
        lines.append(f"N.º do cartão: {fields['student_number']}")
    if fields.get("year") or fields.get("class_name"):
        lines.append(f"Ano / turma: {fields.get('year', '')} {fields.get('class_name', '')}".strip())
    if fields.get("recruitment_group"):
        lines.append(f"Grupo de recrutamento: {fields['recruitment_group']}")
    lines += [f"Escola: {fields.get('school') or '—'}", f"Email: {fields.get('email') or '— (não indicou)'}",
              f"Telefone: {fields.get('phone') or '—'}"]
    return "\n".join(lines)


def title_for(kind: str, fields: dict) -> str:
    label = KINDS[kind][0]
    extra = ""
    if fields.get("profile") == "aluno":
        extra = f" (aluno {fields.get('student_number', '')}, {fields.get('year', '')} {fields.get('class_name', '')})".replace("  ", " ")
    return f"{label} — {fields.get('name', '').strip()}{extra}"[:200]


async def create_ticket(db: AsyncSession, fields: dict, kind: str = "mail", created_at: datetime | None = None) -> Ticket:
    """A form request → a ticket (routing rules apply as for any ticket of its category and school)."""
    from app.schemas.ticket import TicketCreate
    from app.services import ticket_service
    kind = kind if kind in KINDS else "mail"
    cats = await ensure_categories(db)
    school = await match_school(db, fields.get("school", ""))
    if school is None:
        school = (await db.execute(select(School).order_by(School.id))).scalars().first()
    person = await requester(db, fields.get("name", "") or "Sem nome", (fields.get("email") or "").strip())
    data = TicketCreate(title=title_for(kind, fields), description=describe(fields), category_id=cats[kind].id,
                        school_id=school.id if school else None, creator_email_notifications=bool(fields.get("email")))
    ticket = await ticket_service.create_ticket(db, data, person)
    contact = {k: fields.get(k, "") for k in ("profile", "name", "email", "phone", "student_number", "year", "class_name", "school", "recruitment_group")}
    contact["profile_label"] = PROFILES.get(contact["profile"], contact["profile"])
    contact["kind"] = kind
    contact["kind_label"] = KINDS[kind][0]
    t = await db.get(Ticket, ticket.id)
    t.external_contact = json.dumps(contact, ensure_ascii=False)
    if created_at:
        t.created_at = created_at
        t.updated_at = created_at
    await db.commit()
    return await ticket_service.get_ticket(db, ticket.id)


async def convert_old_requests(db: AsyncSession) -> int:
    """Requests kept by v2.18 ("Pedidos sem acesso" before they were tickets) → tickets, with their conversation."""
    from app.models.access_request import AccessRequest
    from app.models.ticket import Comment, ProcessedEmail
    rows = list((await db.execute(select(AccessRequest).where(AccessRequest.ticket_id.is_(None)).order_by(AccessRequest.id))).scalars())
    for r in rows:
        fields = {k: getattr(r, k) for k in ("profile", "name", "email", "phone", "student_number", "year", "class_name", "school", "recruitment_group", "message")}
        ticket = await create_ticket(db, fields, "mail", created_at=r.created_at)
        t = await db.get(Ticket, ticket.id)
        for m in r.messages:
            if m.kind == "inbound":
                db.add(Comment(ticket_id=t.id, author_id=t.creator_id, body=m.body, created_at=m.created_at))
            else:
                body = m.body if m.kind == "email" else (f"Telefonema: {m.body}" if m.kind == "phone" else m.body)
                db.add(Comment(ticket_id=t.id, author_id=m.author_id or t.creator_id, body=body, is_internal=m.kind != "email", created_at=m.created_at))
        if r.source_message_id:
            db.add(ProcessedEmail(message_id=r.source_message_id, ticket_id=t.id, sender_email=r.email or ""))
        t.status = {"answered": TicketStatus.WAITING_USER, "closed": TicketStatus.CLOSED}.get(r.status, t.status)
        r.ticket_id = t.id
        await db.commit()
    if rows:
        logger.info("Pedidos sem acesso convertidos em tickets: %s", len(rows))
    return len(rows)


# ── One request per person ──────────────────────────────────────────────────────────────────────────────────────
# Someone often sends the form several times, or the same request reached the helpdesk twice (form + alert email):
# a new request from the same person, about the same thing, while their ticket is open (or was opened in the last
# days) is added to that ticket instead of opening another one.
REPEAT_DAYS = 14
OPEN_STATES = [TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_USER]


def person_key(contact: dict) -> str:
    """Email, else student number, else name: who the request is from."""
    email = (contact.get("email") or "").strip().lower()
    if email:
        return f"e:{email}"
    number = (contact.get("student_number") or "").strip().lower()
    if number:
        return f"n:{number}"
    return f"m:{' '.join(_fold(contact.get('name') or '').split())}"


def contact_of(ticket: Ticket) -> dict:
    try:
        return json.loads(ticket.external_contact or "{}") or {}
    except (TypeError, ValueError):
        return {}


async def same_person_ticket(db: AsyncSession, kind: str, contact: dict, when: datetime | None = None) -> Ticket | None:
    """The ticket this request repeats: same person, same kind, open — or opened up to REPEAT_DAYS before it."""
    from datetime import timedelta
    cats = await ensure_categories(db)
    key = person_key(contact)
    when = when or datetime.utcnow()
    rows = (await db.execute(
        select(Ticket).where(Ticket.category_id == cats[kind].id, Ticket.external_contact.is_not(None)).order_by(Ticket.created_at)
    )).scalars().all()
    for t in rows:
        if person_key(contact_of(t)) != key:
            continue
        if t.status in OPEN_STATES or abs((when - t.created_at).days) <= REPEAT_DAYS:
            return t
    return None


async def add_repeat(db: AsyncSession, ticket: Ticket, fields: dict, when: datetime | None = None) -> Ticket:
    """A repeated request: its message is added to the ticket the person already has (and the ticket reopens)."""
    from app.models.ticket import Comment, TicketEvent
    when = when or datetime.utcnow()
    db.add(Comment(ticket_id=ticket.id, author_id=ticket.creator_id, created_at=when,
                   body=f"Voltou a enviar o pedido pelo formulário:\n\n{(fields.get('message') or '').strip()}"))
    db.add(TicketEvent(ticket_id=ticket.id, actor_id=None, event_type="repeat", created_at=when,
                       message="Pedido repetido pela mesma pessoa: juntado a este ticket"))
    if ticket.status in (TicketStatus.RESOLVED, TicketStatus.CLOSED) and (datetime.utcnow() - when).days <= REPEAT_DAYS:
        ticket.status = TicketStatus.OPEN
    if when > ticket.updated_at:
        ticket.updated_at = when
    # Fill in what the earlier request did not say (e.g. a phone number)
    contact = contact_of(ticket)
    changed = False
    for k in ("phone", "email", "student_number", "year", "class_name", "school", "recruitment_group"):
        if fields.get(k) and not contact.get(k):
            contact[k] = fields[k]
            changed = True
    if changed:
        ticket.external_contact = json.dumps(contact, ensure_ascii=False)
    await db.commit()
    return ticket


async def merge_repeated(db: AsyncSession) -> int:
    """Tidy up what was created before this check existed: per person and kind, open tickets opened within
    REPEAT_DAYS of the first are closed into it (only those nobody has worked on: no replies yet)."""
    from app.models.ticket import Comment, TicketEvent
    from sqlalchemy.orm import selectinload
    cats = await ensure_categories(db)
    merged = 0
    for kind, cat in cats.items():
        rows = (await db.execute(
            select(Ticket).where(Ticket.category_id == cat.id, Ticket.external_contact.is_not(None))
            .options(selectinload(Ticket.comments)).order_by(Ticket.created_at)
        )).scalars().all()
        first: dict[str, Ticket] = {}
        for t in rows:
            key = person_key(contact_of(t))
            keep = first.get(key)
            if keep is None or (t.created_at - keep.created_at).days > REPEAT_DAYS:
                first[key] = t
                continue
            # Nobody has worked on it yet (an assignment by a routing rule does not count)
            untouched = not [c for c in t.comments if c.deleted_at is None]
            if t.status not in OPEN_STATES or not untouched:
                continue
            db.add(Comment(ticket_id=keep.id, author_id=keep.creator_id, created_at=t.created_at,
                           body=f"Voltou a enviar o pedido pelo formulário:\n\n{t.description.split(chr(10) + chr(10) + '— Dados')[0].strip()}"))
            db.add(Comment(ticket_id=t.id, author_id=keep.creator_id, is_internal=True,
                           body=f"Pedido repetido: juntado ao T-{keep.id}, onde continua a ser tratado."))
            db.add(TicketEvent(ticket_id=t.id, actor_id=None, event_type="status_changed", message=f"Fechado: pedido repetido do T-{keep.id}"))
            t.status = TicketStatus.CLOSED
            merged += 1
    await db.commit()
    return merged
