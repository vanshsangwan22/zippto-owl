"""Load and validate the tables supplied in the Zippto dataset archive."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd
import requests

REQUIRED_FILES = {
    "orders": "orders.csv",
    "customers": "customers.csv",
    "stores": "stores.csv",
    "riders": "riders.csv",
    "experiment_assignment": "experiment_assignment.csv",
    "cost_rider_by_hour": "cost_rider_by_hour.csv",
    "cost_sheet": "cost_sheet.json",
    "questions": "questions.md",
}
PUBLIC_DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"


def download_public_dataset(timeout: int = 60) -> bytes:
    """Download the challenge-provided archive without storing it in Git."""
    try:
        response = requests.get(PUBLIC_DATASET_URL, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ValueError(f"Could not download the official challenge dataset: {exc}") from exc
    content = response.content
    if not content.startswith(b"PK"):
        raise ValueError("The public dataset URL did not return a ZIP archive")
    return content


def load_dataset(archive_path: str | Path | bytes) -> dict[str, pd.DataFrame | dict | str]:
    """Read all required source tables directly from the ZIP without changing it."""
    if isinstance(archive_path, bytes):
        archive_source = BytesIO(archive_path)
        label = "uploaded archive"
    else:
        path = Path(archive_path)
        if not path.is_file():
            raise FileNotFoundError(f"Dataset archive not found: {path}")
        archive_source = path
        label = str(path)

    try:
        with ZipFile(archive_source) as archive:
            names = set(archive.namelist())
            missing = [member for member in REQUIRED_FILES.values() if member not in names]
            if missing:
                raise ValueError("Dataset archive is missing required files: " + ", ".join(missing))

            data: dict[str, pd.DataFrame | dict | str] = {}
            for key, member in REQUIRED_FILES.items():
                with archive.open(member) as file:
                    if member.endswith(".csv"):
                        data[key] = pd.read_csv(file)
                    elif member.endswith(".json"):
                        import json

                        data[key] = json.load(file)
                    else:
                        data[key] = file.read().decode("utf-8")
            return data
    except BadZipFile as exc:
        raise ValueError(f"Not a readable ZIP archive: {label}") from exc
