"""Run from project root: python -m pytest -q"""
import os, tempfile, importlib, sys
from datetime import date, timedelta
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope='module')
def clients():
    with tempfile.TemporaryDirectory() as work:
        os.environ['DB_PATH']=str(Path(work)/'test.db')
        os.environ['DEMO_MODE']='1'
        os.environ['SECRET_KEY']='test-not-production-key'
        os.environ['RADIUS_BRIDGE_SECRET']='test-secret-2026'
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        if 'app' in sys.modules:del sys.modules['app']
        mod=importlib.import_module('app')
        with TestClient(mod.app) as guest, TestClient(mod.app) as member, TestClient(mod.app) as admin:
            assert member.post('/api/login',json={'phone':'09120000001','password':'Demo12345!'}).status_code==200
            assert admin.post('/api/login',json={'phone':'09120000000','password':'Demo12345!'}).status_code==200
            yield guest, member, admin

def test_portal_and_access_controls(clients):
    guest, member, admin=clients
    assert guest.get('/').status_code==200
    assert guest.get('/static/app.css').status_code==200
    assert guest.get('/api/members').status_code==401
    assert member.get('/api/members').status_code==200
    assert member.get('/api/admin/summary').status_code==403
    assert admin.get('/api/admin/summary').status_code==200

def test_password_and_signup_approval(clients):
    guest, member, admin=clients
    assert guest.post('/api/login',json={'phone':'09120000001','password':'wrong'}).status_code==401
    info={'name':'عضو تستی','phone':'09129999999','password':'StrongTestingPassword!'}
    assert guest.post('/api/signup',json=info).status_code==200
    assert guest.post('/api/signup',json=info).status_code==409
    with TestClient(admin.app) as pending:
        assert pending.post('/api/login',json={'phone':info['phone'],'password':info['password']}).status_code==200
        assert pending.get('/api/members').status_code==403
        u=next(x for x in admin.get('/api/admin/summary').json()['users'] if x['phone']==info['phone'])
        assert admin.post(f"/api/admin/users/{u['id']}/status",json={'status':'approved'}).status_code==200
        assert pending.get('/api/members').status_code==401  # approval invalidates prior sessions
        assert pending.post('/api/login',json={'phone':info['phone'],'password':info['password']}).status_code==200
        assert pending.get('/api/members').status_code==200
        assert admin.post(f"/api/admin/users/{u['id']}/status",json={'status':'suspended'}).status_code==200
        assert pending.get('/api/members').status_code==401

def test_messages_dm_privacy(clients):
    guest, member, admin=clients
    res=member.post('/api/messages',json={'channel_id':1,'body':'درود از تست رابط'});
    assert res.status_code==200
    messages=member.get('/api/messages?channel_id=1').json()['messages']
    assert any('درود از تست' in m['body'] for m in messages)
    other=next(x for x in member.get('/api/members').json()['members'] if x['id']!=member.get('/api/me').json()['user']['id'])
    assert member.post('/api/messages',json={'peer_id':other['id'],'body':'پیام شخصی'}).status_code==200
    assert any(x['body']=='پیام شخصی' for x in member.get(f"/api/messages?peer_id={other['id']}").json()['messages'])
    assert member.post('/api/messages',json={'body':'بدون گیرنده'}).status_code==400
    assert guest.get('/api/messages?channel_id=1').status_code==401

def test_booking_conflicts_and_rsvp(clients):
    guest, member, admin=clients
    day=(date.today()+timedelta(days=14)).isoformat()
    payload={'room_id':1,'date':day,'start_hour':12,'end_hour':14}
    res=member.post('/api/bookings',json=payload)
    assert res.status_code==200
    bid=res.json()['id']
    assert member.post('/api/bookings',json={**payload,'start_hour':13,'end_hour':15}).status_code==409
    assert member.post(f'/api/bookings/{bid}/cancel',json={}).status_code==200
    assert member.post('/api/bookings',json=payload).status_code==200
    r=member.post('/api/events/1/rsvp',json={})
    assert r.status_code==200
    assert r.json()['joined'] is True
    assert member.post('/api/events/1/rsvp',json={}).json()['joined'] is False

def test_support_projects_network_radius(clients):
    guest, member, admin=clients
    assert member.post('/api/projects',json={'title':'پروژه آزمایشی','description':'توضیحات کاربردی پروژه','tags':'طراحی'}).status_code==200
    assert member.post('/api/tickets',json={'category':'اینترنت','title':'بررسی دسترسی','description':'درخواست بررسی تست اتصال'}).status_code==200
    assert admin.get('/api/admin/summary').json()['stats']['tickets']>=1
    assert member.post('/api/integrations/radius/check',json={'username':'x','password':'x'}).status_code==403
    creds=member.post('/api/network/credentials',json={})
    assert creds.status_code==200
    data=creds.json()
    headers={'X-Radius-Secret':'test-secret-2026'}
    good=guest.post('/api/integrations/radius/check',headers=headers,json={'username':data['username'],'password':data['password']})
    assert good.status_code==200 and good.json()['allowed'] is True
    bad=guest.post('/api/integrations/radius/check',headers=headers,json={'username':data['username'],'password':'bad'})
    assert bad.status_code==200 and bad.json()['allowed'] is False
    assert member.post('/api/network/credentials',json={}).status_code==200
    assert guest.post('/api/integrations/radius/check',headers=headers,json={'username':data['username'],'password':data['password']}).json()['allowed'] is False

def test_admin_content_and_internet_management(clients):
    guest, member, admin=clients
    assert member.post('/api/admin/rooms',json={'name':'اتاق جدید','capacity':4,'description':'جزئیات فضای جدید'}).status_code==403
    r=admin.post('/api/admin/rooms',json={'name':'اتاق جدید','capacity':4,'description':'جزئیات فضای جدید'})
    assert r.status_code==200
    r=admin.post('/api/admin/events',json={'title':'جلسه خلاقیت','type':'کارگاه','starts_at':'2027-01-19T13:00','capacity':20,'description':'کارگاه خلاقیت گروهی'})
    assert r.status_code==200
    r=admin.post('/api/admin/announcements',json={'title':'اطلاعیه جدید','body':'متن اطلاعیه آزمایشی'})
    assert r.status_code==200
    assert any(x['title']=='اطلاعیه جدید' for x in member.get('/api/overview').json()['announcements'])
    uid=member.get('/api/me').json()['user']['id']
    r=admin.post(f'/api/admin/users/{uid}/internet',json={'allowed':False})
    assert r.status_code==200
    assert member.post('/api/network/credentials',json={}).status_code==403
    assert admin.post(f'/api/admin/users/{uid}/internet',json={'allowed':True}).status_code==200
