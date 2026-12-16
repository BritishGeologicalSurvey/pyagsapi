"""
Regression tests for issue #16: ZIP entry names used as paths when reading.

``ZipFile.extract()`` sanitises the entry name before writing, but the
handlers used to read ``tmp_dir / name`` built from the raw name.  An entry
named with an absolute path or ``../`` then made the server validate or
convert one of its own files instead of the uploaded one, and report its
size.  Each test uploads a ZIP whose entry name points at a "server" file
outside the temp dir, and checks that the response describes the uploaded
bytes, never the server file.
"""
import io
import zipfile

import pandas as pd
import pytest
from requests_toolbelt.multipart.encoder import MultipartEncoder

from test.fixtures import API_VERSION, TEST_FILE_DIR

UPLOADED = (TEST_FILE_DIR / 'example_ags.ags').read_bytes()
UPLOADED_PROJECT = 'ACME Gas Works Redevelopment'
SERVER_MARKER = 'SERVER-FILE-MARKER'


@pytest.fixture
def server_file(tmp_path):
    """An AGS file outside the request's temp dir, standing in for server data."""
    path = tmp_path / 'server' / 'secret.ags'
    path.parent.mkdir()
    path.write_bytes(UPLOADED.replace(UPLOADED_PROJECT.encode(), SERVER_MARKER.encode()))
    return path


def _entry_names(target):
    return {
        'absolute': str(target),
        'relative': '../' * 20 + str(target).lstrip('/'),
    }


def _zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def _post(client, endpoint, zip_bytes, extra=()):
    fields = [('files', ('upload.zip', zip_bytes, 'application/zip'))] + list(extra)
    mp_encoder = MultipartEncoder(fields=fields)
    return client.post(
        f'{API_VERSION}/{endpoint}/',
        headers={'Content-Type': mp_encoder.content_type},
        data=mp_encoder.to_string(),
    )


VALIDATE_FIELDS = [('checkers', 'ags'), ('checkers', 'bgs'), ('return_geometry', 'true')]


@pytest.mark.parametrize('kind', ['absolute', 'relative'])
def test_validate_reads_uploaded_entry_not_server_file(client, server_file, kind):
    name = _entry_names(server_file)[kind]

    response = _post(client, 'validate', _zip([(name, UPLOADED)]), VALIDATE_FIELDS)

    assert response.status_code == 200
    assert SERVER_MARKER not in response.text
    result = response.json()['data'][0]
    assert result['filesize'] == len(UPLOADED)
    assert UPLOADED_PROJECT in result['additional_metadata']['bgs_projects']
    assert result['geojson']['features'][0]['properties']['PROJ_NAME'] == UPLOADED_PROJECT


@pytest.mark.parametrize('kind', ['absolute', 'relative'])
def test_convert_reads_uploaded_entry_not_server_file(client, server_file, kind):
    name = _entry_names(server_file)[kind]

    response = _post(client, 'convert', _zip([(name, UPLOADED)]))

    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as results:
        converted = [n for n in results.namelist() if n.endswith('.xlsx')]
        assert converted == ['secret.xlsx']
        proj = pd.read_excel(io.BytesIO(results.read(converted[0])), sheet_name='PROJ')
    values = proj.astype(str).to_numpy().ravel().tolist()
    assert UPLOADED_PROJECT in values
    assert SERVER_MARKER not in values


def test_validate_does_not_report_size_of_server_file(client, tmp_path):
    big_file = tmp_path / 'big.ags'
    big_file.write_bytes(b'x' * 5000)
    entry_data = b'tiny'

    response = _post(client, 'validate', _zip([(str(big_file), entry_data)]), VALIDATE_FIELDS)

    assert response.status_code == 200
    assert response.json()['data'][0]['filesize'] == len(entry_data)


def test_validate_missing_server_path_is_not_an_error(client, tmp_path):
    # Previously a 500 (FileNotFoundError in extract_geojson) for a non-existent
    # path, which also revealed whether a path exists.
    missing = tmp_path / 'does' / 'not' / 'exist.ags'

    response = _post(client, 'validate', _zip([(str(missing), UPLOADED)]), VALIDATE_FIELDS)

    assert response.status_code == 200
    assert response.json()['data'][0]['filesize'] == len(UPLOADED)


def test_directory_entries_are_skipped(client):
    archive = _zip([('folder/', b''), ('folder/example_ags.ags', UPLOADED)])

    response = _post(client, 'validate', archive, VALIDATE_FIELDS)

    assert response.status_code == 200
    data = response.json()['data']
    assert [d['filename'] for d in data] == ['example_ags.ags']


def test_geojson_error_does_not_disclose_server_path(client):
    not_ags = b'just some text\n'

    response = _post(client, 'validate', _zip([('notes.ags', not_ags)]), VALIDATE_FIELDS)

    assert response.status_code == 200
    error = response.json()['data'][0]['geojson_error']
    assert error.endswith('notes.ags')
    assert '/' not in error
