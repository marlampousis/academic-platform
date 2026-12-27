"""Offline text check for four original S08 CVs. No DB or provider calls."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import unicodedata
import zipfile

from app.documents.utils.text_extraction import extract_text_from_pdf
from s08_demo import cohort

HASHES = json.loads((Path(__file__).parent / "demo/s08_hashes.json").read_text())
CASES = ("C01", "C04", "C07", "C08")


def normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def check_text(code, text):
    person = cohort()[int(code[1:]) - 1]
    expected = [person["email"]]
    if person["profile"]["specialization"]:
        expected.append(person["profile"]["specialization"])
    for records in person["records"].values():
        for record in records:
            expected.append(record.get("title") or record["course_title"])
            for field in ("end_year", "publication_year", "academic_year"):
                if field in record:
                    expected.append(str(record[field]))
    content = normalized(text)
    if any(normalized(item) not in content for item in expected):
        raise ValueError(f"{code}: expected text missing or unreadable")
    if code in ("C04", "C08") and "phd" in content.casefold():
        raise ValueError(f"{code}: unexpected doctorate text")
    if code == "C08" and "No academic records supplied." not in content:
        raise ValueError("C08: missing sparse profile marker")


def run(archive, hashes=HASHES):
    with zipfile.ZipFile(archive) as kit, tempfile.TemporaryDirectory() as folder:
        for code in CASES:
            name = f"{code}_CV.pdf"
            member = f"{code}/{name}"
            if kit.namelist().count(member) != 1 or kit.getinfo(member).file_size > 5242880:
                raise ValueError(f"{code}: missing, duplicate or oversized CV")
            data = kit.read(member)
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError(f"{code}: original kit hash mismatch")
            path = Path(folder) / name
            path.write_bytes(data)
            check_text(code, extract_text_from_pdf(str(path)))
            print(f"{code} | hash and PDF text checks passed")
    print("Offline CV preflight passed. No AI calls or database changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    try:
        run(parser.parse_args().archive)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"STOP - {exc}") from None
