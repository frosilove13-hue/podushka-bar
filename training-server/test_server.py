from contextlib import closing
import hashlib,hmac,importlib.util,json,sqlite3,tempfile,time,unittest
from pathlib import Path
from urllib.parse import urlencode

spec=importlib.util.spec_from_file_location('training',Path(__file__).with_name('server.py'))
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)

class SharedProgressTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=Path(self.tmp.name)
        api.BOT_DB=str(p/'staff.db');api.STATE=str(p/'progress.db');api.ENV_FILE=str(p/'bot.env')
        Path(api.ENV_FILE).write_text('BOT_TOKEN=test-secret')
        with closing(sqlite3.connect(api.BOT_DB)) as db:
            db.execute('CREATE TABLE users(id INTEGER,telegram_id INTEGER,name TEXT,role TEXT,active INTEGER,is_deleted INTEGER)')
            db.executemany('INSERT INTO users VALUES(?,?,?,?,?,?)',[(1,101,'Admin','ADMIN',1,0),(2,102,'Senior','SENIOR',1,0),(3,103,'Bartender','BARTENDER',1,0),(4,104,'Inactive','SENIOR',0,0)])
            db.commit()
        api.initialize()
    def tearDown(self):self.tmp.cleanup()
    def signed(self,uid,age=0):
        fields={'user':json.dumps({'id':uid}), 'auth_date':str(int(time.time())-age)}
        secret=hmac.new(b'WebAppData',b'test-secret',hashlib.sha256).digest()
        fields['hash']=hmac.new(secret,'\n'.join(k+'='+v for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest()
        return urlencode(fields)
    def call(self,uid,path,**args):
        return api.dispatch('/training/api/'+path,dict(initData=self.signed(uid),**args))
    def test_staff_visibility(self):
        self.assertEqual(len(self.call(101,'session')['employees']),3)
        self.assertEqual([x['id'] for x in self.call(103,'session')['employees']],[3])
        with self.assertRaises(api.APIError):self.call(103,'progress',userId=1)
    def test_shared_marks_and_conflicts(self):
        task=next(iter(api.TASKS))
        p=self.call(102,'mark',userId=3,taskId=task,checked=True,version=0)
        self.assertEqual(p['version'],1)
        self.assertEqual(self.call(101,'progress',userId=3),p)
        self.assertEqual(self.call(103,'progress',userId=3),p)
        with self.assertRaises(api.APIError) as err:self.call(101,'mark',userId=3,taskId=task,checked=False,version=0)
        self.assertEqual(err.exception.status,409)
        with self.assertRaises(api.APIError):self.call(103,'mark',userId=3,taskId=task,checked=False,version=1)
        self.assertTrue(self.call(101,'progress',userId=3)['marks'][task]['checked'])
        self.call(101,'mark',userId=3,taskId=task,checked=False,version=1)
        self.assertEqual(self.call(101,'session')['employees'][2]['completed'],0)
        with closing(api.connect()) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM audit').fetchone()[0],2)
    def test_auth_and_live_role_revocation(self):
        for raw in ('',self.signed(101,7200),self.signed(104),self.signed(999),self.signed(101).replace('101','102')):
            with self.assertRaises(api.APIError):api.identity(raw)
        with closing(sqlite3.connect(api.BOT_DB)) as db:
            db.execute("UPDATE users SET role='BARTENDER' WHERE id=2")
            db.commit()
        self.assertFalse(self.call(102,'session')['canEdit'])
        with self.assertRaises(api.APIError):self.call(102,'mark',userId=3,taskId=next(iter(api.TASKS)),checked=True,version=0)

if __name__=='__main__':unittest.main()
