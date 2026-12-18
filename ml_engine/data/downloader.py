"""Resumable, checksum-verified HTTPS downloader (Python standard library only).

Designed for public research datasets that publish a SHA-256 digest for every
file (for example PhysioNet's ``SHA256SUMS.txt``). The module deliberately has
no third-party dependencies so that dataset acquisition can run before, and
independently of, the project virtual environment.

Integrity guarantees
--------------------
* Data is streamed into ``<file>.part`` and only moved into place (atomically,
  via :func:`os.replace`) after its SHA-256 digest matches the published value.
  An interrupted run therefore never leaves a file that looks complete but is
  corrupt.
* Existing files are re-hashed before being skipped, so re-running the
  downloader is always safe and doubles as a verification pass.
* Partial ``.part`` files are resumed with HTTP ``Range`` requests.
* Only HTTPS is used and redirects are followed only to an explicit host
  allow-list.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import os
import random
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import quote, urlsplit

CHUNK_SIZE = 1 << 16
RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
REDIRECT_STATUS = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS = 3

_HEX_DIGITS = frozenset("0123456789abcdef")


class DownloadError(RuntimeError):
    """A transient download failure that may succeed on retry."""


class PermanentDownloadError(DownloadError):
    """A failure that will not succeed on retry (e.g. HTTP 404)."""


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative_path(relative: str) -> PurePosixPath:
    """Validate a server-supplied relative path so it cannot escape the target directory."""
    path = PurePosixPath(relative)
    if not relative or path.is_absolute() or ".." in path.parts or "\\" in relative:
        raise ValueError(f"Unsafe relative path: {relative!r}")
    return path


def parse_sha256sums(text: str) -> Dict[str, str]:
    """Parse ``sha256sum``-style output (``<hex digest> <relative path>`` per line)."""
    checksums: Dict[str, str] = {}
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Malformed checksum line {line_number}: {raw_line!r}")
        digest, relative = parts[0].lower(), parts[1].lstrip("*")
        if len(digest) != 64 or not set(digest) <= _HEX_DIGITS:
            raise ValueError(f"Invalid SHA-256 digest on line {line_number}: {parts[0]!r}")
        safe_relative_path(relative)
        checksums[relative] = digest
    return checksums


@dataclass
class FileResult:
    relative_path: str
    status: str  # "verified-existing" | "downloaded" | "failed" | "cancelled"
    bytes_downloaded: int = 0
    attempts: int = 0
    error: Optional[str] = None


@dataclass
class ProgressSnapshot:
    completed: int
    total: int
    downloaded: int
    verified_existing: int
    failed: int
    bytes_downloaded: int
    elapsed_seconds: float


class ResumableDownloader:
    """Download files relative to ``base_url`` into ``dest_dir`` with verification."""

    def __init__(
        self,
        base_url: str,
        dest_dir: Path,
        *,
        user_agent: str,
        allowed_hosts: Sequence[str],
        timeout: float = 60.0,
        max_attempts: int = 6,
        backoff_base: float = 1.8,
    ) -> None:
        split = urlsplit(base_url)
        if split.scheme != "https":
            raise ValueError("Only HTTPS sources are supported")
        self._allowed_hosts = frozenset(host.lower() for host in allowed_hosts)
        if split.netloc.lower() not in self._allowed_hosts:
            raise ValueError(f"Host {split.netloc!r} is not in the allow-list")
        self.base_url = base_url if base_url.endswith("/") else base_url + "/"
        self.dest_dir = Path(dest_dir)
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.backoff_base = backoff_base
        self._ssl_context = ssl.create_default_context()
        self._local = threading.local()
        self._stop_event = threading.Event()

    # ------------------------------------------------------------------ HTTP
    def _connection(self, host: str) -> http.client.HTTPSConnection:
        pool = getattr(self._local, "connections", None)
        if pool is None:
            pool = {}
            self._local.connections = pool
        connection = pool.get(host)
        if connection is None:
            connection = http.client.HTTPSConnection(host, timeout=self.timeout, context=self._ssl_context)
            pool[host] = connection
        return connection

    def _reset_connection(self, host: Optional[str] = None) -> None:
        pool = getattr(self._local, "connections", None) or {}
        hosts = [host] if host else list(pool)
        for name in hosts:
            connection = pool.pop(name, None)
            if connection is not None:
                with contextlib.suppress(OSError):  # closing a broken socket must never raise
                    connection.close()

    def _open(self, url: str, headers: Dict[str, str]) -> Tuple[http.client.HTTPResponse, str]:
        """Issue a GET, following allow-listed HTTPS redirects. Returns (response, host)."""
        for _ in range(MAX_REDIRECTS + 1):
            split = urlsplit(url)
            host = split.netloc.lower()
            if split.scheme != "https" or host not in self._allowed_hosts:
                raise PermanentDownloadError(f"Refusing to follow redirect to non-allow-listed URL: {url}")
            path = split.path + (f"?{split.query}" if split.query else "")
            connection = self._connection(host)
            try:
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
            except (OSError, http.client.HTTPException):
                self._reset_connection(host)
                raise
            if response.status in REDIRECT_STATUS:
                location = response.getheader("Location")
                response.read()
                if not location:
                    raise PermanentDownloadError(f"Redirect without Location header from {url}")
                url = location
                continue
            return response, host
        raise PermanentDownloadError(f"Too many redirects for {url}")

    def resolve_redirect(self, relative: str) -> str:
        """Return the final URL that ``relative`` redirects to (without downloading the body)."""
        url = self.base_url + quote(str(safe_relative_path(relative)))
        split = urlsplit(url)
        connection = self._connection(split.netloc.lower())
        connection.request("HEAD", split.path, headers={"User-Agent": self.user_agent})
        response = connection.getresponse()
        response.read()
        if response.status in REDIRECT_STATUS and response.getheader("Location"):
            return response.getheader("Location")
        return url

    # ------------------------------------------------------------- download
    def _download_to_part(self, relative: PurePosixPath, part: Path) -> int:
        offset = part.stat().st_size if part.exists() else 0
        headers = {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "identity",
            "Connection": "keep-alive",
        }
        if offset:
            headers["Range"] = f"bytes={offset}-"
        url = self.base_url + quote(str(relative))
        response, host = self._open(url, headers)
        status = response.status

        if status == 416:  # Range not satisfiable: the .part is probably complete.
            response.read()
            return 0
        if status in RETRYABLE_STATUS:
            response.read()
            raise DownloadError(f"HTTP {status} (retryable)")
        if status not in (200, 206):
            response.read()
            raise PermanentDownloadError(f"HTTP {status} for {url}")

        append = status == 206 and offset > 0
        if append:
            content_range = response.getheader("Content-Range", "")
            if not content_range.startswith(f"bytes {offset}-"):
                response.read()
                part.unlink()
                raise DownloadError(f"Unexpected Content-Range {content_range!r}; restarting file")

        written = 0
        with part.open("ab" if append else "wb") as handle:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                handle.write(chunk)
                written += len(chunk)

        declared = response.getheader("Content-Length")
        if declared is not None and int(declared) != written:
            self._reset_connection(host)
            raise DownloadError(f"Truncated response ({written} of {declared} bytes)")
        if (response.getheader("Connection") or "").lower() == "close":
            self._reset_connection(host)
        return written

    def fetch(self, relative: str, expected_sha256: Optional[str]) -> FileResult:
        rel_path = safe_relative_path(relative)
        target = self.dest_dir.joinpath(*rel_path.parts)

        if target.exists():
            if expected_sha256 is None or sha256_of_file(target) == expected_sha256:
                return FileResult(relative, "verified-existing")
            target.unlink()  # Corrupt or outdated copy: download it again.

        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        last_error: Optional[str] = None
        total_written = 0
        attempt = 0
        for attempt in range(1, self.max_attempts + 1):
            if self._stop_event.is_set():
                return FileResult(relative, "cancelled", total_written, attempt - 1, last_error)
            try:
                total_written += self._download_to_part(rel_path, part)
                if expected_sha256 is not None:
                    actual = sha256_of_file(part)
                    if actual != expected_sha256:
                        part.unlink()
                        raise DownloadError(f"SHA-256 mismatch (expected {expected_sha256}, got {actual})")
                os.replace(part, target)
                return FileResult(relative, "downloaded", total_written, attempt)
            except PermanentDownloadError as exc:
                last_error = str(exc)
                break
            except (OSError, http.client.HTTPException, ssl.SSLError, DownloadError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                self._reset_connection()
                delay = min(60.0, self.backoff_base**attempt) + random.uniform(0.0, 0.5)  # noqa: S311 - retry jitter
                self._stop_event.wait(delay)
        return FileResult(relative, "failed", total_written, attempt, last_error)

    def fetch_many(
        self,
        items: Iterable[Tuple[str, Optional[str]]],
        *,
        workers: int = 8,
        progress: Optional[Callable[[ProgressSnapshot], None]] = None,
        progress_every: int = 500,
    ) -> List[FileResult]:
        work = list(items)
        results: List[FileResult] = []
        counts = {"downloaded": 0, "verified-existing": 0, "failed": 0, "cancelled": 0}
        bytes_total = 0
        started = time.monotonic()
        pool = ThreadPoolExecutor(max_workers=max(1, workers))
        futures = [pool.submit(self.fetch, rel, digest) for rel, digest in work]
        try:
            for index, future in enumerate(as_completed(futures), start=1):
                result = future.result()
                results.append(result)
                counts[result.status] = counts.get(result.status, 0) + 1
                bytes_total += result.bytes_downloaded
                if progress and (index % progress_every == 0 or index == len(work)):
                    progress(
                        ProgressSnapshot(
                            completed=index,
                            total=len(work),
                            downloaded=counts["downloaded"],
                            verified_existing=counts["verified-existing"],
                            failed=counts["failed"],
                            bytes_downloaded=bytes_total,
                            elapsed_seconds=time.monotonic() - started,
                        )
                    )
        except KeyboardInterrupt:
            self._stop_event.set()
            for future in futures:
                future.cancel()
            raise
        finally:
            pool.shutdown(wait=True)
        return results
