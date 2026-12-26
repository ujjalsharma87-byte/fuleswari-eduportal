"""Stdlib-only Encrypt-then-MAC authenticated backup archive envelope (FGEB1, SEC-010)."""

import hashlib
import hmac
import os
import secrets
import struct

MAGIC = b"FGEB1"
VERSION = 1
DEFAULT_ITERATIONS = 200_000
MIN_PASSPHRASE_LEN = 12
_HEADER_FMT = ">5sBI16s16s"  # magic(5) + version(1) + iterations(4) + salt(16) + nonce(16) = 42 bytes
_HEADER_LEN = struct.calcsize(_HEADER_FMT)
_TAG_LEN = 32


def _derive_keys(passphrase: str, salt: bytes, iterations: int) -> tuple[bytes, bytes]:
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, int(iterations), dklen=64)
    return dk[:32], dk[32:]


def _xor_keystream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    ctr = 0
    for off in range(0, len(data), 32):
        ks = hmac.new(enc_key, nonce + struct.pack(">Q", ctr), hashlib.sha256).digest()
        chunk = data[off:off + 32]
        out[off:off + len(chunk)] = bytes(a ^ b for a, b in zip(chunk, ks))
        ctr += 1
    return bytes(out)


def encrypt_bytes(plaintext: bytes, passphrase: str, *, iterations: int = DEFAULT_ITERATIONS) -> bytes:
    """Encrypt raw bytes using PBKDF2-HMAC-SHA256 key derivation + Encrypt-then-MAC (FGEB1)."""
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_LEN:
        raise ValueError("Backup encryption passphrase must be at least 12 characters.")
    if not (10_000 <= int(iterations) <= 5_000_000):
        raise ValueError("Invalid PBKDF2 iteration count.")

    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(passphrase, salt, int(iterations))
    header = struct.pack(_HEADER_FMT, MAGIC, VERSION, int(iterations), salt, nonce)
    ciphertext = _xor_keystream(plaintext, enc_key, nonce)
    tag = hmac.new(mac_key, header + ciphertext, hashlib.sha256).digest()
    return header + ciphertext + tag


def decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    """Verify HMAC-SHA256 tag and decrypt FGEB1 authenticated backup archive bytes."""
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_LEN:
        raise ValueError("Invalid passphrase or corrupted encrypted backup archive.")
    if not blob or len(blob) < _HEADER_LEN + _TAG_LEN:
        raise ValueError("Invalid or truncated encrypted backup archive.")

    header = blob[:_HEADER_LEN]
    magic, version, iterations, salt, nonce = struct.unpack(_HEADER_FMT, header)
    if magic != MAGIC or version != VERSION or not (10_000 <= iterations <= 5_000_000):
        raise ValueError("Unsupported encrypted backup archive format.")

    ciphertext = blob[_HEADER_LEN:-_TAG_LEN]
    expected_tag = blob[-_TAG_LEN:]
    enc_key, mac_key = _derive_keys(passphrase, salt, iterations)
    actual_tag = hmac.new(mac_key, header + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_tag, expected_tag):
        raise ValueError("Invalid passphrase or corrupted encrypted backup archive.")

    return _xor_keystream(ciphertext, enc_key, nonce)


def encrypt_bundle_file(src_path: str, passphrase: str, *, dst_path: str | None = None) -> dict:
    """Encrypt a backup zip file on disk using FGEB1 and return output metadata."""
    with open(src_path, "rb") as f:
        plaintext = f.read()
    enc_blob = encrypt_bytes(plaintext, passphrase)
    out_path = dst_path or f"{src_path}.enc"
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(enc_blob)
    sha = hashlib.sha256(enc_blob).hexdigest()
    return {
        "filename": os.path.basename(out_path),
        "path": os.path.abspath(out_path),
        "size_bytes": len(enc_blob),
        "sha256": sha,
        "format": "FGEB1",
    }


def decrypt_bundle_file(src_enc_path: str, passphrase: str, dst_zip_path: str) -> dict:
    """Decrypt and authenticate an FGEB1 backup file to a zip file on disk."""
    with open(src_enc_path, "rb") as f:
        enc_blob = f.read()
    plaintext = decrypt_bytes(enc_blob, passphrase)
    os.makedirs(os.path.dirname(os.path.abspath(dst_zip_path)), exist_ok=True)
    with open(dst_zip_path, "wb") as f:
        f.write(plaintext)
    sha = hashlib.sha256(plaintext).hexdigest()
    return {
        "filename": os.path.basename(dst_zip_path),
        "path": os.path.abspath(dst_zip_path),
        "size_bytes": len(plaintext),
        "sha256": sha,
    }
