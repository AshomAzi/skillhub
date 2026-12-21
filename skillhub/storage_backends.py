from django.core.files.storage import Storage, storages


def public_media_storage() -> Storage:
    return storages["public_media"]


def private_delivery_storage() -> Storage:
    return storages["private_deliveries"]
