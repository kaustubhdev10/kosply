"""Status changes and the event log."""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session

from kosply.db import models as m


def log_event(s: Session, entity: str, entity_id: int, type_: str, **payload: Any) -> None:
    s.add(m.Event(entity=entity, entity_id=entity_id, type=type_, payload_json=json.dumps(payload)))


def set_status(s: Session, app: m.Application, status: m.ApplicationStatus, **payload: Any) -> None:
    old = app.status
    app.status = status
    s.add(app)
    assert app.id is not None
    log_event(s, "application", app.id, "status", old=old.value, new=status.value, **payload)
