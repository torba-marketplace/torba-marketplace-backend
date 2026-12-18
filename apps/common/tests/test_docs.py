def test_openapi_schema(client):
    response = client.get('/api/schema/', HTTP_ACCEPT='application/json')
    assert response.status_code == 200
    assert response.json()['info']['title'] == 'Torba Marketplace API'


def test_swagger_ui(client):
    response = client.get('/api/docs/')
    assert response.status_code == 200
    assert b'swagger' in response.content.lower()
