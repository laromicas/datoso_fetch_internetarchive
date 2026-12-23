"""The 2.0 library, with recorded answers."""
import json
import zipfile
from types import SimpleNamespace

import datoso_fetch_internetarchive as library
import pytest
from datoso.seed import DownloadError, NameParts, SeedDefinition, SeedFetchError, Source
from datoso.testing import run_offline

SITE = 'https://archive.org'


@pytest.fixture
def run(tmp_path):
    """Run a fetch of an item with some files: {name: status, or (status, mtime)}."""
    def run(files, **options):
        site = tmp_path / 'site'
        site.mkdir(exist_ok=True)
        answers, listed = [], []
        for number, (name, value) in enumerate(files.items()):
            status, mtime = value if isinstance(value, tuple) else (value, 1)
            with zipfile.ZipFile(site / f'{number}.zip', 'w') as archive:
                archive.writestr(f'{number}.txt', name)
            listed.append({'name': name, 'mtime': str(mtime)})
            answers.append({'url': f'{SITE}/download/item/{name.replace(" ", "%20")}', 'status': status,
                            'body': f'{number}.zip'})
        (site / 'item.json').write_text(json.dumps({'files': listed} if files else {}))
        answers.append({'url': f'{SITE}/metadata/item', 'status': 200, 'body': 'item.json'})
        (site / 'responses.json').write_text(json.dumps({'responses': answers}))
        seed = SeedDefinition('x', 'x', 'X', '1', sources=(Source('', lambda *_: NameParts()),),
                              fetch=lambda ctx: library.fetch_item(ctx, 'item', **options))
        return run_offline(seed, site, tmp_path)
    return run


def test_the_zips_of_a_folder(run):
    files = {'DATs/a b.zip': 200, 'DATs/c.zip': 200, 'other/d.zip': 200, 'e.zip': 200, 'DATs/f.txt': 200}
    done = run(files, folder='DATs', into='in')
    assert (done.fetched.result, done.downloaded) == ('ok', ['in/0.txt', 'in/1.txt'])


def test_the_newest_file_of_the_root(run):
    done = run({'a.zip': (200, 5), 'b.zip': (200, 9), 'DB Export.zip': (200, 10), 'x/c.zip': (200, 11)},
               exclude=['DB Export'], latest=True)
    assert done.downloaded == ['1.txt']


def test_a_zip_that_fails_does_not_stop_the_others(run):
    done = run({'a.zip': 404, 'b.zip': 200})
    assert (done.fetched.result, done.downloaded) == ('partial', ['1.txt'])


@pytest.mark.parametrize(('files', 'error'), [({}, 'no file to download'), ({'a.zip': 404}, '404')])
def test_nothing_downloaded_is_a_failed_fetch(run, files, error):
    done = run(files)
    assert done.fetched.result == 'failed'
    assert error in done.fetched.error


def test_an_answer_that_is_not_json():
    with pytest.raises(SeedFetchError, match='no metadata'):
        library.list_files(SimpleNamespace(read=lambda _url: b'<html>'), 'item')


def test_a_restricted_file_uses_the_account(monkeypatch, tmp_path):
    def denied(_url):
        raise DownloadError('403 Forbidden')
    ctx = SimpleNamespace(download=denied, work=tmp_path)
    state = {'write': True}

    def download(name, destdir, no_directory):
        assert no_directory
        if state['write']:
            (tmp_path / 'DATs').mkdir(exist_ok=True)
            (tmp_path / name).write_text('x')
        elif state['write'] is None:
            raise OSError('403')
    monkeypatch.setattr('internetarchive.get_item', lambda _item: SimpleNamespace(download=download))
    assert library._download(ctx, 'item', 'DATs/a.zip') == tmp_path / 'a.zip'
    (tmp_path / 'a.zip').unlink()
    for state['write'] in (False, None):
        with pytest.raises(DownloadError, match='ia configure'):
            library._download(ctx, 'item', 'DATs/a.zip')
