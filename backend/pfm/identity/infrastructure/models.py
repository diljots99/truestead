"""Households (tenants), memberships and people (data-model.md, Identity module)."""

from django.conf import settings
from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Tenant(models.Model):
    """A household. Row-level security limits it to the active household (policy on `id`)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.CharField(max_length=200)
    time_zone = models.CharField(max_length=64, default="Asia/Kolkata")
    reporting_currency = models.CharField(max_length=3, default="INR")
    period_locking_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tenant"


class Person(TenantOwnedModel):
    class Kind(models.TextChoices):
        HOUSEHOLD_MEMBER = "household_member"
        OTHER = "other"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)

    class Relationship(models.TextChoices):
        SELF = "self"
        SPOUSE = "spouse"
        PARENT = "parent"
        CHILD = "child"
        SIBLING = "sibling"
        OTHER_FAMILY = "other_family"
        FRIEND = "friend"
        OTHER = "other"

    display_name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    active = models.BooleanField(default=True)
    relationship = models.CharField(
        max_length=16, choices=Relationship.choices, null=True, blank=True
    )
    # False for someone outside the household: their shares are left out of the owner's figures.
    in_household = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "person"


class Membership(TenantOwnedModel):
    class Role(models.TextChoices):
        OWNER = "owner"
        MEMBER = "member"
        GUEST = "guest"  # F11: read-only access to stored report copies, with an expiry

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, db_constraint=True)
    role = models.CharField(max_length=10, choices=Role.choices)
    person = models.ForeignKey(Person, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "membership"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "user"], name="membership_unique_user"),
            models.UniqueConstraint(
                fields=["tenant_id"],
                condition=models.Q(role="owner"),
                name="membership_one_owner_per_tenant",
            ),
        ]
