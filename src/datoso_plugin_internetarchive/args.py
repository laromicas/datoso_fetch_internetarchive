"""Argument parser for the Internet Archive plugin."""
from datoso.commands.options import SeedOption
from datoso.configuration import config

OPTIONS = [
    SeedOption('--use-ia/--use-internal', kind=bool, config='IADownloadUtility', section='INTERNET_ARCHIVE',
               help='Use the Internet Archive downloader (default) or the internal one.'),
]


def init_config() -> None:
    """Initialize the configuration."""
    default_values = {
        'IADownloadUtility': True,
    }
    if not config.has_section('INTERNET_ARCHIVE'):
        config['INTERNET_ARCHIVE'] = default_values

    for key, value in default_values.items():
        if not config.has_option('INTERNET_ARCHIVE', key):
            config.set('INTERNET_ARCHIVE', key, str(value))
