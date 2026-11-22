from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from app.models.ticket import TicketStatus, TicketPriority
from app.schemas.user import HelpdeskGroupRead, UserRead
from app.schemas.category import CategoryRead
from app.schemas.school import RoomRead, SchoolRead


class WatcherAdd(BaseModel):
    user_id: int


class TicketCreate(BaseModel):
    title: str
    description: str
    category_id: int
    school_id: int
    priority: TicketPriority = TicketPriority.MEDIUM
    watcher_ids: list[int] = []
    group_ids: list[int] = []
    assignee_ids: list[int] = []
    creator_email_notifications: bool = True
    escalate: bool = False
    room_id: int | None = None
    # A ticket for a room that already had one in the last days must be confirmed by the person
    confirm_duplicate: bool = False


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    room_id: int | None = None
    assignee_id: int | None = None
    assignee_ids: list[int] | None = None
    group_id: int | None = None
    priority: TicketPriority | None = None
    creator_email_notifications: bool | None = None
    title: str | None = None
    description: str | None = None


class TicketBulkUpdate(BaseModel):
    ids: list[int]
    status: TicketStatus | None = None
    assignee_id: int | None = None
    assignee_ids: list[int] | None = None
    group_id: int | None = None
    priority: TicketPriority | None = None
    creator_email_notifications: bool | None = None


class TicketBulkAction(BaseModel):
    ids: list[int]
    action: str


class CommentCreate(BaseModel):
    body: str
    is_internal: bool = False
    remind_at: datetime | None = None
    private_to_id: int | None = None
    # Private message to several people (private_to_id alone still works)
    private_to_ids: list[int] = []
    # The support team can change the state together with the reply (one email instead of two)
    new_status: TicketStatus | None = None
    # People mentioned with @Nome in the text: they get a notification
    mention_ids: list[int] = []


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    body: str
    is_internal: bool
    created_at: datetime
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    remind_at: datetime | None = None
    reminder_sent_at: datetime | None = None
    author: UserRead
    private_to: UserRead | None = None
    private_recipients: list[UserRead] = []
    mention_ids: str | None = None

    @model_validator(mode="after")
    def _private_reminder(self):
        from app.api.deps import current_viewer_id
        if self.author is None or self.author.id != current_viewer_id.get():
            self.remind_at = None
            self.reminder_sent_at = None
        return self


class CommentUpdate(BaseModel):
    body: str


class AttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    content_type: str
    size: int
    created_at: datetime
    comment_id: int | None = None


class TicketEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    message: str
    created_at: datetime
    actor: UserRead | None = None


class TicketRatingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stars: int
    comment: str | None = None
    created_at: datetime


class TicketRatingCreate(BaseModel):
    stars: int
    comment: str | None = None


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    creator_email_notifications: bool = True
    is_escalated: bool = False
    provider_ref: str | None = None
    closed_via_email: bool = False
    creator: UserRead
    assignee: UserRead | None = None
    assignees: list[UserRead] = []
    group: HelpdeskGroupRead | None = None
    category: CategoryRead
    school: SchoolRead | None = None
    room: RoomRead | None = None
    external_contact: dict | None = None
    comments: list[CommentRead] = []
    attachments: list[AttachmentRead] = []
    watchers: list[UserRead] = []
    events: list[TicketEventRead] = []
    rating: "TicketRatingRead | None" = None
    resolved_at: datetime | None = None

    @field_validator("external_contact", mode="before")
    @classmethod
    def _contact(cls, v):
        import json
        if not v:
            return None
        if isinstance(v, dict):
            return v
        try:
            return json.loads(v)
        except (TypeError, ValueError):
            return None

    @model_validator(mode="after")
    def _hide_private_messages(self):
        from app.api.deps import current_viewer_id, current_viewer_is_staff
        viewer = current_viewer_id.get()
        is_staff = current_viewer_is_staff.get()
        self.comments = [
            c for c in self.comments
            if (c.private_to is None or viewer in {c.author.id, c.private_to.id, *(u.id for u in c.private_recipients)})
            and (not c.is_internal or is_staff)
        ]
        self.attachments = visible_attachments(self.attachments, self.comments)
        return self


def visible_attachments(attachments: list[AttachmentRead], comments: list[CommentRead]) -> list[AttachmentRead]:
    """Files of the ticket itself, plus those of the replies this viewer can see."""
    seen = {c.id for c in comments}
    return [a for a in attachments if a.comment_id is None or a.comment_id in seen]


class TicketListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: TicketStatus
    priority: TicketPriority
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
    creator_email_notifications: bool = True
    is_escalated: bool = False
    closed_via_email: bool = False
    creator: UserRead
    assignee: UserRead | None = None
    assignees: list[UserRead] = []
    group: HelpdeskGroupRead | None = None
    watchers: list[UserRead] = []
    category: CategoryRead
    school: SchoolRead | None = None
    room: RoomRead | None = None
    has_reminder: bool = False
    reminder_at: datetime | None = None
    is_unread: bool = False


class TicketRoutingRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int | None = None
    school_id: int | None = None
    group_id: int | None = None
    assignee_id: int | None = None
    priority: int = 100
    category: CategoryRead | None = None
    school: SchoolRead | None = None
    group: HelpdeskGroupRead | None = None
    assignee: UserRead | None = None


class TicketRoutingRuleCreate(BaseModel):
    category_id: int | None = None
    school_id: int | None = None
    group_id: int | None = None
    assignee_id: int | None = None
    priority: int = 100


class TicketRoutingRuleUpdate(BaseModel):
    category_id: int | None = None
    school_id: int | None = None
    group_id: int | None = None
    assignee_id: int | None = None
    priority: int | None = None


class PaginatedTickets(BaseModel):
    items: list[TicketListItem]
    total: int
    page: int
    size: int
