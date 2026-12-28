"""Base class shared by all dataset loaders."""

import logging
import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger(__name__)

DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR", "/data/raw"))


def records_without_nan(df: pd.DataFrame) -> list[dict]:
    """Rows of a frame as dicts, a missing value being None so that it is stored as NULL.

    A float64 column cannot hold None: `df.where(pd.notna(df), None)` leaves its holes as NaN,
    which PostgreSQL stores as the number NaN. Hence the cast to object first.
    """
    return df.astype(object).where(pd.notna(df), None).to_dict("records")


def require_free_disk() -> None:
    """Refuse to start below MIN_FREE_DISK_GB free on the disk of the downloads.

    On the cluster that disk also holds PostgreSQL and Elasticsearch: a load that fills it takes the
    API down. Unset, there is no minimum: elsewhere the download disk says nothing of the database's.
    """
    minimum = float(os.getenv("MIN_FREE_DISK_GB") or 0)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(DOWNLOAD_DIR).free / 1e9
    if free < minimum:
        raise RuntimeError(f"not loading: {free:.1f} GB free on {DOWNLOAD_DIR}, {minimum:g} GB needed")


class BaseLoader(ABC):
    """Download a dataset file if not already cached, then load into PostgreSQL."""

    name: str          # human-readable label used in logs
    filename: str      # local file name inside DOWNLOAD_DIR
    url: str           # upstream download URL

    def run(self, force_download: bool = False) -> None:
        require_free_disk()
        path = self._download(force_download)
        log.info("[%s] loading into database", self.name)
        self.load(path)
        log.info("[%s] done", self.name)

    def _download(self, force: bool) -> Path:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        dest = DOWNLOAD_DIR / self.filename
        if dest.exists() and not force:
            log.info("[%s] already cached at %s — skipping download", self.name, dest)
            return dest
        log.info("[%s] downloading %s → %s", self.name, self.url, dest)
        headers = {"User-Agent": "pocket-nutrition-data/1.0 (nutrition research; +https://pocketnutrition.org)"}
        with requests.get(self.url, stream=True, timeout=600, headers=headers) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            downloaded = 0
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
                    downloaded += len(chunk)
            mb = downloaded / 1e6
            log.info("[%s] saved %.1f MB to %s", self.name, mb, dest)
        return dest

    @abstractmethod
    def load(self, path: Path) -> None:
        """Parse the downloaded file and upsert rows into PostgreSQL."""
