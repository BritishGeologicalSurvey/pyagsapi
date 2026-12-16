"""Unit tests for app.routes.utils.extract_zip_member (issue #16)."""
import io
import zipfile

import pytest

from app.routes.utils import extract_zip_member


def _archive(*names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name in names:
            archive.writestr(name, b'' if name.endswith('/') else b'data')
    return zipfile.ZipFile(buffer)


@pytest.mark.parametrize('name', [
    'plain.ags',
    'nested/dir/file.ags',
    '/etc/passwd',
    '../../../../outside.ags',
    'nested/../../escape.ags',
])
def test_extracted_path_is_inside_directory(tmp_path, name):
    archive = _archive(name)

    path = extract_zip_member(archive, name, tmp_path)

    assert tmp_path.resolve() in path.resolve().parents
    assert path.read_bytes() == b'data'


def test_directory_entry_returns_none(tmp_path):
    archive = _archive('folder/')

    assert extract_zip_member(archive, 'folder/', tmp_path) is None
