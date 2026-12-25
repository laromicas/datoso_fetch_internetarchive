"""Download the DAT packs of an archive.org item in a datoso 2 fetch (O10 iii).

``fetch_item(ctx, 'my-item', 'DATs')`` in a seed's ``fetch(ctx)``. Core does the downloads, the retries and the backup.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from datoso.seed import DownloadError, SeedFetchError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from datoso.seed import FetchContext

__all__ = ['fetch_item', 'list_files']
__version__ = '2.0.0b4'

SITE = 'https://archive.org'


def list_files(  # noqa: PLR0913
    ctx: FetchContext, item: str, folder: str = '', *, extensions: Iterable[str] = ('.zip',),
    exclude: Iterable[str] = (), latest: bool = False,
) -> list[str]:
    """Return the files of an item's folder; ``exclude``: texts in the name; ``latest``: only the newest file."""
    try:
        files: list[dict[str, Any]] = json.loads(ctx.read(f'{SITE}/metadata/{quote(item)}')).get('files') or []
    except (ValueError, AttributeError) as exc:
        msg = f'archive.org gave no metadata for {item}: {exc}'
        raise SeedFetchError(msg) from exc
    start = f'{folder.strip("/")}/' if folder.strip('/') else ''
    found = [file for file in files
             if file['name'].startswith(start) and (start or '/' not in file['name'])
             and file['name'].lower().endswith(tuple(extensions)) and not any(text in file['name'] for text in exclude)]
    if not found:
        msg = f'archive.org item {item} has no file to download in {folder or "/"}'
        raise SeedFetchError(msg)
    if latest:
        found = [max(found, key=lambda file: (float(file.get('mtime') or 0), file['name']))]
    return [file['name'] for file in found]


def fetch_item(ctx: FetchContext, item: str, folder: str = '', *, into: str = '',  # noqa: PLR0913
               extensions: Iterable[str] = ('.zip',), exclude: Iterable[str] = (), latest: bool = False) -> None:
    """Download the zips of an item's folder and extract them into ``into``; one that fails does not stop the others."""
    files = list_files(ctx, item, folder, extensions=extensions, exclude=exclude, latest=latest)

    def fetch_file(name: str) -> str | None:
        try:
            ctx.extract(_download(ctx, item, name), into)
        except (DownloadError, SeedFetchError) as exc:
            return str(exc)
        return None
    with ThreadPoolExecutor(max_workers=ctx.workers) as pool:
        errors = [error for error in pool.map(fetch_file, files) if error]
    if len(errors) == len(files):
        raise SeedFetchError('; '.join(errors))
    for error in errors:
        ctx.failed(into, error, keep_new=True)


def _download(ctx: FetchContext, item: str, name: str) -> Path:
    try:
        return ctx.download(f'{SITE}/download/{quote(item)}/{quote(name)}')
    except DownloadError as exc:
        if not any(code in str(exc) for code in ('401', '403')):
            raise
        return _download_with_account(ctx.work, item, name)


def _download_with_account(work: Path, item: str, name: str) -> Path:
    """Download a restricted file with the credentials that ``ia configure`` saved."""
    from internetarchive import get_item  # noqa: PLC0415 - slow to import, and rarely needed
    target = work / Path(name).name
    try:
        get_item(item).download(name, destdir=str(work), no_directory=True)
        if (work / name).is_file():
            (work / name).replace(target)
    except OSError as exc:
        msg = f'{name}: access denied; run "ia configure" to set up your Internet Archive account ({exc})'
        raise DownloadError(msg) from exc
    if not target.is_file():
        msg = f'{name}: access denied; run "ia configure" to set up your Internet Archive account'
        raise DownloadError(msg)
    return target
