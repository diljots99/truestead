"""Categorisation tables (data-model.md). References to other modules are plain UUID columns."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Stamped(TenantOwnedModel):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class CategorisationRule(Stamped):
    class Origin(models.TextChoices):
        OWNER = "owner"
        LEARNED = "learned"
        ASSISTANT = "assistant"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.CharField(max_length=200)
    conditions = models.JSONField()
    category_id = models.UUIDField(null=True, blank=True)
    split_parts = models.JSONField(null=True, blank=True)
    specificity = models.IntegerField(default=0)
    pinned_rank = models.IntegerField(null=True, blank=True)
    origin = models.CharField(max_length=10, choices=Origin.choices, default=Origin.OWNER)
    learned_from_correction_id = models.UUIDField(null=True, blank=True)
    conflict_flag = models.BooleanField(default=False)
    enabled = models.BooleanField(default=True)
    usage_count = models.BigIntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cat_rule"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "pinned_rank"],
                condition=Q(pinned_rank__isnull=False, deleted_at__isnull=True),
                name="cat_rule_pinned_rank_unique",
            ),
            models.CheckConstraint(
                condition=Q(category_id__isnull=False) | Q(split_parts__isnull=False),
                name="cat_rule_has_result",
            ),
            models.CheckConstraint(
                condition=Q(pinned_rank__isnull=True) | Q(pinned_rank__gte=1),
                name="cat_rule_rank_positive",
            ),
        ]


class CategorisationSettings(Stamped):
    auto_apply_high = models.BooleanField(default=True)
    starter_rules_enabled = models.BooleanField(default=True)
    starter_version_seen = models.IntegerField(default=0)
    ruleset_version = models.IntegerField(default=1)

    class Meta:
        db_table = "cat_settings"
        constraints = [models.UniqueConstraint(fields=["tenant_id"], name="cat_settings_one")]


class StarterRuleOverride(Stamped):
    rule_key = models.CharField(max_length=120)
    enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "cat_starter_override"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "rule_key"], name="cat_starter_key_unique")
        ]


class Payee(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.CharField(max_length=200)
    is_person = models.BooleanField(default=False)
    person_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    roles = models.JSONField(default=list, blank=True)
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="merged_from"
    )

    class Meta:
        db_table = "cat_payee"


class PayeeAlias(Stamped):
    class Kind(models.TextChoices):
        VPA = "vpa"
        NAME = "name"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    payee = models.ForeignKey(Payee, on_delete=models.PROTECT, related_name="aliases")
    value_normalised = models.CharField(max_length=300)
    kind = models.CharField(max_length=4, choices=Kind.choices)

    class Meta:
        db_table = "cat_payee_alias"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "kind", "value_normalised"], name="cat_alias_unique"
            )
        ]


class EntryAssociation(Stamped):
    """One meaning of a payment: a person, a kind and the part of the entry it covers."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_id = models.UUIDField()
    payee = models.ForeignKey(Payee, on_delete=models.PROTECT, related_name="associations")
    kind = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    note = models.TextField(blank=True, default="")
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cat_entry_association"
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__isnull=True) | Q(amount__gt=0), name="cat_assoc_amount_positive"
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "entry_id"], name="cat_assoc_entry"),
            models.Index(fields=["tenant_id", "payee"], name="cat_assoc_payee"),
        ]


class PayeeMerge(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    source = models.ForeignKey(Payee, on_delete=models.PROTECT, related_name="+")
    target = models.ForeignKey(Payee, on_delete=models.PROTECT, related_name="+")
    moved_aliases = models.JSONField(default=list)
    moved_entries = models.JSONField(default=list)
    moved_upi_ids = models.JSONField(default=list)
    moved_associations = models.JSONField(default=list)
    roles_before = models.JSONField(default=list)
    undone_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cat_payee_merge"


class EntryPayee(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_id = models.UUIDField()
    payee = models.ForeignKey(Payee, null=True, blank=True, on_delete=models.PROTECT)
    version = models.IntegerField(default=1)
    source = models.CharField(max_length=10, default="auto")  # auto | owner | merge

    class Meta:
        db_table = "cat_entry_payee"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "entry_id", "version"], name="cat_ep_ver")
        ]
        indexes = [models.Index(fields=["tenant_id", "entry_id"], name="cat_ep_entry")]


class CategorisationAttempt(Stamped):
    class Outcome(models.TextChoices):
        APPLIED = "applied"
        SUGGESTED = "suggested"
        NO_MATCH = "no_match"
        CONFLICT = "conflict"
        SKIPPED_TRANSFER = "skipped_transfer"
        BLOCKED_LOCKED = "blocked_locked"
        ERROR = "error"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_id = models.UUIDField()
    line_id = models.UUIDField(null=True, blank=True)
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    rule_id = models.UUIDField(null=True, blank=True)
    ruleset_version = models.IntegerField(default=0)
    candidates = models.JSONField(default=list)
    reason = models.TextField(blank=True)

    class Meta:
        db_table = "cat_attempt"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "entry_id", "line_id", "ruleset_version"],
                name="cat_attempt_once",
                nulls_distinct=False,
            ),
            models.CheckConstraint(condition=Q(ruleset_version__gte=0), name="cat_attempt_version"),
        ]


class CategorisationQueueItem(Stamped):
    entry_id = models.UUIDField()
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cat_queue"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "entry_id"], name="cat_q_once")]


class Suggestion(Stamped):
    class State(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        REJECTED = "rejected"
        SUPERSEDED = "superseded"

    class Source(models.TextChoices):
        RULE = "rule"
        REFUND = "refund"
        AI = "ai"
        SPLIT = "split"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    line_id = models.UUIDField()
    entry_id = models.UUIDField()
    category_id = models.UUIDField(null=True, blank=True)
    split_parts = models.JSONField(null=True, blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=4)
    source = models.CharField(max_length=10, choices=Source.choices)
    rule_id = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    reason = models.TextField(blank=True)

    class Meta:
        db_table = "cat_suggestion"
        constraints = [
            models.CheckConstraint(
                condition=Q(confidence__gte=0, confidence__lte=1), name="cat_sugg_conf"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "line_id", "category_id"],
                condition=Q(state="pending"),
                name="cat_sugg_one_pending",
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "line_id"], name="cat_sugg_line")]


class Correction(Stamped):
    class Direction(models.TextChoices):
        RECATEGORISED = "recategorised"
        FIRST_TAG = "first_tag"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    line_id = models.UUIDField()
    entry_id = models.UUIDField()
    from_category_id = models.UUIDField(null=True, blank=True)
    to_category_id = models.UUIDField()
    payee_id = models.UUIDField(null=True, blank=True)
    direction = models.CharField(max_length=14, choices=Direction.choices)

    class Meta:
        db_table = "cat_correction"


class RuleProposal(Stamped):
    class State(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        DISMISSED = "dismissed"
        EXPIRED = "expired"

    class Source(models.TextChoices):
        LEARNED = "learned"
        ASSISTANT = "assistant"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.LEARNED)
    name = models.CharField(max_length=200)
    conditions = models.JSONField()
    category_id = models.UUIDField()
    conflict_flag = models.BooleanField(default=False)
    alternatives = models.JSONField(default=list)
    correction_id = models.UUIDField(null=True, blank=True)
    rule_id = models.UUIDField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "cat_rule_proposal"


class RuleApplicationPreview(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    kind = models.CharField(max_length=12)  # rule | payee
    rule_id = models.UUIDField(null=True, blank=True)
    payee_id = models.UUIDField(null=True, blank=True)
    category_id = models.UUIDField(null=True, blank=True)
    line_ids = models.JSONField(default=list)
    line_set_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cat_apply_preview"


class AiProviderCredential(Stamped):
    """The owner's own AI key, kept only as ciphertext and never returned (research R10)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    provider = models.CharField(max_length=12, default="anthropic")
    key_ciphertext = models.BinaryField()
    daily_group_cap = models.PositiveIntegerField(default=200)
    enabled = models.BooleanField(default=False)
    last_used_at = models.DateTimeField(null=True, blank=True)
    used_on = models.DateField(null=True, blank=True)
    used_today = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "cat_ai_credential"
        constraints = [models.UniqueConstraint(fields=("tenant_id",), name="cat_ai_one_per_tenant")]
