"""Validate certificate uploads and attach them to a Notion training record."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import requests

MAX_BYTES = 20 * 1024 * 1024


def evidence_files(page: dict) -> list[dict]:
    evidence = page.get("properties", {}).get("evidence", {})
    return [
        {"name": item.get("name", "Certificate"), "type": item.get("type"),
         "url": item.get(item.get("type", ""), {}).get("url")}
        for item in evidence.get("files", [])
        if item.get("type") in {"file", "external"}
    ]


def download_certificate(url: str) -> bytes:
    if urlsplit(url).scheme != "https":
        raise ValueError("Certificate URL must use HTTPS.")
    with requests.get(url, stream=True, timeout=30, allow_redirects=False) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Certificate download was redirected or unavailable.")
        data = bytearray()
        for chunk in response.iter_content(64 * 1024):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Certificate exceeds the 20 MB preview limit.")
    return bytes(data)


def certificate_file(upload) -> tuple[str, bytes]:
    name = Path(upload.name.replace("\\", "/")).name
    data = upload.getvalue()
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Choose a non-empty certificate up to 20 MB.")
    extension = Path(name).suffix.lower()
    signatures = {
        ".pdf": b"%PDF-",
        ".png": b"\x89PNG\r\n\x1a\n",
        ".jpg": b"\xff\xd8\xff",
        ".jpeg": b"\xff\xd8\xff",
    }
    if extension not in signatures or not data.startswith(signatures[extension]):
        raise ValueError("The certificate must be a PDF, PNG or JPEG file.")
    return name, data


def attach_certificate(helper, record_id: str, name: str, data: bytes) -> None:
    # NotionHelper requires a local path and uses its basename for MIME detection.
    with TemporaryDirectory() as directory:
        path = Path(directory) / name
        path.write_bytes(data)
        result = helper.one_step_file_to_page_property(record_id, "evidence", str(path), name)
        if not isinstance(result, dict) or result.get("object") != "page":
            raise RuntimeError("Notion did not confirm the evidence attachment.")
