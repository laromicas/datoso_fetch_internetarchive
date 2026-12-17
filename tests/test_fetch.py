"""Failed downloads reach core as one SeedFetchError, after the other files finish (no network: ia is faked)."""
import io
import zipfile
from types import SimpleNamespace

import pytest
from datoso.configuration import config
from datoso.errors import SeedFetchError

from datoso_plugin_internetarchive import fetch


def zip_bytes(name: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as zip_ref:
        zip_ref.writestr(name, '<datafile/>')
    return buffer.getvalue()


class FakeIA:
    """files_from_folder / download_file of InternetArchive; ``fail`` maps a file to the error it raises."""

    def __init__(self, files: list[str], fail: dict | None = None) -> None:
        self.files = files
        self.fail = fail or {}

    def files_from_folder(self, folder: str) -> list[dict]:
        return [{'name': name} for name in self.files]

    def download_file(self, file: str, destdir, progress=None) -> None:
        if file in self.fail:
            raise self.fail[file]
        (destdir / file).write_bytes(zip_bytes(file.replace('.zip', '.dat')))

    def get_download_path(self) -> str:
        return 'https://archive.org/download/item'


@pytest.fixture
def folders(tmp_path):
    folder = SimpleNamespace(dats=tmp_path / 'dats', backup=tmp_path / 'backup')
    folder.dats.mkdir()
    folder.backup.mkdir()
    return folder


@pytest.fixture(autouse=True)
def ia_downloader(monkeypatch):
    if not config.has_section('INTERNET_ARCHIVE'):
        config.add_section('INTERNET_ARCHIVE')
    monkeypatch.setitem(config['INTERNET_ARCHIVE'], 'IADownloadUtility', 'True')


ARCHIVE = SimpleNamespace(item='some-item', dat_folder='')


def test_all_files_downloaded(folders):
    fetch.download_dats(FakeIA(['a.zip', 'b.zip']), ARCHIVE, folders, 'test')
    assert sorted(path.name for path in folders.dats.iterdir()) == ['a.dat', 'b.dat']
    assert (folders.backup / 'a.zip').exists()
    assert len(list(folders.backup.glob('test-*.zip'))) == 1


def test_failed_files_are_listed_after_the_others_finish(folders):
    ia = FakeIA(['a.zip', 'b.zip', 'c.zip'], fail={
        'a.zip': OSError('HTTP 403 Forbidden'),
        'c.zip': ConnectionError('connection reset'),
    })
    with pytest.raises(SeedFetchError) as error:
        fetch.download_dats(ia, ARCHIVE, folders, 'test')
    message = str(error.value)
    assert message.startswith('2 of 3 DAT file(s) failed to download:')
    assert 'a.zip: access denied (403); run "ia configure"' in message
    assert 'c.zip: connection reset' in message
    assert [path.name for path in folders.dats.iterdir()] == ['b.dat']  # the good file is kept
    assert not list(folders.backup.glob('test-*.zip'))  # no backup zip of a partial fetch


def test_a_corrupt_zip_is_a_failed_file(folders, monkeypatch):
    ia = FakeIA(['bad.zip'])
    monkeypatch.setattr(ia, 'download_file', lambda file, destdir, progress=None: (destdir / file).write_text('html'))
    with pytest.raises(SeedFetchError, match='bad.zip: File is not a zip file'):
        fetch.download_dats(ia, ARCHIVE, folders, 'test')


def test_internal_downloader_failures_too(folders, monkeypatch):
    monkeypatch.setitem(config['INTERNET_ARCHIVE'], 'IADownloadUtility', 'False')

    def fake_downloader(url, destination, progress=None):
        if 'b.zip' in url:
            raise OSError('HTTP Error 404: Not Found')
        destination.write_bytes(zip_bytes('a.dat'))
    monkeypatch.setattr(fetch, 'downloader', fake_downloader)
    with pytest.raises(SeedFetchError, match=r'1 of 2 (?s:.)*b.zip: HTTP Error 404'):
        fetch.download_dats(FakeIA(['a.zip', 'b.zip']), ARCHIVE, folders, 'test')
    assert [path.name for path in folders.dats.iterdir()] == ['a.dat']  # its zip was removed


def test_unreachable_item_is_a_fetch_error(folders):
    ia = FakeIA([])
    def offline(folder):
        raise ConnectionError('Name or service not known')
    ia.files_from_folder = offline
    with pytest.raises(SeedFetchError, match='Could not list the files of archive.org item some-item'):
        fetch.download_dats(ia, ARCHIVE, folders, 'test')
