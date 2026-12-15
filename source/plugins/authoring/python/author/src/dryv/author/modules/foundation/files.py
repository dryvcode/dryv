"""Names for the common kinds of file and their sizes."""

PDF = ("application/pdf",)
DOCUMENT = (
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.oasis.opendocument.text",
)
SPREADSHEET = (
    "text/csv",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
IMAGE = ("image/*",)
VIDEO = ("video/*",)
AUDIO = ("audio/*",)
ARCHIVE = ("application/zip", "application/gzip", "application/x-tar")


def megabytes(count: int) -> int:
    return count * 1_000_000
