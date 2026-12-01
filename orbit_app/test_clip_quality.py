import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import clip_quality as q

class Quality(unittest.TestCase):
 def test_black_gameplay_is_not_hidden_by_a_bright_facecam(self):
  frame=bytes([200])*(160*32)+bytes([0])*(160*58)
  self.assertTrue(q.frame_is_blank(frame))
  self.assertFalse(q.frame_is_blank(bytes(range(256))*(14400//256)+bytes(14400%256)))
 def test_dark_letterboxing_does_not_hide_a_black_gameplay_panel(self):
  frame=bytes([200])*(160*32)+bytes([20])*(160*32)+bytes([0])*(160*26)
  self.assertTrue(q.frame_is_blank(frame))
  self.assertFalse(q.frame_is_blank(bytes(range(28)) * 515))
 def test_matte_bands_require_both_margins_and_a_visible_middle(self):
  matte=bytes((15,24,28))*108
  center=bytes((140,99,53))*108
  self.assertTrue(q.matte_bands(matte*66+center*60+matte*66))
  self.assertFalse(q.matte_bands(center*192))
  self.assertFalse(q.matte_bands(matte*192))
  self.assertIsNone(q.matte_bands(b''))
 def test_reference_and_render_frames_share_the_edit_clock(self):
  data=dict(montage=dict(shots=[dict(source=0,start=26,end=30),dict(source=0,start=40,end=45)]),visual_analysis=[dict(frames=[dict(seconds=t,action='Observed') for t in (1,26.1,32,41.5)])])
  self.assertEqual([f['seconds'] for f in q.export_scene_frames(data)],[.1,5.5])
 def test_sampling_failure_is_unknown_not_passed(self):
  with patch('clip_quality.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout=b'')):
   self.assertEqual(q.opening('ffmpeg','video')['status'],'not_verified')
 def test_incomplete_review_does_not_pass(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'t.json';p.write_text(json.dumps(dict(segments=[dict(start=0,end=10,text='An unclear fragment')])) )
   s=SimpleNamespace(root=Path(tmp),safe_path=lambda pid,name:Path(tmp)/name)
   d=dict(tracks=[dict(transcript_file='t.json',source=dict(source_video='a.mp4'))],montage=dict(shots=[dict(source=0,start=0,end=10)]))
   with patch.object(q,'opening',return_value=dict(status='passed')):
    report=q.ensure(s,dict(project='p'),d,lambda *a:dict(opening_clear=True))
   self.assertEqual(report['status'],'needs_review')
 def test_text_change_invalidates_a_previous_acceptance(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'t.json';p.write_text(json.dumps(dict(segments=[dict(start=0,end=10,text='A complete story.')])) )
   s=SimpleNamespace(root=Path(tmp),safe_path=lambda pid,name:Path(tmp)/name)
   d=dict(tracks=[dict(transcript_file='t.json',source=dict(source_video='a.mp4'))],montage=dict(shots=[dict(source=0,start=0,end=10)]))
   review=lambda *a:dict(**{k:True for k in q.FIELDS},problems=[])
   with patch.object(q,'opening',return_value=dict(status='passed')):
    old=q.ensure(s,dict(project='p'),d,review)['version'];d['metadata']=dict(title='Unsupported new claim')
    new=q.ensure(s,dict(project='p'),d,review)['version']
   self.assertNotEqual(old,new)
 def test_source_review_survives_layout_enrichment_but_copy_is_reviewed_separately(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   (root/'t.json').write_text(json.dumps(dict(segments=[dict(start=0,end=10,text='A complete story.')])))
   s=SimpleNamespace(root=root,safe_path=lambda pid,name:root/name)
   focus=[dict(frames=[dict(seconds=1,action='Game visible.')])]
   data=dict(tracks=[dict(transcript_file='t.json',source=dict(source_video='a.mp4'))],
             montage=dict(shots=[dict(source=0,start=0,end=10)]),
             visual_analysis=focus,editorial_visual_analysis=focus)
   def review(s,job,prompt,evidence):
    self.assertEqual(evidence['metadata'],{})
    self.assertEqual(evidence['visual_samples'],focus)
    return dict(**{k:True for k in q.FIELDS},problems=[])
   job=dict(project='p')
   with patch.object(q,'opening',return_value=dict(status='passed')) as opening:
    old=q.ensure(s,job,data,review,include_metadata=False)
    data.update(metadata=dict(title='Unsupported headshot claim'),visual_analysis=[dict(partial=True)])
    self.assertIs(q.ensure(s,job,data,review,include_metadata=False),old)
    opening.assert_called_once()
   def claims(s,job,prompt,evidence):
    self.assertEqual(evidence['metadata']['title'],'Unsupported headshot claim')
    self.assertEqual(evidence['visual_samples'],focus)
    return dict(claims_supported=False)
   self.assertFalse(q.claims_supported(s,job,data,claims))
 def test_high_chat_score_cannot_bypass_editorial_gate(self):
  from publish_score import compute
  run=dict(origin='watch:moment',layout='stack',captions=True,complete=True,decode='passed')
  result=compute('clip',dict(short=True,duration=30),'Creator | Title | GTA6',run,dict(score=100,kind='hype',game='GTA VI',viewers=100000))
  self.assertLess(result['score'],40)
 def test_archive_checks_each_rank_and_rejects_wrong_game(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   (root/'out.mp4').touch()
   (root/'t.json').write_text('{"segments":[]}')
   seen=[]
   def tool(agent,kind,args,job):
    seen.extend(args['timestamps'])
    return dict(summary=dict(frames=[dict(seconds=t) for t in seen]))
   studio=SimpleNamespace(root=root,safe_path=lambda pid,name:root/name,tool=tool)
   track=dict(transcript_file='t.json',source=dict(source_video='src.mp4'))
   data=dict(source_bundle=dict(research=dict(kind='archive_highlights')),style=dict(quality_profile='standard'),
             render=dict(saved='out.mp4',metadata=dict(duration=20)),tracks=[track,track],
             montage=dict(shots=[dict(source=0,start=0,end=8),dict(source=1,start=4,end=16)]))
   verdict=dict(gameplay_readable=True,captions_readable=True,framing_preserves_action=True,progression_coherent=True,
                facecam_preserved=True,full_width_webcam=True,gta6_gameplay=False,problems=['Different game'])
   with patch.object(q,'check_frames',return_value=dict(status='passed')):
    report=q.render_review(studio,dict(project='p',id='j'),data,'editor',lambda *a:verdict)
   self.assertTrue({4,14}.issubset(seen))
   self.assertTrue(report['rejected'])
 def _archive_review(self,verdict):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'out.mp4').touch();(root/'t.json').write_text('{"segments":[]}')
   tool=lambda agent,kind,args,job:dict(summary=dict(frames=[dict(seconds=t) for t in args['timestamps']]))
   studio=SimpleNamespace(root=root,safe_path=lambda pid,name:root/name,tool=tool)
   track=dict(transcript_file='t.json',source=dict(source_video='src.mp4'))
   data=dict(source_bundle=dict(research=dict(kind='archive_highlights')),style=dict(quality_profile='standard'),
             render=dict(saved='out.mp4',metadata=dict(duration=20)),tracks=[track,track],
             montage=dict(shots=[dict(source=0,start=0,end=8),dict(source=1,start=4,end=16)]))
   with patch.object(q,'check_frames',return_value=dict(status='passed')):
    return q.render_review(studio,dict(project='p',id='j'),data,'editor',lambda *a:verdict)
 def test_measured_layout_complaints_do_not_reject_good_content(self):
  verdict=dict(gameplay_readable=True,captions_readable=True,framing_preserves_action=False,progression_coherent=True,
               facecam_preserved=False,gta6_gameplay=True,problems=['Facecam is top-left instead of top-center.'])
  report=self._archive_review(verdict)
  self.assertEqual(report['status'],'verified');self.assertFalse(report['rejected'])
  self.assertEqual(set(report['advisory']),{'framing_preserves_action','facecam_preserved'})
 def test_content_defect_still_rejects(self):
  verdict=dict(gameplay_readable=False,captions_readable=True,framing_preserves_action=True,progression_coherent=False,
               facecam_preserved=True,gta6_gameplay=True,problems=['Giveaway menu instead of gameplay.'])
  report=self._archive_review(verdict)
  self.assertEqual(report['status'],'needs_review');self.assertTrue(report['rejected']);self.assertTrue(report['problems'])
if __name__=='__main__':unittest.main()


class EnsureSchemaTests(__import__('unittest').TestCase):
 def test_the_editorial_review_requires_every_verdict_field(self):
  import inspect,clip_quality
  src=inspect.getsource(clip_quality.ensure)
  self.assertIn('_response_schema',src);self.assertIn("required=required+['problems']",src)
