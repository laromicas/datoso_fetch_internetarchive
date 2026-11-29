"""Fetch and download DAT files."""

import logging
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from dateutil import tz
from datoso.configuration import config
from datoso.configuration.folder_helper import Folders
from datoso.errors import SeedFetchError
from datoso.helpers.download import DownloadProgress, downloader
from datoso.helpers.file_utils import move_path, remove_empty_folders
from datoso.helpers.request_utils import url_join

from datoso_plugin_internetarchive.ia import Archive, InternetArchive

logger = logging.getLogger(__name__)

MAIN_URL = 'http://archive.org'


def get_archive_item(url: str) -> str:
    """Get the archive item from the URL."""
    return url.split('/')[-1]

def failure_message(file: str, exc: Exception) -> str:
    """One line for a file that failed to download, with the fix for a 403."""
    if '403' in str(exc):
        return f'{file}: access denied (403); run "ia configure" to set up your Internet Archive credentials'
    return f'{file}: {exc}'


def list_dats(ia: InternetArchive, archive: Archive) -> list[dict]:
    """Return the item's files in the DAT folder; raise SeedFetchError if archive.org can't be reached."""
    try:
        return list(ia.files_from_folder(archive.dat_folder))
    except OSError as exc:
        msg = f'Could not list the files of archive.org item {archive.item}: {exc}'
        raise SeedFetchError(msg) from exc


def zip_backup(folder_helper: Folders, prefix: str) -> None:
    """Zip the downloaded DATs into backup/<prefix>-<date>.zip."""
    logger.info('Zipping files for backup')
    backup_daily_name = f'{prefix}-{datetime.now(tz.tzlocal()).strftime("%Y-%m-%d")}.zip'
    with zipfile.ZipFile(folder_helper.backup / backup_daily_name, 'w') as zip_ref:
        for root, _, files in os.walk(folder_helper.dats):
            for file in files:
                zip_ref.write(Path(root) / file, arcname=Path(root).relative_to(folder_helper.dats) / file,
                              compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def download_dats(  # noqa: PLR0913
    ia: InternetArchive, archive: Archive, folder_helper: Folders, prefix: str, *,
    backup: bool = True, backup_to_zip: bool = True,
) -> None:
    """Download DAT files from Archive.org; failed files are listed in one SeedFetchError after the others finish."""
    use_ia = config.getboolean('INTERNET_ARCHIVE', 'IADownloadUtility', fallback=True)

    def download_dat(ia: InternetArchive, download_path: str) -> Path:
        if use_ia:
            ia.download_file(download_path, folder_helper.dats, progress)
            return folder_helper.dats / download_path
        href = url_join(ia.get_download_path(), download_path)
        local_filename = folder_helper.dats / Path(href).name
        downloader(url=href.replace(' ', '%20'), destination=local_filename, progress=progress)
        return local_filename

    def fetch_dat(ia: InternetArchive, download_path: str) -> None:
        try:
            local_filename = download_dat(ia, download_path)
            with zipfile.ZipFile(local_filename, 'r') as zip_ref:
                zip_ref.extractall(folder_helper.dats)
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(failure_message(download_path, exc))
            return
        if not use_ia:
            local_filename.unlink()
        elif backup:
            move_path(local_filename, folder_helper.backup / local_filename.name)

    logger.info('Downloading new dats')
    dats = list_dats(ia, archive)
    total_dats = len(dats)
    failures: list[str] = []

    workers = int(config.get('DOWNLOAD', 'Workers', fallback=10))
    with DownloadProgress(total=total_dats, description=f'{total_dats} DAT file(s)') as progress, \
            ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(fetch_dat, ia, file['name']) for file in dats
        ]
        for future in futures:
            future.result()
    remove_empty_folders(folder_helper.dats)
    if failures:
        msg = f'{len(failures)} of {total_dats} DAT file(s) failed to download:\n  ' + '\n  '.join(sorted(failures))
        raise SeedFetchError(msg)
    if backup_to_zip:
        zip_backup(folder_helper, prefix)

def fetch_helper(archive: Archive, folder_helper: Folders, prefix: str, extras: Any=None, *, backup: bool=True, backup_to_zip: bool=True) -> None:  # noqa: ANN401, ARG001, PLR0913
    """Fetch and download DAT files."""
    # TODO(laromicas): Add support for extras
    logger.info('Fetching Archive.org DAT files')
    ia = InternetArchive(archive.item)
    if isinstance(extras, dict) and 'allowed_extensions' in extras:
        ia.allowed_extensions = extras['allowed_extensions']
    if isinstance(extras, dict) and 'excluded_patterns' in extras:
        ia.excluded_patterns = extras['excluded_patterns']
    if isinstance(extras, dict) and 'latest_only' in extras:
        ia.latest_only = extras['latest_only']

    download_dats(ia, archive, folder_helper, prefix, backup=backup, backup_to_zip=backup_to_zip)
