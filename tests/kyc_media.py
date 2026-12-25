"""Minimal files that pass the KYC content checks (JPEG and WebM signatures, realistic sizes)."""

from django.core.files.uploadedfile import SimpleUploadedFile

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * (20 * 1024)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * (20 * 1024)
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * (60 * 1024)
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (60 * 1024)


def upload(name, data, content_type):
    return SimpleUploadedFile(name, data, content_type=content_type)


def media(document_type="PASSPORT"):
    files = {
        "document_front": upload("front.jpg", JPEG, "image/jpeg"),
        "face_still": upload("face.jpg", JPEG, "image/jpeg"),
        "face_video": upload("face.webm", WEBM, "video/webm"),
    }
    if document_type in ("NATIONAL_ID", "DRIVING_LICENCE"):
        files["document_back"] = upload("back.png", PNG, "image/png")
    return files
