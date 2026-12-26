"""Fill the practice calendar with made-up meetings, so the scheduler agent has something to work around.

Every active account gets about two meetings per working day for the next two weeks. Running it again replaces them.

    python -m scripts.add_practice_meetings
    python -m scripts.add_practice_meetings --remove
"""
import random
import sys
from datetime import datetime, time, timedelta

from sqlalchemy import delete, select

from app.agents.scheduler import ZONE
from app.core.database import check_ready, session_scope
from app.core.models import CalendarEvent, User

TITLE = "Practice meeting"

check_ready()
with session_scope() as s:
    s.execute(delete(CalendarEvent).where(CalendarEvent.title == TITLE))
    users = [] if "--remove" in sys.argv else s.scalars(select(User).where(User.active == 1)).all()
    today, count = datetime.now(ZONE).date(), 0
    for user in users:
        for n in range(1, 15):
            day = today + timedelta(days=n)
            if day.weekday() >= 5:
                continue
            for hour in random.sample([10, 11, 12, 14, 15, 16], 2):
                start = datetime.combine(day, time(hour), ZONE)
                s.add(CalendarEvent(user_id=user.id, starts_at=start, ends_at=start + timedelta(hours=1), title=TITLE))
                count += 1
print(f"Added {count} practice meetings for {len(users)} people" if users else "Removed the practice meetings")
