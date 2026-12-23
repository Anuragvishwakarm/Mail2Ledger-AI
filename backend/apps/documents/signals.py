from django.db.models.signals import post_delete
from django.dispatch import receiver

from . import storage
from .models import SourceFile


@receiver(post_delete, sender=SourceFile)
def remove_file_from_disk(sender, instance, **kwargs):
    """Deleting a SourceFile (directly, or with its user) also deletes the encrypted file."""
    storage.delete(instance.storage_path)
