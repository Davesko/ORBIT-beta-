import math
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import publish_hub as hub
import publish_learn as learn


class LearningEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(Path(self.tmp.name))
        self.addCleanup(self.s.db.close)
        hub.schema(self.s)
        self.a = hub.account_add(self.s, 'youtube')['id']
        self.now = time.time()
        self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,external_id,finished) VALUES('p','v','universe',?,'youtube','published','remote',?)", (self.a, self.now - 13 * 3600))
        self.s.db.commit()

    def history(self, views=10, fetched=None, **extra):
        learn._cache.clear()
        report = dict(fetched=self.now if fetched is None else fetched, items=[dict(id='remote', views=views)], **extra)
        with patch('publish_reach.read', return_value=report):
            return learn.history(self.s)

    def test_invalid_metrics_never_train_ranking(self):
        for value in (None, True, -1, float('nan'), float('inf'), '100'):
            with self.subTest(value=value):
                self.assertEqual(self.history(views=value)['n'], 0)
        self.assertEqual(self.history(views=0)['n'], 1)

    def test_measurement_must_be_fresh_and_taken_after_maturity(self):
        for stamp in (self.now - 7 * 3600, self.now - 2 * 3600, self.now + 3600):
            self.assertEqual(self.history(fetched=stamp)['n'], 0)
        self.assertEqual(self.history(error='quota unavailable')['n'], 0)
        self.assertEqual(self.history()['n'], 1)

    def test_duplicate_receipt_counts_once(self):
        self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,external_id,finished) SELECT 'duplicate',artifact,project,account,platform,status,external_id,finished FROM social_posts WHERE id='p'")
        self.s.db.commit()
        self.assertEqual(self.history()['n'], 1)
