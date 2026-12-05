from django.db import models


class Address(models.Model):
    building = models.CharField(max_length=255)
    locality = models.CharField(max_length=255)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = "addresses"

    def __str__(self):
        return f"{self.building}, {self.locality}, {self.state}, {self.country}"
