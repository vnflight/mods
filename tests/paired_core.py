"""Resolve the explicit core used by adapter contracts."""
import os
from pathlib import Path

import pytest


def core_root():
    value = os.environ.get('VNFLIGHT_CORE_TEST_ROOT')
    if not value and os.environ.get('VNFLIGHT_GATE') != '1':
        pytest.skip('Set VNFLIGHT_CORE_TEST_ROOT for paired core contracts', allow_module_level=True)
    root = Path(value).resolve() if value else None
    if root is None or not (root/'vnflight.rpy').is_file() or not (root/'src/vnflight').is_dir():
        raise pytest.UsageError('Paired contracts require an explicit valid VNFLIGHT_CORE_TEST_ROOT')
    return str(root)
