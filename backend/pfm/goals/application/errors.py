"""Problem types for goals: plain-language messages with stable codes."""

from __future__ import annotations

from pfm.common.problems import Conflict, NotVisible, Problem

__all__ = [
    "AlreadyLinked",
    "GoalClosed",
    "GoalNotFound",
    "IneligibleSource",
    "NotAllowed",
    "NotYourMoney",
    "Problem",
    "VersionMismatch",
]


class GoalNotFound(NotVisible):
    code = "goal_not_found"
    title = "Goal not found"


class NotAllowed(Problem):
    status = 403
    code = "not_allowed"
    title = "You can't do this"


class NotYourMoney(Problem):
    status = 403
    code = "not_your_money"
    title = "That money isn't yours to link"


class AlreadyLinked(Conflict):
    code = "already_linked"
    title = "That money already backs a goal"


class IneligibleSource(Problem):
    code = "ineligible_source"
    title = "That money can't back an emergency fund"


class GoalClosed(Conflict):
    code = "goal_closed"
    title = "This goal is closed"


class VersionMismatch(Problem):
    status = 412
    code = "version_mismatch"
    title = "The goal changed since you loaded it"
