"""Local-only enrolment: generate a secret and display a terminal QR code."""
import argparse
import os
import re
import tempfile
import tomllib
from pathlib import Path

import pyotp
import qrcode

from training_auth import valid_secret

SECRETS_PATH = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"


def enrol(path: Path, show_existing: bool = False) -> str:
    original = path.read_text(encoding="utf-8")
    config = tomllib.loads(original)
    if not isinstance(config.get("app", {}).get("PASSWORD"), str) or not config["app"]["PASSWORD"]:
        raise ValueError("Set [app].PASSWORD before enrolling.")
    existing = config["app"].get("TOTP_SECRET", "")
    if valid_secret(existing):
        if not show_existing:
            raise ValueError("Authenticator already configured. Use --show-existing only to enrol a trusted device.")
        return existing
    if existing:
        raise ValueError("TOTP_SECRET is invalid. Remove the invalid setting before enrolling.")
    secret = pyotp.random_base32()
    # Preserve comments and other secrets; only insert or replace the empty setting.
    header = re.search(r"(?m)^\[app\][ \t]*(?:#.*)?$", original)
    if not header:
        raise ValueError("Expected an explicit [app] section in secrets.toml.")
    end = re.search(r"(?m)^\s*\[", original[header.end():])
    stop = header.end() + end.start() if end else len(original)
    section = original[header.end():stop]
    if "TOTP_SECRET" in config["app"]:
        section, count = re.subn(r'(?m)^[ \t]*TOTP_SECRET[ \t]*=[ \t]*(?:""|\'\')[ \t]*(?:#.*)?$', f'TOTP_SECRET = "{secret}"', section)
        if count != 1:
            raise ValueError("Remove the empty TOTP_SECRET setting before enrolling.")
    else:
        section = f'\nTOTP_SECRET = "{secret}"' + section
    updated = original[:header.end()] + section + original[stop:]
    if tomllib.loads(updated)["app"]["TOTP_SECRET"] != secret:
        raise ValueError("Unable to safely update secrets.toml.")
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".totp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(updated)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return secret


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show-existing", action="store_true", help="Show an existing key on a trusted terminal.")
    args = parser.parse_args()
    try:
        secret = enrol(SECRETS_PATH, args.show_existing)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Setup failed: {error}\n")
    uri = pyotp.TOTP(secret).provisioning_uri(name="Administrator", issuer_name="Staff Training")
    qr = qrcode.QRCode()
    qr.add_data(uri)
    qr.print_ascii(invert=True)
    print("Scan this QR code with Google Authenticator (+ → Scan a QR code).")
    print("Alternatively choose Enter a setup key (time based), then enter:", secret)
    print("Keep this key private. Clear the terminal afterwards, and restart Streamlit.")


if __name__ == "__main__":
    main()
