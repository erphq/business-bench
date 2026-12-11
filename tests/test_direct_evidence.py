"""Verify every public model result without API access or unredacted responses."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
import direct_extended
import direct_routes
import export_direct_pilot
import export_direct_routes

DATA = ROOT / "site/src/data"


class PublishedDirectStudy(unittest.TestCase):
    def test_subscription_ledger(self):
        export_direct_pilot.verify(export_direct_pilot.load((DATA / "direct-pilot.json").read_bytes()))

    def test_public_orchestrated_runs_match_the_task_and_route_manifests(self):
        for series, limit in [('frontier', 8192), ('extended', direct_extended.LIMIT)]:
            paths = sorted((DATA / series).glob('*.json'))
            with patch.object(direct_routes, 'MAX_TOKENS', limit):
                for path in paths:
                    with self.subTest(path=path):
                        public = export_direct_routes.load(path.read_bytes())
                        self.assertEqual(public['cells'], [path.stem])
                        self.assertEqual(public.get('max_tokens', 8192), limit)
                        if series == 'extended':
                            self.assertIn(path.stem, direct_extended.CELLS)
                            self.assertTrue((DATA / 'frontier' / path.name).is_file())
                        export_direct_routes.verify(public)
