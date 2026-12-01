import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import stream_editor as ed,stream_music as music,clip_quality as quality,gta6

class StreamEditor(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve()
  def safe(pid,name):
   p=(self.root/name).resolve()
   if not p.is_relative_to(self.root):raise ValueError('outside project')
   return p
  self.s=SimpleNamespace(root=self.root,safe_path=safe);self.job=dict(project='p')
  (self.root/'t.json').write_text(json.dumps(dict(segments=[dict(start=0,end=59,text='I crash then get out and confront him.')])))
  self.data=dict(tracks=[dict(transcript_file='t.json',source=dict(source_video='source.mp4',duration=59))],montage=dict(shots=[dict(source=0,start=0,end=23)],duration=23,candidates=[dict(start=0,end=19),dict(start=0,end=34)]))
 def test_featured_get_bounded_preference_and_unknown_still_eligible(self):
  self.assertGreater(ed.creator_weight('IShowSpeed'),ed.creator_weight('new-creator'))
  self.assertLessEqual(ed.creator_weight('Kai Cenat',10000000),1.3)
  self.assertEqual(ed.priority(dict(creator='xqc')),ed.creator_weight('xqc'))
 def test_story_can_choose_34_instead_of_23_or_shortest(self):
  got=ed.choose(self.s,self.job,self.data,lambda *a:dict(approved=True,candidate_id=1,reason='Complete escalation and confrontation.'))
  self.assertEqual(got['duration'],34);self.assertEqual(got['shots'][0]['end'],34);self.assertEqual(self.data['montage']['duration'],23)
 def test_second_review_excludes_the_failed_window_and_preserves_candidate_ids(self):
  failed=dict(start=0,end=19,problems=['Missing payoff.'])
  def review(s,job,prompt,evidence):
   self.assertEqual([x['id'] for x in evidence['candidates']],[1])
   self.assertEqual(evidence['rejected_cut'],failed)
   return dict(approved=True,candidate_id=1,reason='Includes the payoff.')
  cut=ed.choose(self.s,self.job,self.data,review,failed)
  self.assertEqual(cut['shots'][0]['end'],34)
  with self.assertRaises(ValueError):
   ed.choose(self.s,self.job,self.data,lambda *a:dict(approved=True,candidate_id=0,reason='Same cut.'),failed)
 def test_partial_segment_only_supplies_words_in_cut(self):
  seg=dict(start=0,end=5,text='before payoff after',words=[dict(start=i,end=i+1,word=w) for i,w in enumerate(('before','payoff','after'))])
  self.assertEqual(ed.excerpt_speech(dict(segments=[seg]),1,2),'payoff')
  del seg['words']
  self.assertEqual(ed.excerpt_speech(dict(segments=[seg]),1,2),'')
 def test_invalid_choice_not_silently_random(self):
  for answer in (None,dict(approved=True,candidate_id=True),dict(approved=True,candidate_id=200,reason='x')):
   with self.assertRaises(ValueError):ed.choose(self.s,self.job,self.data,lambda *a:answer)
 def test_candidate_lengths_follow_source_sentence_boundaries(self):
  t=dict(source=dict(duration=90),transcript=dict(segments=[dict(start=x,end=x+3,text='A sentence.') for x in range(0,88,4)]))
  cs=gta6.moment_candidates(t,dict(min_seconds=12,max_seconds=59),30,34,38)
  self.assertGreater(len({round(c['end']-c['start']) for c in cs}),2)
  self.assertTrue(all(12<=c['end']-c['start']<=59 for c in cs))
 def put_catalog(self,**override):
  (self.root/'song.wav').write_bytes(b'fake-audio-for-unit-test')
  t=dict(id='track',title='Song',artist='Artist',file='song.wav',moods=['comedy'],cue_seconds=2,export_allowed=True,gta6_confirmed=True,official_source=music.OFFICIAL);t.update(override)
  p=self.root/music.CATALOG;p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(dict(tracks=[t])))
 def test_no_assets_blocks_music_without_inventing_a_track(self):
  self.assertEqual(music.select(self.s,self.job,self.data,lambda *a:None)['status'],'needs_music')
 def test_invalid_export_and_outside_paths_rejected(self):
  for kw in (dict(export_allowed=False),dict(file='../escape.wav'),dict(official_source='https://rockstargames.com.evil/VI/music')):
   self.put_catalog(**kw);self.assertEqual(music.catalog(self.s,'p'),[])
 def test_model_must_choose_real_track_and_matching_auditioned_mood(self):
  self.put_catalog()
  for response in (dict(track_id='invented',mood='comedy',reason='x'),dict(track_id='track',mood='action',reason='x')):
   self.assertEqual(music.select(self.s,self.job,self.data,lambda *a:response)['status'],'needs_music')
  p=music.select(self.s,self.job,self.data,lambda *a:dict(track_id='track',mood='comedy',reason='Fits the absurd argument.'))
  req=music.request(self.s,'p',dict(p,source='/etc/passwd',gain_db=0))
  self.assertEqual(req['gain_db'],-20);self.assertEqual(req['source'],str(self.root/'song.wav'))
 def test_reference_requires_visual_evidence(self):
  self.data['style']=dict(quality_profile='stream-reference-v1')
  with patch.object(quality,'opening',return_value=dict(status='passed')):
   q=quality.ensure(self.s,self.job,self.data,lambda *a:dict(**{k:True for k in quality.FIELDS},problems=[]))
  self.assertEqual(q['status'],'needs_review')
 def test_music_mix_preserves_video_and_uses_ducking(self):
  (self.root/'song.wav').write_bytes(b'song');out=self.root/'out.mp4';out.write_bytes(b'video')
  def run(cmd,**kwargs):(self.root/'music-mixed.mp4').write_bytes(b'mixed')
  with patch.object(music.subprocess,'run',side_effect=run) as proc:
   result=music.mix('ffmpeg',out,dict(source=str(self.root/'song.wav'),track_id='track',title='Song'),5,self.root)
  cmd=proc.call_args.args[0];graph=cmd[cmd.index('-filter_complex')+1]
  self.assertIn('volume=-20dB',graph);self.assertIn('sidechaincompress',graph);self.assertIn('normalize=0',graph)
  self.assertEqual(cmd[cmd.index('-c:v')+1],'copy');self.assertEqual(result['status'],'mixed')
 def test_incomplete_editorial_run_cannot_get_past_floor_after_bonus(self):
  from publish_score import compute
  r=dict(origin='watch:abc',complete=False,editorial_quality=dict(status='verified',render_opening=dict(status='passed')))
  self.assertLess(compute('clip',dict(short=True,duration=30),'Title',r,None)['score'],40)

 @patch.object(quality,"check_frames",return_value=dict(status="passed"))
 def test_actual_export_needs_readability_checks_and_cache_tracks_file_changes(self,_frames):
  path=self.root/'out.mp4';path.write_bytes(b'video');calls=[]
  self.data.update(style=dict(quality_profile='stream-reference-v1'),render=dict(saved='out.mp4',metadata=dict(duration=34)))
  self.s.tool=lambda *a:dict(summary=dict(frames=[dict(seconds=1,action='Game visible, captions readable.')],partial=False))
  fields=('gameplay_readable','captions_readable','framing_preserves_action','progression_coherent','facecam_preserved')
  def review(*a):calls.append(a);return dict(**{k:True for k in fields},problems=[])
  self.data['reference_review']=quality.render_review(self.s,dict(self.job,id='j'),self.data,{},review)
  self.assertEqual(self.data['reference_review']['status'],'verified')
  quality.render_review(self.s,dict(self.job,id='j'),self.data,{},review);self.assertEqual(len(calls),1)
  path.write_bytes(b'new rendered video');quality.render_review(self.s,dict(self.job,id='j'),self.data,{},review);self.assertEqual(len(calls),2)
 def test_partial_export_observations_do_not_pass(self):
  (self.root/'out.mp4').write_bytes(b'video')
  self.data.update(style=dict(quality_profile='stream-reference-v1'),render=dict(saved='out.mp4',metadata=dict(duration=34)))
  self.s.tool=lambda *a:dict(summary=dict(frames=[dict(seconds=1)],partial=True))
  self.assertEqual(quality.render_review(self.s,dict(self.job,id='j'),self.data,{},lambda *a:None)['status'],'needs_review')

class VisualWindows(unittest.TestCase):
 def test_quiet_visual_action_can_precede_loud_final_line(self):
  track=dict(source=dict(duration=35),transcript=dict(segments=[]))
  original=dict(shots=[dict(start=26,end=35)])
  got=ed.visual_windows(track,dict(frames=[dict(seconds=t) for t in [1,7,16,29]]),
                        dict(min_seconds=10,target_seconds=18,max_seconds=30),original)
  self.assertTrue(any(c['start']<=1 and c['end']>=16 for c in got['candidates']))
  self.assertEqual(original,dict(shots=[dict(start=26,end=35)]))
