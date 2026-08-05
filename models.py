import uuid
from datetime import datetime
from dataclasses import dataclass, field, asdict

from typing import Optional
PRIORITY_CHOICES = ["low", "medium", "high"]
STATUS_CHOICES = ["open", "in_progress", "closed"]

@dataclass
class Ticket:
    title: str
    description: Optional[str] = None
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: str = field(default = STATUS_CHOICES[0])
    priority: str = field(default = PRIORITY_CHOICES[0])
    assignee: Optional[str] = None
    created_at: datetime = field(default = datetime.now())
    updated_at: datetime = field(default = datetime.now())

    def to_dict(self):
        return asdict(self)

tickets: dict[str, Ticket] = {}