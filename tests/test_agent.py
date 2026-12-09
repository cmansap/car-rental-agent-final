from fastapi.testclient import TestClient
from mock_api import app, rentals, quotes, results
from pathlib import Path
import json
import pytest

@pytest.fixture(autouse=True)
def reset():
    rentals.clear(); rentals.update(json.loads((Path(__file__).parents[1]/'rentals.json').read_text()))
    quotes.clear(); results.clear()

client = TestClient(app)
headers = {'X-Customer-ID':'C101'}

def quote(rental, action, days):
    return client.post('/quotes',headers=headers,json={'rental_id':rental,'action':action,'days':days})

def test_extension():
    q = quote('R1001','extension',2).json()
    assert q['cost'] == 120
    assert rentals['R1001']['return_date'] == '2027-01-10'
    url = '/quotes/'+q['quote_id']+'/commit'
    assert client.post(url,headers=headers).status_code == 200
    assert client.post(url,headers=headers).status_code == 200
    assert rentals['R1001']['return_date'] == '2027-01-12'

def test_cancel():
    q = quote('R1002','cancellation',0).json()
    assert q['cost'] == 25
    assert client.post('/quotes/'+q['quote_id']+'/commit',headers=headers).status_code == 200
    assert rentals['R1002']['status'] == 'cancelled'

def test_failures():
    assert quote('R1001','cancellation',0).status_code == 409
    assert quote('R1001','extension',8).status_code == 422
    assert client.get('/rentals/R1003',headers=headers).status_code == 404
    assert client.get('/rentals/FAIL500',headers=headers).status_code == 500

def test_confirmation(monkeypatch):
    from agent import Agent
    from models import Quote
    import agent as module
    a = Agent(client=object())
    a.pending = Quote(quote_id='q',rental_id='R1001',action='extension',days=2,cost=120)
    monkeypatch.setattr(module,'commit_quote',lambda _: pytest.fail('Must not commit'))
    assert 'discarded' in a.respond('no')

def test_expired(monkeypatch):
    import mock_api
    monkeypatch.setattr(mock_api, 'QUOTE_EXPIRY_SECONDS', 0)
    q = quote('R1001','extension',2).json()
    url = '/quotes/'+q['quote_id']
    assert client.post(url+'/commit',headers=headers).status_code == 410
    assert client.get(url+'/status',headers=headers).json()['status'] == 'expired'

def test_stale_and_status():
    q1 = quote('R1001','extension',2).json()
    q2 = quote('R1001','extension',1).json()
    url = '/quotes/'+q1['quote_id']
    assert client.get(url+'/status',headers=headers).json()['status'] == 'pending'
    assert client.post(url+'/commit',headers=headers).status_code == 200
    assert client.get(url+'/status',headers=headers).json()['status'] == 'success'
    assert client.post('/quotes/'+q2['quote_id']+'/commit',headers=headers).status_code == 409
    assert client.get(url+'/status',headers={'X-Customer-ID':'C999'}).status_code == 404

def test_recovery(monkeypatch):
    import agent
    from models import Quote, CommitResult, TransactionStatus
    a = agent.Agent(client=object())
    a.pending = Quote(quote_id='q',rental_id='R1001',action='extension',days=2,cost=120)
    def fail(_):
        raise agent.APIError('timeout')
    monkeypatch.setattr(agent,'commit_quote',fail)
    monkeypatch.setattr(agent,'transaction_status',lambda _: TransactionStatus(status='success',result=CommitResult(status='success',rental_id='R1001',action='extension',cost=120)))
    assert 'Success' in a.respond('confirm')

def test_quote_review(monkeypatch):
    import agent
    from models import Quote
    a = agent.Agent(client=object())
    a.pending = Quote(quote_id='q',rental_id='R1001',action='extension',days=2,cost=120)
    monkeypatch.setattr(agent,'commit_quote',lambda _: pytest.fail('Must not commit'))
    assert '$120' in a.respond('quote')
    assert a.pending is not None
    assert 'discarded' in a.respond('change')
    assert 'No pending' in a.respond('confirm')

@pytest.mark.parametrize('failure', ['500','429','timeout','json'])
def test_http_client(monkeypatch, failure):
    import api_client as api
    import httpx
    calls = []
    def fake(*args, **kwargs):
        calls.append(1)
        req = httpx.Request('GET','http://localhost')
        if failure == 'timeout':
            raise httpx.ReadTimeout('timeout',request=req)
        if failure == 'json':
            return httpx.Response(200,text='bad',request=req)
        return httpx.Response(int(failure),request=req)
    monkeypatch.setattr(api.httpx,'request',fake)
    monkeypatch.setattr(api.time,'sleep',lambda _: None)
    with pytest.raises(api.APIError):
        api.get_rental('R1001')
    assert len(calls) == (1 if failure == 'json' else 3)

def test_uncertain_blocks(monkeypatch):
    import agent
    from models import Quote, TransactionStatus
    a = agent.Agent(client=object())
    a.pending = Quote(quote_id='q',rental_id='R1001',action='extension',days=2,cost=120)
    def fail(_):
        raise agent.APIError('timeout')
    monkeypatch.setattr(agent,'commit_quote',fail)
    monkeypatch.setattr(agent,'transaction_status',lambda _: TransactionStatus(status='pending'))
    assert 'Unable to verify' in a.respond('confirm')
    assert 'uncertain' in a.respond('extend again')
