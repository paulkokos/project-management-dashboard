"""
Signal handlers for Projects app
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Project

# Milestone activity is logged by MilestoneViewSet, which knows the acting
# user. A post_save handler used to log every save a second time with
# user=None, so each change appeared twice in the audit trail.


@receiver(post_save, sender=Project)
def log_health_or_status_change(sender, instance, created, **kwargs):
    """Log project status or health changes"""
    if not created:
        # Could track previous values here if using django-audit-log
        pass
