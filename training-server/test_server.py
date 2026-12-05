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

    def test_grade_comment_and_checkbox_preservation(self):
        task=next(iter(api.TASKS))
        p=self.call(102,'mark',userId=3,taskId=task,checked=True,grade='3,5',comment='Повторить сезонное меню',version=0)
        self.assertEqual(p['marks'][task]['grade'],'3,5')
        p=self.call(101,'mark',userId=3,taskId=task,checked=False,version=1)
        self.assertEqual(p['marks'][task]['comment'],'Повторить сезонное меню')
        self.assertEqual(p['marks'][task]['grade'],'3,5')
        with self.assertRaises(api.APIError):self.call(102,'mark',userId=3,taskId=task,checked=True,grade='NaN',version=2)
        p=self.call(102,'mark',userId=3,taskId=task,checked=False,grade=None,comment='',version=2)
        self.assertIsNone(p['marks'][task]['grade'])

    def test_existing_database_migration(self):
        api.STATE=str(Path(self.tmp.name)/'legacy.db')
        with closing(sqlite3.connect(api.STATE)) as db:
            db.executescript('CREATE TABLE marks(user_id INTEGER,task TEXT,checked INTEGER,actor_id INTEGER,actor_name TEXT,changed_at TEXT,PRIMARY KEY(user_id,task)); CREATE TABLE audit(id INTEGER PRIMARY KEY,user_id INTEGER,task TEXT,checked INTEGER,actor_id INTEGER,changed_at TEXT);')
            db.execute('INSERT INTO marks VALUES(3,?,1,1,?,?)',(next(iter(api.TASKS)),'Admin','2026-12-01'))
            db.commit()
        api.initialize()

        with closing(api.connect()) as db:
            row=next(iter(api.record(db,3)['marks'].values()))
            self.assertEqual(row['checked'],1)
            self.assertIsNone(row['grade'])
        api.initialize()

    def test_removed_level_marks_are_excluded(self):
        task=next(iter(api.TASKS))
        self.call(102,'mark',userId=3,taskId=task,checked=True,version=0)
        with closing(api.connect()) as db:
            db.execute("INSERT INTO marks(user_id,task,checked,actor_id,actor_name,changed_at) VALUES(3,'removed-top-topic',1,1,'Admin','2026-12-01')")
            db.commit()
        p=self.call(101,'progress',userId=3)
        self.assertNotIn('removed-top-topic',p['marks'])
        person=next(x for x in self.call(101,'session')['employees'] if x['id']==3)
        self.assertEqual(person['completed'],1)
        with closing(api.connect()) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM marks WHERE user_id=3').fetchone()[0],2)

if __name__=='__main__':unittest.main()
