from django.db import models
from django.db.models import Sum


class Debt(models.Model):
    STATUS_UNPAID = "unpaid"
    STATUS_PARTIAL = "partial"
    STATUS_PAID = "paid"

    STATUS_CHOICES = [
        (STATUS_UNPAID, "To'lanmagan"),
        (STATUS_PARTIAL, "Qisman to'langan"),
        (STATUS_PAID, "To'langan"),
    ]

    customer_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40)
    service = models.CharField(max_length=255)
    note = models.TextField(blank=True, default="")
    total_amount = models.BigIntegerField()
    paid_amount = models.BigIntegerField(default=0)
    remaining_amount = models.BigIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_UNPAID)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def recalculate(self):
        paid_sum = self.payments.aggregate(total=Sum("amount"))["total"] or 0
        self.paid_amount = int(paid_sum)
        self.remaining_amount = max(int(self.total_amount) - self.paid_amount, 0)

        if self.remaining_amount <= 0 and int(self.total_amount) > 0:
            self.status = self.STATUS_PAID
        elif self.paid_amount > 0:
            self.status = self.STATUS_PARTIAL
        else:
            self.status = self.STATUS_UNPAID

        self.save(update_fields=["paid_amount", "remaining_amount", "status"])

    def save(self, *args, **kwargs):
        if self.pk is None:
            self.paid_amount = int(self.paid_amount or 0)
            self.remaining_amount = max(int(self.total_amount or 0) - self.paid_amount, 0)
            if self.remaining_amount <= 0 and int(self.total_amount or 0) > 0:
                self.status = self.STATUS_PAID
            elif self.paid_amount > 0:
                self.status = self.STATUS_PARTIAL
            else:
                self.status = self.STATUS_UNPAID
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.customer_name} - {self.remaining_amount}"


class Payment(models.Model):
    METHOD_CASH = "cash"
    METHOD_CLICK = "click"
    METHOD_PAYME = "payme"

    METHOD_CHOICES = [
        (METHOD_CASH, "Naqd"),
        (METHOD_CLICK, "Click"),
        (METHOD_PAYME, "Payme"),
    ]

    debt = models.ForeignKey(Debt, on_delete=models.CASCADE, related_name="payments")
    amount = models.BigIntegerField()
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_CASH)
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.debt.customer_name}: {self.amount}"