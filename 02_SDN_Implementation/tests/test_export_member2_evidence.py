import tempfile
import unittest
import json
from pathlib import Path
from scripts.export_member2_evidence import export

class TestEvidence(unittest.TestCase):
    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'probe_results.json').write_text(json.dumps({'loss_percent':0,'throughput':None,'status':'FAIL'}))
            out=root/'metrics.csv'; self.assertEqual(export(root,out),2)
            self.assertIn('loss_percent,0',out.read_text()); self.assertNotIn('throughput',out.read_text())
