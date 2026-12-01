import unittest
from execution_queue import DeferredExecution
from media_tools import require_media_success
from publish_score import compute

class MediaWait(unittest.TestCase):
 def test_structured_model_wait_survives_process_boundary(self):
  with self.assertRaises(DeferredExecution) as e:require_media_success(dict(ok=False,deferred=True,retry_after=5,message='Model busy'),1)
  self.assertEqual(e.exception.seconds,5)
 def test_retry_delay_is_finite_and_bounded(self):
  for delay,expected in ((float('nan'),3),(-1,3),(900,60)):
   with self.assertRaises(DeferredExecution) as e:require_media_success(dict(ok=False,deferred=True,retry_after=delay),1)
   self.assertEqual(e.exception.seconds,expected)
 def test_real_media_errors_are_still_errors(self):
  with self.assertRaises(ValueError):require_media_success(dict(ok=False,message='File corrupt'),1)
  require_media_success(dict(ok=True),0)
 def test_sorting_estimate_does_not_override_publication_limit(self):
  run=dict(origin='watch:id',complete=True,decode='passed',layout='stack',captions=True)
  out=compute('clip',dict(short=True,duration=30),'Streamer | Good moment | GTA6',run,dict(score=50,kind='hype',game='GTA VI',viewers=100000))
  self.assertEqual(out['score'],39);self.assertGreater(out['estimate'],39);self.assertTrue(out['limited'])
