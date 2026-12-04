"""In-app notices for goal events (OQ-12). Third-party channels get no amounts, only a prompt to
look; until the bills module offers channel hooks, the notice is in-app only."""

from __future__ import annotations

import uuid

from pfm.common.clock import get_clock
from pfm.notifications.application import publish

TITLES = {
    "goal_achieved": "A goal was reached",
    "source_ineligible": "Money in a goal is no longer eligible",
}


class InAppNotifier:
    def notify(
        self, person_ids: list[uuid.UUID], kind: str, goal_id: uuid.UUID, goal_name: str
    ) -> None:
        now = get_clock().now()
        title = TITLES.get(kind, "Goal update")
        body = f"{goal_name}: open the goal to see the details."
        for person in person_ids:
            publish.notify_in_app_once(
                person, f"goal:{kind}:{goal_id}", title, body, f"/goals/{goal_id}", now
            )
