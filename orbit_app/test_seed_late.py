import json,tempfile,unittest
from pathlib import Path
import seed_projects
from studio import Studio

ITEM=lambda pid,late:dict(project=dict(id=pid,name='Animációs stúdió' if late else 'Régi',description='',kind='general'),rooms=[],agents=[dict(id=pid+'-hook',name='Hook',role='Ötlet',room='bridge',prompt='p',tools=[])],
                          links=[],files={'story-studio/bible.json':'{"stickman":{}}\n'} if late else {},late=late)

class LateSeed(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.seed=self.root/'projects.json'
        self.s=Studio(self.root)
    def tearDown(self):
        self.s.db.close();self.tmp.cleanup()
    def write(self,*items):self.seed.write_text(json.dumps(dict(version=1,projects=list(items))))
    def test_an_updated_orbit_gets_the_late_project_once_with_its_files(self):
        self.write(ITEM('old',False),ITEM('anim',True))
        self.assertEqual(seed_projects.load_late(self.s,self.seed),['anim'])
        self.assertIsNone(self.s.db.execute("SELECT 1 FROM projects WHERE id='old'").fetchone())
        self.assertTrue((self.root/'projects/anim/story-studio/bible.json').is_file())
        self.assertEqual(self.s.db.execute("SELECT name FROM agents WHERE project='anim'").fetchone()[0],'Hook')
        self.assertEqual(seed_projects.load_late(self.s,self.seed),[])
    def test_a_deleted_late_project_stays_deleted(self):
        self.write(ITEM('anim',True))
        seed_projects.load_late(self.s,self.seed)
        self.s.db.execute("DELETE FROM projects WHERE id='anim'");self.s.db.commit()
        self.assertEqual(seed_projects.load_late(self.s,self.seed),[])
    def test_an_existing_file_is_not_overwritten(self):
        self.write(ITEM('anim',True))
        (self.root/'projects/anim/story-studio').mkdir(parents=True);(self.root/'projects/anim/story-studio/bible.json').write_text('mine')
        seed_projects.load_late(self.s,self.seed)
        self.assertEqual((self.root/'projects/anim/story-studio/bible.json').read_text(),'mine')

if __name__=='__main__':unittest.main()
