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
