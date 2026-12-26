"""Shared file upload Base64 decoding, magic-byte validation, and filename sanitization (SEC-007 / SEC-013)."""

import base64
import binascii
import io
import os
import re
import zipfile

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_ZIP_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 MB

CANONICAL_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".csv": "text/csv; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}

_BINARY_PREFIXES = (
    b"MZ",
    b"\x7fELF",
    b"%PDF-",
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"PK\x03\x04",
)


def sanitize_download_filename(filename: str, fallback: str = "download") -> str:
    """Strip path components and header-breaking control/quote characters from filenames."""
    raw_name = os.path.basename(str(filename or "").strip())
    cleaned = re.sub(r'[\x00-\x1f\x7f"\\]+', "_", raw_name).strip(" .")
    return cleaned or fallback


def decode_base64_upload(content_base64: str, *, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Strictly validate Base64 upload payloads (optional data: prefix stripped) and enforce size limit."""
    b64 = str(content_base64 or "").strip()
    if b64.startswith("data:") and "," in b64:
        b64 = b64.split(",", 1)[1]
    b64_clean = re.sub(r"\s+", "", b64)
    if not b64_clean:
        raise ValueError("Uploaded file content is empty.")

    limit_mb = max(1, max_bytes // (1024 * 1024))
    if len(b64_clean) > ((max_bytes * 4) // 3) + 64:
        raise ValueError(f"File exceeds {limit_mb} MB limit.")

    try:
        raw = base64.b64decode(b64_clean, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 file content.") from exc

    if len(raw) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(raw) > max_bytes:
        raise ValueError(f"File exceeds {limit_mb} MB limit.")
    return raw


def _validate_ooxml_zip(raw: bytes, required_members: tuple[str, ...], label: str) -> None:
    """Verify OOXML ZIP magic header, safe archive member paths, bomb size cap, and required entries."""
    if not raw.startswith(b"PK\x03\x04"):
        raise ValueError(f"File content does not match the declared '.{label.lower()}' file type.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            total_uncompressed = 0
            names = set()
            for info in zf.infolist():
                member = info.filename
                if member.startswith(("/", "\\")) or ".." in re.split(r"[/\\]+", member):
                    raise ValueError(f"Unsafe archive path in {label}.")
                total_uncompressed += max(0, int(info.file_size))
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError(f"{label} uncompressed content exceeds safety limit.")
                names.add(member)
            for req in required_members:
                if req not in names:
                    raise ValueError(f"Invalid {label} file structure.")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid {label} archive.") from exc


def validate_file_signature(filename: str, raw: bytes, *, allowed_exts) -> tuple[str, str, str]:
    """Validate filename extension, raw file magic bytes / UTF-8 text integrity, and return canonical MIME."""
    orig_name = sanitize_download_filename(filename, fallback="")
    if not orig_name:
        raise ValueError("Document filename is required.")
    ext = os.path.splitext(orig_name)[1].lower()
    norm_allowed = {e.lower() for e in allowed_exts}
    if ext not in norm_allowed:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(norm_allowed))}")
    if not raw:
        raise ValueError("Uploaded file is empty.")

    if ext == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("File content does not match the declared '.pdf' file type.")
    elif ext == ".png":
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("File content does not match the declared '.png' file type.")
    elif ext in (".jpg", ".jpeg"):
        if not raw.startswith(b"\xff\xd8\xff"):
            raise ValueError(f"File content does not match the declared '{ext}' file type.")
    elif ext == ".webp":
        if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
            raise ValueError("File content does not match the declared '.webp' file type.")
    elif ext == ".xlsx":
        _validate_ooxml_zip(raw, ("[Content_Types].xml",), "XLSX")
    elif ext == ".docx":
        _validate_ooxml_zip(raw, ("[Content_Types].xml", "word/document.xml"), "DOCX")
    elif ext in (".csv", ".txt"):
        if b"\x00" in raw or raw.startswith(_BINARY_PREFIXES):
            raise ValueError(f"File content does not match the declared '{ext}' file type.")
        try:
            raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Invalid UTF-8 text content for {ext} file.") from exc
    else:
        raise ValueError(f"Unsupported file extension '{ext}'.")

    return orig_name, ext, CANONICAL_MIME_BY_EXT.get(ext, "application/octet-stream")
