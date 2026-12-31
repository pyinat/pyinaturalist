from datetime import datetime

from pyinaturalist.constants import DATETIME_SHORT_FORMAT, TableRow
from pyinaturalist.models import BaseModel, LazyProperty, User, datetime_field, define_model, field


@define_model
class Message(BaseModel):
    """:fa:`user` A message from the user's inbox, based on the schema of
    :v1:`GET /messages <Messages/get_messages>`
    """

    user_id: int | None = field(default=None, doc='Corresponding user ID')
    thread_id: int | None = field(default=None, doc='Message thread ID')
    subject: str | None = field(default=None, doc='Message subject')
    body: str | None = field(default=None, doc='Message body')
    read_at: datetime | None = datetime_field(doc='When the message was read')
    created_at: datetime | None = datetime_field(doc='When the message was sent')
    updated_at: datetime | None = datetime_field(doc='When the message was last edited')
    thread_flags: list[str] = field(factory=list)
    thread_messages_count: int | None = field(default=None, doc='Number of messages in the thread')
    comments_count: int | None = field(
        default=None, doc='Number of comments on the observation this message relates to'
    )

    from_user: LazyProperty[User] = LazyProperty(User.from_json, type=User, doc='Message sender')
    to_user: LazyProperty[User] = LazyProperty(User.from_json, type=User, doc='Message recipient')

    @property
    def truncated_body(self):
        """Comment text, truncated"""
        truncated_body = (self.body or '').replace('\n', ' ').strip()
        if len(truncated_body) > 50:
            truncated_body = truncated_body[:47].strip() + '...'
        return truncated_body

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.id,
            'Date': self.created_at,
            'To': self.to_user.login,
            'From': self.from_user.login,
            'Subject': self.subject,
        }

    @property
    def _str_attrs(self) -> list[str]:
        return ['id', 'created_at', 'self.to_user', 'self.from_user', 'subject', 'truncated_body']

    def __str__(self) -> str:
        sent_at = self.created_at.strftime(DATETIME_SHORT_FORMAT) if self.created_at else 'unknown'
        return (
            f'[{self.id}] Sent {sent_at} '
            f'from {self.from_user.login} to {self.to_user.login}: {self.subject}'
        )
