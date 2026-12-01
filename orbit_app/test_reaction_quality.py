import unittest
from unittest.mock import patch
from reaction_framing import focus,validate

class ReactionQualityTests(unittest.TestCase):
 def observation(self,faces=None):
  faces=faces if faces is not None else [dict(box=[.4,.2,.12,.2],confidence=.95)]
  return dict(aspect_ratio=16/9,frames=[dict(seconds=t,faces=faces,action='Person laughs',regions=[]) for t in (.1,1.8)])
 def test_visible_reaction_can_receive_a_closeup_without_speech(self):
  f=focus(dict(start=0,end=2,beat='reaction'),self.observation(),0)
  self.assertIsNotNone(f);self.assertLessEqual(f['end']-f['start'],1.4)
 def test_two_ambiguous_faces_do_not_get_a_fake_speaker_assignment(self):
  faces=[dict(box=[x,.2,.12,.2],confidence=.95) for x in (.2,.6)]
  self.assertIsNone(focus(dict(start=0,end=2,beat='hook'),self.observation(faces),1))
 def test_pause_and_missing_visual_evidence_preserve_wide_frame(self):
  self.assertIsNone(focus(dict(start=0,end=2,beat='hook',preserve_pause=True),self.observation(),1))
  self.assertIsNone(focus(dict(start=0,end=2,beat='hook'),self.observation([]),1))
 def test_spoken_hook_requires_explicit_editorial_emphasis(self):
  obs=self.observation()
  for f in obs['frames']:f['action']='Person talking to camera'
  self.assertIsNone(focus(dict(start=0,end=2,beat='hook'),obs,.9))
  self.assertIsNotNone(focus(dict(start=0,end=2,beat='hook',zoom_justified=True),obs,.9))
 def test_reference_hook_and_distinct_payoff_use_observed_streamer(self):
  from reaction_framing import stream_accents
  shot=dict(start=10,end=34)
  face=dict(box=[.88,.45,.045,.1],confidence=.93)
  plan=dict(face_focus=dict(box=[.85,.39,.1,.32],start=.1,end=1.5))
  def frame(t,action):return dict(seconds=t,faces=[face],action=action,regions=[])
  obs=dict(frames=[frame(10.5,'A person in a facecam is speaking.'),frame(22,'The facecam shows an open mouth.')])
  stream_accents(plan,shot,obs)
  self.assertEqual(plan['face_focus']['payoff'],dict(start=11.88,end=13.08))
  self.assertEqual(plan['face_focus']['start'],.1)
  with self.assertRaises(ValueError):validate(dict(plan['face_focus'],payoff=dict(start=2,end=3)),24)
  stream_accents(plan,shot,dict(frames=[frame(22,'A game character is shouting.')]))
  self.assertNotIn('face_focus',plan)
 def test_face_crop_must_be_inside_source_and_brief(self):
  for v in (dict(box=[0,0,2,1],start=0,end=1),dict(box=[0,0,.5,.5],start=0,end=2)):
   with self.assertRaises(ValueError):validate(v,3)
 def test_scene_duration_is_always_passed_as_seconds(self):
  import video_intelligence
  from unittest.mock import MagicMock
  cap=MagicMock();cap.get.side_effect=[60,10800]
  manager=MagicMock();left=MagicMock();left.get_seconds.return_value=0;right=MagicMock();right.get_seconds.return_value=180
  manager.get_scene_list.return_value=[(left,right)]
  with patch('cv2.VideoCapture',return_value=cap),patch('scenedetect.open_video'),patch('scenedetect.SceneManager',return_value=manager),patch('scenedetect.FrameTimecode') as timecode:
   result=video_intelligence.detect_scene_map('fixture.mp4')
  self.assertIs(type(timecode.call_args.args[0]),float);self.assertEqual(timecode.call_args.args[0],180.0)
  self.assertEqual(result['scenes'][-1]['end'],180)
 def test_bad_repetition_is_not_story_evidence(self):
  from transcript_quality import reliable
  r=reliable(dict(segments=[dict(text='tiszlom '*20),dict(text='A clear real sentence.')]))
  self.assertEqual(len(r['segments']),1);self.assertEqual(r['segments'][0]['text'],'A clear real sentence.')
 def test_metadata_language_independent_from_subtitle_language(self):
  from short_metadata import validate
  value=validate(dict(title='Kai Did Not Expect That Question',description='A moment from the stream, with the original exchange.',language='hu',hashtags=['#Shorts']))
  self.assertEqual(value['language'],'en')
  with self.assertRaises(ValueError):validate(dict(title='Kai Cenat ismétlődő szöveg',description='A videóban a streamer beszél.'))

class MontageCameraTests(unittest.TestCase):
 def frame(self,t,action,x=.02):
  return dict(seconds=t,action=action,regions=[dict(kind='speaker',confidence=.96,box=[x,.05,.26,.25])],
              faces=[dict(confidence=.95,box=[x+.07,.09,.08,.12])])
 def camera(self,*frames):
  from reaction_framing import montage_camera
  return montage_camera(dict(start=10,end=16),dict(aspect_ratio=16/9,frames=frames),
                        dict(segments=[dict(start=12,end=14,text='What was that?!')]))
 def test_inset_and_timed_closeup_follow_the_source(self):
  for x in (.02,.7):
   for action in ('The streamer screams','The streamer is talking'):
    pip,focus=self.camera(self.frame(10.2,'A game character shouts',x),self.frame(13,action,x))
    self.assertEqual(pip['mode'],'stack')
    self.assertEqual(pip['top_fraction'],.36)
    self.assertEqual(pip['regions'][0][0],x)
    self.assertTrue(focus['start']<=3<focus['end'])
    self.assertTrue(focus['box'][0]<x+.11<focus['box'][0]+focus['box'][2])
 def test_game_audio_or_a_character_cannot_trigger_the_closeup(self):
  pip,focus=self.camera(self.frame(10.2,'The streamer watches while a character shouts'),self.frame(13,'The webcam shows a neutral face'))
  self.assertIsNotNone(pip)
  self.assertIsNone(focus)
 def test_missing_or_moving_facecam_preserves_source(self):
  self.assertEqual(self.camera(),(None,None))
  self.assertEqual(self.camera(self.frame(10.2,'Streamer',.02),self.frame(13,'Streamer',.7)),(None,None))
 def test_tall_chat_region_and_missing_labels_keep_face_in_panel(self):
  anchor=self.frame(1,'webcam')
  anchor['regions'][0]['box']=[.01,.42,.21,.58]
  face=dict(box=[.09,.47,.03,.07],confidence=.94)
  a,b=self.frame(11,'game'),self.frame(14,'game')
  for frame in (a,b):
   frame.update(regions=[],faces=[face])
  comp,_=self.camera(anchor,dict(anchor,seconds=2),a,b)
  x,y,w,h=comp['regions'][0]
  self.assertTrue(x<=.09 and x+w>=.12 and y<=.47 and y+h>=.54)
  self.assertAlmostEqual(w*16/9/h,1080/692)
  self.assertLess(h,.3)
 def test_corner_face_needs_repeated_independent_webcam_evidence(self):
  frames=[dict(seconds=t,action='A facecam shows a person speaking.',faces=[dict(box=[.08,.48,.035,.07],confidence=.93)]) for t in (10.2,11,13)]
  self.assertEqual(self.camera(*frames)[0]['mode'],'stack')
  for f in frames:f['action']='A game character is speaking.'
  self.assertEqual(self.camera(*frames),(None,None))
