"""Tests for the HTML landing page served at the root path."""
from test.fixtures import API_VERSION


def test_landing_page_renders(client):
    response = client.get('/')

    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    # Template variables are rendered into the page
    assert f'action="{API_VERSION}/validate/"' in response.text
    assert f'action="{API_VERSION}/convert/"' in response.text
    assert '{{' not in response.text


def test_docs_and_redoc_render(client):
    for path in ('/docs', '/redoc'):
        response = client.get(path)

        assert response.status_code == 200, path
        assert response.headers['content-type'].startswith('text/html'), path
