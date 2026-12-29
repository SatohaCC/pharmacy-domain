"""薬歴のドメインサービス。"""

from collections.abc import Mapping, Sequence
from datetime import UTC

from app.domain.medication_history.entities import CareEvent, MedicationRevision
from app.domain.medication_history.value_objects import RevisionKind


def resolve_effective_entries(
    event: CareEvent, revisions: Sequence[MedicationRevision]
) -> Mapping[str, str]:
    """原記載へ確定済みの追記・訂正を時系列適用し、有効本文（訂正前旧値除外）を返す。"""
    entries: dict[str, str] = (
        {item.value: value for item, value in event.draft.entries.items()}
        if event.draft is not None
        else {}
    )
    confirmed = sorted(
        (rev for rev in revisions if rev.confirmed_at is not None),
        key=lambda rev: (rev.recorded_at.value.astimezone(UTC), rev.id.value),
    )
    for rev in confirmed:
        if rev.kind == RevisionKind.CORRECTION:
            for item, value in rev.entries.items():
                entries[item.value] = value
        else:
            for item, value in rev.entries.items():
                prev = entries.get(item.value, "")
                entries[item.value] = f"{prev}\n{value}" if prev else value
    return entries
