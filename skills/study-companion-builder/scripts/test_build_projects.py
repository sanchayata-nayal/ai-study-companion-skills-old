import unittest,tempfile,copy,json
from pathlib import Path
from build_projects import build,PlanError

class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=Path.cwd());self.root=Path(self.temp.name);self.source=self.root/'subject';self.source.mkdir()
        self.plan=dict(subject='Test',subject_root=str(self.source),output_root=str(self.root/'out'),projects=[dict(id='01',name='Topic',scope=['Core'],sessions=[1],purpose='Study',phase='Learning',sources=[],pending_readings=[],instructions='Coach me',starting_prompt='Audit sources',study_context='Confirmed learner context',exclusions=[])])
    def tearDown(self):self.temp.cleanup()
    def source_files(self,n):
        for i in range(n):
            f=self.source/f'{i}.txt';f.write_text(str(i));self.plan['projects'][0]['sources'].append(dict(path=f.name,reason='Evidence'))
    def test_cap(self):
        self.source_files(24);self.assertEqual(build(self.plan,validate_only=True)['projects'][0]['file_count'],25)
        self.source_files(1) # identical existing file deduplicated
        f=self.source/'extra.txt';f.write_text('unique extra');self.plan['projects'][0]['sources'].append(dict(path=f.name))
        with self.assertRaises(PlanError):build(self.plan)
        self.assertFalse((self.root/'out').exists())
    def test_instruction_boundaries(self):
        p=self.plan['projects'][0];p['instructions']='x'*7999;build(self.plan,validate_only=True)
        p['instructions']='x'*8000
        with self.assertRaises(PlanError):build(self.plan)
        p['instructions']='😀'*4000
        with self.assertRaises(PlanError):build(self.plan)
    def test_pending_refresh_and_preserved_progress(self):
        self.plan['projects'][0]['pending_readings']=[dict(session=1,glob='Readings/L01/*.txt',expected_count=2)]
        r=build(self.plan);self.assertEqual(r['projects'][0]['projected_file_count'],3)
        progress=self.root/'out/01 - Topic/Study Progress.md';progress.write_text('My actual notes')
        readings=self.source/'Readings/L01';readings.mkdir(parents=True);(readings/'a.txt').write_text('New reading')
        r=build(self.plan);self.assertEqual(r['projects'][0]['file_count'],2);self.assertEqual(r['projects'][0]['reserved_reading_slots'],1)
        self.assertEqual(progress.read_text(),'My actual notes')
    def test_invalid_later_project_writes_nothing(self):
        other=copy.deepcopy(self.plan['projects'][0]);other.update(id='02',instructions='x'*8000);self.plan['projects'].append(other)
        with self.assertRaises(PlanError):build(self.plan)
        self.assertFalse((self.root/'out').exists())
    def test_traversal(self):
        self.plan['projects'][0]['sources']=[dict(path='../secret.txt')]
        with self.assertRaises(PlanError):build(self.plan)
    def test_collision_and_local_edit(self):
        for parent,text in [('a','one'),('b','two')]:
            folder=self.source/parent;folder.mkdir();(folder/'same.txt').write_text(text)
        p=self.plan['projects'][0];p['sources']=[dict(path='a/same.txt'),dict(path='b/same.txt')]
        with self.assertRaises(PlanError):build(self.plan)
        p['sources']=p['sources'][:1];build(self.plan)
        (self.root/'out/01 - Topic/Upload files/same.txt').write_text('User edits')
        with self.assertRaises(PlanError):build(self.plan)
    def policy(self,required=None):
        self.plan['source_policy']=dict(allowed_source_kinds=['handout','lecture_slides','topic_question_bank'],required_source_kinds=required or [],excluded_directories=['Books','Past Question Papers'],reject_excluded_content_hashes=True)
    def test_policy_rejects_excluded_directory_and_disallowed_kind(self):
        self.policy();books=self.source/'Books';books.mkdir();(books/'whole.pdf').write_bytes(b'whole book')
        p=self.plan['projects'][0];p['sources']=[dict(path='Books/whole.pdf',kind='lecture_slides')]
        with self.assertRaisesRegex(PlanError,'excluded source directory'):build(self.plan)
        self.assertFalse((self.root/'out').exists())
        (self.source/'chapter.pdf').write_bytes(b'reviewed extract')
        p['sources']=[dict(path='chapter.pdf',kind='whole_book')]
        with self.assertRaisesRegex(PlanError,'kind is not allowed'):build(self.plan)
    def test_policy_hash_rejects_renamed_raw_source_in_every_route(self):
        self.policy();papers=self.source/'Past Question Papers';papers.mkdir();(papers/'raw.pdf').write_bytes(b'raw exam original')
        reads=self.source/'Readings/L01';reads.mkdir(parents=True);renamed=reads/'innocent.pdf';renamed.write_bytes(b'raw exam original')
        p=self.plan['projects'][0]
        for route in ['source','reading','audit']:
            with self.subTest(route=route):
                p['sources']=[];p['pending_readings']=[];p['audit_files']=[]
                if route=='source':p['sources']=[dict(path='Readings/L01/innocent.pdf',kind='lecture_slides')]
                elif route=='reading':p['pending_readings']=[dict(session=1,glob='Readings/L01/*.pdf',expected_count=1)]
                else:p['audit_files']=[dict(path=str(renamed))]
                with self.assertRaisesRegex(PlanError,'matches excluded source content'):build(self.plan)
                self.assertFalse((self.root/'out').exists())
    def test_hash_excludes_renamed_docx_papers_and_non_pdf_books(self):
        self.policy()
        for directory,filename,content in [('Past Question Papers','exam.docx',b'original docx paper'),('Books','book.epub',b'whole epub book')]:
            excluded=self.source/directory;excluded.mkdir(exist_ok=True);(excluded/filename).write_bytes(content)
            disguised=self.source/'support.txt';disguised.write_bytes(content)
            p=self.plan['projects'][0]
            for route in ['source','reading','audit']:
                with self.subTest(filename=filename,route=route):
                    p['sources']=[];p['pending_readings']=[];p['audit_files']=[]
                    if route=='source':p['sources']=[dict(path='support.txt',kind='lecture_slides')]
                    elif route=='reading':p['pending_readings']=[dict(glob='support.txt',expected_count=1)]
                    else:p['audit_files']=[dict(path=str(disguised))]
                    with self.assertRaisesRegex(PlanError,'matches excluded source content'):build(self.plan)
                    self.assertFalse((self.root/'out').exists())
    def test_resume_artifacts_are_local_and_preserve_progress(self):
        p=self.plan['projects'][0]
        p.update(continuation_prompt='Resume from the supplied handoff; inspect accessible class sources.',handoff_template='Source/version/page, observed skill, next action.')
        report=build(self.plan);folder=self.root/'out/01 - Topic'
        self.assertEqual(report['projects'][0]['file_count'],1)
        self.assertEqual(len(list((folder/'Upload files').iterdir())),1)
        self.assertTrue((folder/'Continue Prompt.txt').is_file())
        self.assertTrue((folder/'Session Handoff Template.md').is_file())
        progress=folder/'Study Progress.md';progress.write_text('Student-owned skill evidence')
        p['continuation_prompt']='Revised continuation prompt';build(self.plan)
        self.assertEqual(progress.read_text(),'Student-owned skill evidence')
        (folder/'Continue Prompt.txt').write_text('Learner edit')
        with self.assertRaisesRegex(PlanError,'local edits'):build(self.plan)
    def test_invalid_resume_artifact_writes_nothing(self):
        for key in ['continuation_prompt','handoff_template']:
            with self.subTest(key=key):
                self.plan['projects'][0][key]=''
                with self.assertRaisesRegex(PlanError,key):build(self.plan)
                del self.plan['projects'][0][key]
        self.assertFalse((self.root/'out').exists())
    def test_policy_requires_declared_source_kinds(self):
        self.policy(['handout','lecture_slides','topic_question_bank'])
        (self.source/'scope.pdf').write_bytes(b'official handout')
        self.plan['projects'][0]['sources']=[dict(path='scope.pdf',kind='handout')]
        with self.assertRaisesRegex(PlanError,'required source kinds are missing'):build(self.plan)
        self.assertFalse((self.root/'out').exists())
    def test_named_readings_do_not_let_extras_satisfy_missing_slots(self):
        p=self.plan['projects'][0]
        p['pending_readings']=[dict(session=1,glob='Readings/L01/*.pdf',expected_count=2,expected_files=['one.pdf','two.pdf'])]
        reads=self.source/'Readings/L01';reads.mkdir(parents=True);(reads/'unrelated.pdf').write_bytes(b'unreviewed extra')
        r=build(self.plan);project=r['projects'][0];reading=project['pending_readings'][0]
        self.assertEqual(project['file_count'],2)
        self.assertEqual(project['reserved_reading_slots'],2)
        self.assertEqual(project['projected_file_count'],4)
        self.assertEqual(reading['missing_expected_files'],['one.pdf','two.pdf'])
        self.assertEqual(reading['unexpected_reading_files'],[str(reads/'unrelated.pdf')])
        (reads/'one.pdf').write_bytes(b'exact first chapter')
        r=build(self.plan);reading=r['projects'][0]['pending_readings'][0]
        self.assertEqual(reading['missing_expected_files'],['two.pdf'])
        self.assertEqual(r['projects'][0]['reserved_reading_slots'],1)
        (reads/'two.pdf').write_bytes(b'exact second chapter')
        r=build(self.plan);self.assertEqual(r['projects'][0]['reserved_reading_slots'],0)
        self.assertEqual(r['projects'][0]['file_count'],4)
    def test_named_reading_validation_and_unassigned_reservation(self):
        p=self.plan['projects'][0]
        for names,count in [(['../escape.pdf'],1),(['one.pdf','ONE.pdf'],2),(['one.pdf','two.pdf'],1)]:
            with self.subTest(names=names,count=count):
                p['pending_readings']=[dict(session=1,glob='Readings/*.pdf',expected_count=count,expected_files=names)]
                with self.assertRaises(PlanError):build(self.plan)
        p['pending_readings']=[dict(session=1,glob='Readings/*.pdf',expected_count=3,expected_files=['one.pdf'])]
        reads=self.source/'Readings';reads.mkdir();(reads/'one.pdf').write_bytes(b'expected chapter')
        r=build(self.plan);self.assertEqual(r['projects'][0]['reserved_reading_slots'],2)
    def chat_slide_setup(self):
        self.policy(['handout'])
        (self.source/'handout.txt').write_text('official syllabus')
        self.plan['projects'][0]['sources']=[dict(path='handout.txt',kind='handout')]
        self.plan['slide_delivery']=dict(mode='chat_upload_per_lecture',teaching_gate='require_uploaded_lecture',basis='User explicitly requested handout-only setup and later slide upload.')
        self.plan['projects'][0]['pending_slides']=[dict(session=1,expected_count=2)]
    def test_chat_slide_setup_counts_slots_and_marks_pending(self):
        self.chat_slide_setup()
        r=build(self.plan);p=r['projects'][0]
        self.assertEqual(p['file_count'],2)
        self.assertEqual(p['reserved_slide_slots'],2)
        self.assertEqual(p['projected_file_count'],4)
        self.assertEqual(r['readiness'],'SETUP_ONLY_AWAITING_LECTURE_SLIDES')
        self.assertIn('SETUP ONLY',(self.root/'out/README.md').read_text())
        self.assertIn('selected lecture PPT/PDF',(self.root/'out/01 - Topic/File Allocation.md').read_text())
        self.assertEqual(len(list((self.root/'out/01 - Topic/Upload files').iterdir())),2)
        slides=self.source/'Slides';slides.mkdir();(slides/'new.pptx').write_bytes(b'unreviewed lecture')
        r=build(self.plan)
        self.assertEqual(r['projects'][0]['reserved_slide_slots'],2)
        self.assertEqual(r['readiness'],'SETUP_ONLY_AWAITING_LECTURE_SLIDES')
    def test_slide_reservations_require_explicit_authorization_and_gate(self):
        self.chat_slide_setup()
        saved=self.plan.pop('slide_delivery')
        with self.assertRaisesRegex(PlanError,'explicit slide_delivery'):build(self.plan)
        self.plan['slide_delivery']=saved
        for key,value in [('basis',''),('teaching_gate','teach_without_slides'),('mode','automatic')]:
            previous=saved[key];saved[key]=value
            with self.assertRaises(PlanError):build(self.plan)
            saved[key]=previous
        self.assertFalse((self.root/'out').exists())
    def test_slide_reservation_capacity_and_invalid_counts(self):
        self.chat_slide_setup();p=self.plan['projects'][0]
        p['pending_slides']=[dict(session=1,expected_count=24)]
        with self.assertRaisesRegex(PlanError,'slide slots'):build(self.plan)
        for entries in [[],[dict(session=1,expected_count=0)],[dict(session=1,expected_count=True)],[dict(session=True,expected_count=1)],[dict(session=1,expected_count=1),dict(session=1,expected_count=1)]]:
            p['pending_slides']=entries
            with self.assertRaises(PlanError):build(self.plan)
        self.assertFalse((self.root/'out').exists())
    def test_reading_and_slide_reservations_share_one_cap(self):
        self.chat_slide_setup();p=self.plan['projects'][0]
        p['pending_readings']=[dict(glob='Readings/*.pdf',expected_count=21)]
        r=build(self.plan,validate_only=True)
        self.assertEqual(r['projects'][0]['projected_file_count'],25)
        p['pending_readings'][0]['expected_count']=22
        with self.assertRaisesRegex(PlanError,'limit is 25'):build(self.plan)
        self.assertFalse((self.root/'out').exists())
    def test_strict_reading_policy_stops_unreviewed_extra_before_writing(self):
        self.policy();self.plan['source_policy']['reject_unexpected_readings']=True
        self.plan['projects'][0]['pending_readings']=[dict(glob='Readings/*.pdf',expected_files=['expected.pdf'],expected_count=1)]
        reads=self.source/'Readings';reads.mkdir();(reads/'unreviewed.pdf').write_bytes(b'not reviewed')
        with self.assertRaisesRegex(PlanError,'unexpected reading files require content review'):build(self.plan)
        self.assertFalse((self.root/'out').exists())

if __name__=='__main__':unittest.main()
