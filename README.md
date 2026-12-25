# Datoso Fetch Internet Archive

A library for the seeds of [datoso](https://github.com/laromicas/datoso): it downloads the DAT packs of an
[archive.org](https://archive.org) item.

It is installed with the seeds that use it (`enhanced`, `private`, `translatedenglish`, `vpinmame`). In a seed:

```python
from datoso_fetch_internetarchive import fetch_item

def fetch(ctx):
    fetch_item(ctx, 'my-item', 'DATs')
```

## The old name

Until 2.0.0b3 this package was `datoso_plugin_internetarchive`. The seeds from 2.0.0b4 do not need it. If you remove it,
reinstall this one, because 2.0.0b3 of the old package has files with the same name:

```bash
pip uninstall datoso_plugin_internetarchive
pip install --force-reinstall --no-deps --pre datoso_fetch_internetarchive
```

datoso 1.x still uses the old package (`<2`).

## License

[MIT](LICENSE)
