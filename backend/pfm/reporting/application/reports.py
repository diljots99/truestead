"""Running a report for a person: scope permission, facts, builders, stamp (T031, T032)."""

from __future__ import annotations

from typing import Any

from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.reporting.application.generate import Generated, generate
from pfm.reporting.domain.model import ParamsError, ReportParams
from pfm.reporting.infrastructure.facts import build_facts


class BadReport(Problem):
    code = "invalid_report"
    title = "That report can't be made"


def check_scope(actor: Actor, params: ReportParams) -> None:
    """The owner may ask for any scope; a member only for their own figures (US6, FR-016)."""
    if actor.is_owner:
        return
    if params.scope.kind != "member" or params.scope.person_id != actor.person_id:
        raise NotVisible("You can only see reports for your own figures.")


def parse_params(data: dict[str, Any]) -> ReportParams:
    try:
        return ReportParams.from_json(data)
    except ParamsError as exc:
        raise BadReport(str(exc)) from exc


def run(actor: Actor, params: ReportParams) -> Generated:
    check_scope(actor, params)
    facts = build_facts(actor)
    try:
        return generate(params, facts)
    except ParamsError as exc:
        raise BadReport(str(exc)) from exc
