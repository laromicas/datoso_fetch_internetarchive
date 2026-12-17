"""Internet Archive plugin flags (datoso 2.0 args contract)."""

import pytest
from datoso.configuration import config
from datoso_plugin_internetarchive.args import OPTIONS, init_config


@pytest.mark.parametrize(('value', 'expected'), [(True, 'True'), (False, 'False')])
def test_use_ia_flag_sets_ia_download_utility(value, expected):
    init_config()
    (option,) = OPTIONS
    assert option.opts == ['--use-ia', '--use-internal']
    option.store('internetarchive', value)
    assert config['INTERNET_ARCHIVE']['IADownloadUtility'] == expected
