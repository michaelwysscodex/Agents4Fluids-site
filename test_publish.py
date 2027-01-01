"""End-to-end Git test, restricted to a temporary local remote."""
import contextlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import community
from test_scientific import example


class GitPipeline(unittest.TestCase):
    def test_publish_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", *args], text=True).strip()

            git("init", "-q", "-b", "community", "remote")
            Path("remote/community.json").write_text('{"entries":[]}')
            git("-C", "remote", "add", ".")
            git("-C", "remote", "commit", "-qm", "empty")
            git("-C", "remote", "switch", "--quiet", "--orphan", "gh-pages")
            Path("remote/index.html").write_text('const data={"sources":[{"doi":"10.1234/old"}]};')
            git("-C", "remote", "add", ".")
            git("-C", "remote", "commit", "-qm", "site")
            git("clone", "-q", "-b", "community", "--depth=1", Path("remote").resolve().as_uri(), "collection")
            issue = {"state":"open", "number":84, "title":"[Paper] 10.1234/test",
                     "user":{"type":"User","id":7,"login":"Alice"}, "body":json.dumps(example())}
            def lookup(doi):
                return {"DOI":doi,"title":["Heat capacity of H₂O"],"author":[{"family":"Smith"}],
                        "published":{"date-parts":[[2020]]}}
            status, record = community.screen(issue, lookup=lookup)
            self.assertEqual(status, "ready")
            with patch("community.gh", return_value=issue):
                self.assertEqual(community.publish(record, issue), "accepted")
                self.assertEqual(community.publish(record, issue), "frozen")
                self.assertEqual(community.publish(record, dict(issue, body="edited")), "superseded")
            index = json.loads(git("-C","remote","show","community:community.json"))
            entry, = index["entries"]
            self.assertEqual(entry["contributor"], "alice")
            self.assertEqual(entry["observations"], 2)
            self.assertEqual(json.loads(git("-C","remote","show","community:"+entry["record"])),record)
