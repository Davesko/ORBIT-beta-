"""The media subprocess must finish while its parent owns the model lease."""
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch
from inference_gate import lease


class VisionLeaseTests(unittest.TestCase):
    def test_child_does_not_wait_on_its_parent_model_lock(self):
        child = textwrap.dedent('''
            import sys,json
            from types import SimpleNamespace
            from pathlib import Path
            from unittest.mock import patch
            import connections,video_intelligence
            connections.ROOT=Path(sys.argv[1])
            frame=SimpleNamespace(shape=(90,160,3))
            cv=SimpleNamespace(resize=lambda *a:frame,imencode=lambda *a:(True,SimpleNamespace(tobytes=lambda:b'jpeg')),IMWRITE_JPEG_QUALITY=1)
            class Response:
                def __enter__(self):return self
                def __exit__(self,*a):pass
                def read(self,*a):return json.dumps(dict(done=True,message=dict(content=json.dumps(dict(frames=[dict(seconds=0,action='A visible action.',interest=.5)],summary='Visible action',content_type='gameplay'))))).encode()
            opener=SimpleNamespace(open=lambda *a,**kw:Response())
            with patch.dict(sys.modules,cv2=cv),patch('video_intelligence.sample_frames',return_value=[(0,frame)]),patch('reaction_framing.detect',return_value={}),patch('video_intelligence.urllib.request.build_opener',return_value=opener):
                result=video_intelligence.analyze_video(dict(source='fixture.mp4',models='models',vision_model='qwen3.5:4b',vision_port=11434,timestamps=[0]))
            assert result['analyzed_frames']==1
            print('child completed')
        ''')
        with tempfile.TemporaryDirectory() as root, lease(root):
            result = subprocess.run([sys.executable, '-c', child, root], cwd=str(Path(__file__).parent), capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('child completed', result.stdout)

    def test_focus_requests_one_image_and_reports_missing_decode(self):
        import json
        from types import SimpleNamespace
        import video_intelligence as vision
        frame=SimpleNamespace(shape=(90,160,3))
        cv=SimpleNamespace(resize=lambda *a:frame,imencode=lambda *a:(True,SimpleNamespace(tobytes=lambda:b'jpeg')),IMWRITE_JPEG_QUALITY=1)
        observed=[]
        def reply(request,timeout):
            from io import BytesIO
            msg=json.loads(request.data)['messages'][-1]
            times=json.loads(msg['content'].split(': ',1)[1])
            self.assertEqual((len(times),len(msg['images'])),(1,1))
            observed.extend(times)
            body=dict(frames=[dict(seconds=times[0],action='Visible gameplay')])
            return BytesIO(json.dumps(dict(done=True,message=dict(content=json.dumps(body)))).encode())
        with patch.dict(sys.modules,cv2=cv),patch.object(vision,'sample_frames',return_value=[(1,frame),(3,frame)]),patch('reaction_framing.detect',return_value={}),patch.object(vision.urllib.request,'build_opener',return_value=SimpleNamespace(open=reply)):
            report=vision.analyze_video(dict(source='clip',models='models',vision_port=11434,vision_model='qwen3.5:4b',analysis_mode='focus',timestamps=[1,2,3]))
        self.assertEqual(observed,[1,3])
        self.assertEqual(report['requested_frames'],3)
        self.assertTrue(report['partial'])

    def test_media_parent_keeps_exclusive_ownership(self):
        import media_tools
        with tempfile.TemporaryDirectory() as root:
            studio = type('Studio', (), dict(root=Path(root)))()
            def child(*args):
                from execution_queue import DeferredExecution
                probe = subprocess.run([sys.executable, '-c', 'from inference_gate import lease; import sys; from execution_queue import DeferredExecution\ntry:\n with lease(sys.argv[1]): print("unlocked")\nexcept DeferredExecution: print("locked")', root], cwd=str(Path(__file__).parent), capture_output=True, text=True, timeout=5)
                self.assertEqual(probe.stdout.strip(), 'locked', probe.stderr)
                return 'finished'
            with patch('media_tools._run_media_tool', side_effect=child):
                self.assertEqual(media_tools.run_media_tool(studio, {}, 'analyze_video', {}, 'job'), 'finished')
