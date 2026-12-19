from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_integrated_ui():
    assert '/source' in client.get('/').text
    assert 'add-to-cart' in client.get('/source').text
    assert set(client.get('/api/agents').json()) == {'usa', 'uk', 'china', 'parts'}


def test_draft():
    data = {'region': 'all', 'parts': [{'oem': 'ABC123', 'qty': 1}], 'commission_rate': 0}
    r = client.post('/api/parts/add-to-cart', json=data).json()
    assert r['status'] == 'draft' and r['summary']['commission'] == 0
    assert set(r['items'][0]['search']) == {'uk', 'china', 'usa'}
    assert r['addedCount'] == 0 and r['cost'] is None
    data['region'] = 'unsupported'
    assert client.post('/api/parts/add-to-cart', json=data).status_code == 400
