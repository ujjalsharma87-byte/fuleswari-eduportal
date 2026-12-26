"""Scheduled Nightly Recovery Bundle CLI + Off-Site FGEB1 Archive Encryption (SEC-010)."""

import argparse
import json
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import database as dbm
import db_health
import erp


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fuleswari EduPortal Nightly Backup & Encryption CLI")
    parser.add_argument("--label", default="nightly", help="Backup bundle label (default: nightly)")
    parser.add_argument("--keep", type=int, default=None, help="Retain latest N recovery bundles after creation")
    parser.add_argument(
        "--encrypt-out",
        default="",
        help="Optional directory for off-site FGEB1 encrypted archive (.zip.enc); requires ERP_BACKUP_PASSPHRASE",
    )
    parser.add_argument("--decrypt", default="", help="Emergency CLI mode: decrypt an FGEB1 .zip.enc file")
    parser.add_argument("--out", default="", help="Output .zip path for --decrypt mode")
    args = parser.parse_args(argv)

    if args.decrypt:
        passphrase = os.environ.get("ERP_BACKUP_PASSPHRASE", "")
        if len(passphrase) < 12:
            sys.stderr.write(json.dumps({"ok": False, "error": "ERP_BACKUP_PASSPHRASE (>=12 chars) is required."}) + "\n")
            return 1
        out_zip = args.out or (args.decrypt[:-4] if args.decrypt.endswith(".enc") else f"{args.decrypt}.zip")
        try:
            meta = erp.decrypt_bundle_file(args.decrypt, passphrase, out_zip)
            print(json.dumps({"ok": True, "decrypted": meta}))
            return 0
        except Exception as exc:
            sys.stderr.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
            return 1

    with dbm.connect() as conn:
        db_health.ensure_migrations(conn)
        erp.ensure_portals_schema(conn)
        erp.ensure_auth_security_schema(conn)
        bundle = erp.create_full_recovery_bundle(conn, label=args.label, user=None, ip="cli")

    ver = erp.verify_full_recovery_bundle(bundle["filename"])
    if not ver.get("valid"):
        sys.stderr.write(json.dumps({"ok": False, "error": "Bundle integrity verification failed", "verify": ver}) + "\n")
        return 1

    extra_pruned = []
    if args.keep is not None:
        extra_pruned = erp.prune_recovery_bundles(keep_latest=args.keep)

    encrypt_out = (args.encrypt_out or os.environ.get("ERP_OFFSITE_BACKUP_DIR", "")).strip()
    encrypted_meta = None
    if encrypt_out:
        passphrase = os.environ.get("ERP_BACKUP_PASSPHRASE", "")
        if len(passphrase) < 12:
            sys.stderr.write(json.dumps({"ok": False, "error": "ERP_BACKUP_PASSPHRASE (>=12 chars) is required for --encrypt-out."}) + "\n")
            return 1
        src_zip = os.path.join(db_health.BACKUP_DIR, bundle["filename"])
        dst_enc = os.path.join(encrypt_out, f"{bundle['filename']}.enc")
        encrypted_meta = erp.encrypt_bundle_file(src_zip, passphrase, dst_path=dst_enc)
        with open(encrypted_meta["path"], "rb") as f:
            dec = erp.decrypt_bytes(f.read(), passphrase)
        if len(dec) != bundle["size_bytes"]:
            sys.stderr.write(json.dumps({"ok": False, "error": "Encrypted archive verification mismatch."}) + "\n")
            return 1
        encrypted_meta["mac_verified"] = True

    summary = {
        "ok": True,
        "bundle": bundle["filename"],
        "verified": True,
        "db_sha256": bundle["db_sha256"],
        "vault_files_verified": ver["vault_files_verified"],
        "pruned_bundles": sorted(set(bundle.get("pruned_bundles", [])) | set(extra_pruned)),
        "encrypted_offsite": encrypted_meta,
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
