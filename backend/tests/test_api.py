import os, tempfile, unittest
from fastapi.testclient import TestClient

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.NamedTemporaryFile(suffix='.db',delete=False);cls.tmp.close()
        os.environ['DATABASE_URL']='sqlite:///'+cls.tmp.name
        from app import main
        cls.main=main;main.Base.metadata.create_all(main.engine)
        main.seed()
        cls.client=TestClient(main.app)
    @classmethod
    def tearDownClass(cls):
        cls.client.close();cls.main.engine.dispose();os.unlink(cls.tmp.name)
    def test_public_discovery_exposes_only_published_events(self):
        self.assertEqual(self.client.get('/api/events').status_code,200)
        self.assertEqual(len(self.client.get('/api/clubs').json()),18)
        self.assertTrue(any(c['name']=='Software Development Club (SDC)' for c in self.client.get('/api/clubs').json()))
        self.assertIn('CampusConnect Demo Meetup',[e['title'] for e in self.client.get('/api/events').json()])
    def test_login_and_admin_analytics(self):
        response=self.client.post('/api/auth/token',data={'username':'admin@campusconnect.demo','password':'CampusDemo2026!'})
        self.assertEqual(response.status_code,200)
        headers={'Authorization':'Bearer '+response.json()['access_token']}
        self.assertEqual(self.client.get('/api/analytics',headers=headers).json()['clubs'],18)
    def test_analytics_denies_anonymous_access(self):
        self.assertEqual(self.client.get('/api/analytics').status_code,401)
    def test_registration_requires_authenticated_user(self):
        self.assertEqual(self.client.post('/api/events/1/register').status_code,401)
    def test_event_approval_registration_attendance_certificate_flow(self):
        login=self.client.post('/api/auth/token',data={'username':'admin@campusconnect.demo','password':'CampusDemo2026!'}).json()
        headers={'Authorization':'Bearer '+login['access_token']}
        event=self.client.post('/api/events',headers=headers,json={'club_id':1,'title':'Demo meetup','description':'A sample event','venue':'Demo hall','starts_at':'2026-12-01T10:00:00','capacity':1})
        self.assertEqual(event.status_code,200); eid=event.json()['id']
        self.assertEqual(self.client.post(f'/api/events/{eid}/decision',headers=headers,json={'status':'approved'}).json()['status'],'approved')
        self.assertEqual(self.client.post(f'/api/events/{eid}/decision',headers=headers,json={'status':'published'}).json()['status'],'published')
        registration=self.client.post(f'/api/events/{eid}/register',headers=headers)
        self.assertEqual(registration.status_code,200)
        self.assertEqual(self.client.post(f'/api/events/{eid}/register',headers=headers).status_code,409)
        with self.main.SessionLocal() as s: qr_token=s.get(self.main.Registration,registration.json()['registration_id']).token
        self.assertEqual(self.client.post(f'/api/events/{eid}/attendance',headers=headers,json={'token':qr_token}).status_code,200)
        certificate=self.client.post(f'/api/events/{eid}/certificates',headers=headers,json={'user_id':1})
        self.assertEqual(certificate.status_code,200); self.assertTrue(certificate.json()['code'].startswith('CC-'))

if __name__=='__main__': unittest.main()
