"""The blockchain ledger: blocks, transactions and chain verification."""

from django.db import models


class TransactionType(models.TextChoices):
    GENESIS = "genesis", "Genesis"
    ISSUE = "issue", "Certificate issued"
    REVOKE = "revoke", "Certificate revoked"
    AMEND = "amend", "Certificate amended"


class Block(models.Model):
    """A single, immutable block in the CertChain ledger.

    Every block commits to the previous one through ``previous_hash`` and to its
    own payload through ``merkle_root``.  Changing any historical field changes
    the block hash and therefore invalidates the whole chain that follows it.
    """

    index = models.PositiveIntegerField(unique=True, db_index=True)
    timestamp = models.DateTimeField()
    previous_hash = models.CharField(max_length=64, db_index=True)
    merkle_root = models.CharField(max_length=64)
    nonce = models.BigIntegerField(default=0)
    hash = models.CharField(max_length=64, unique=True)
    data_type = models.CharField(
        max_length=20, choices=TransactionType.choices, default=TransactionType.ISSUE
    )
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["index"]
        verbose_name = "block"
        verbose_name_plural = "blocks"

    def __str__(self):
        return f"Block #{self.index} ({self.data_type})"

    # -- Helpers ----------------------------------------------------------
    @property
    def short_hash(self):
        return f"{self.hash[:10]}…{self.hash[-8:]}"

    @property
    def transaction_count(self):
        return len(self.data.get("transactions", [])) if isinstance(self.data, dict) else 0

    @property
    def previous_short_hash(self):
        return f"{self.previous_hash[:10]}…{self.previous_hash[-8:]}"
