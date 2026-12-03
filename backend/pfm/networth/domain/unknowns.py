"""Unknown handling: items without a value are listed with a reason and never counted (FR-006)."""

from __future__ import annotations

from dataclasses import dataclass

from pfm.common.networth_contract import Side, UnknownReason, ValuedItem

# one table: plain-language message and where to fix it (data-model "Unknown reasons")
REASONS: dict[UnknownReason, tuple[str, str]] = {
    UnknownReason.NO_PUBLISHED_PRICE: (
        "No published price yet, so it isn't counted.",
        "Add a price or valuation",
    ),
    UnknownReason.UNKNOWN_OUTSTANDING: (
        "The amount still owed isn't known, so it isn't counted.",
        "Enter the outstanding amount",
    ),
    UnknownReason.UNKNOWN_OPENING_BALANCE: (
        "The opening balance isn't known, so it isn't counted.",
        "Enter the opening balance",
    ),
    UnknownReason.NO_EXCHANGE_RATE: (
        "There is no exchange rate for this date, so it isn't converted or counted.",
        "Add the exchange rate",
    ),
    UnknownReason.NO_VALUATION: (
        "It has no valuation yet, so it isn't counted.",
        "Add a valuation",
    ),
    UnknownReason.SOURCE_UNAVAILABLE: (
        "This part couldn't be read just now, so it isn't counted. Try again shortly.",
        "Try again",
    ),
}


@dataclass(frozen=True)
class UnknownItem:
    item_id: str
    source: dict[str, str]
    label: str
    side: str
    reason_code: str
    reason_message: str
    fix_action: str
    fix_link: str


def unknown_items(items: list[ValuedItem]) -> list[UnknownItem]:
    """Every unknown item, sorted by side (assets first) then label."""
    found = []
    for item in items:
        if item.unknown_reason is None:
            continue
        message, action = REASONS[item.unknown_reason]
        found.append(
            UnknownItem(
                str(item.item_id),
                {"module": item.source.module, "kind": item.source.kind, "id": item.source.id},
                item.label,
                item.side.value,
                item.unknown_reason.value,
                message,
                action,
                item.fix_link,
            )
        )
    return sorted(found, key=lambda u: (u.side != Side.ASSET.value, u.label.lower(), u.item_id))


def excludes(items: list[ValuedItem], side: Side) -> int:
    return sum(1 for i in items if i.side is side and i.is_unknown)
