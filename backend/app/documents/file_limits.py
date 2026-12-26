"""Limits on individual uploads and combined binary evidence per submission."""
UPLOAD_DIR = "uploads"
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 50 * 1024 * 1024


class EvidenceTooLarge(ValueError):
    pass


def read_limited(stream, remaining=MAX_FILE_BYTES):
    limit = min(MAX_FILE_BYTES, remaining)
    if limit < 0:
        raise EvidenceTooLarge()
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise EvidenceTooLarge()
    return data
