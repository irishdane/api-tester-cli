import io
import os
import unittest
from unittest.mock import patch

import requests

from ci.notify_webex import WEBEX_URL, build_message, main

ENV = {"WEBEX_TOKEN": "secret-token", "WEBEX_ROOM_ID": "room1", "JOB_NAME": "api-tester", "BUILD_NUMBER": "7",
       "BUILD_URL": "http://localhost:8080/job/7/"}


@patch("sys.stdout", new_callable=io.StringIO)
class TestNotify(unittest.TestCase):
    def test_message_names_build_and_committer(self, _):
        text = build_message("SUCCESS", ENV, "Ana", "Add parser")
        for expected in ("Build passed", "api-tester #7", "Commit by Ana: Add parser", ENV["BUILD_URL"]):
            self.assertIn(expected, text)
        self.assertIn("Build failed", build_message("FAILURE", ENV, "Ana", "x"))

    @patch("ci.notify_webex.git_log", return_value="Ana")
    @patch("ci.notify_webex.requests.post")
    def test_sends_to_the_room(self, mock_post, _git, out):
        with patch.dict(os.environ, ENV):
            self.assertEqual(main(["SUCCESS"]), 0)
        self.assertEqual(mock_post.call_args.args[0], WEBEX_URL)
        self.assertEqual(mock_post.call_args.kwargs["json"]["roomId"], "room1")
        self.assertEqual(mock_post.call_args.kwargs["headers"]["Authorization"], "Bearer secret-token")
        self.assertNotIn("secret-token", out.getvalue())

    @patch("ci.notify_webex.requests.post")
    def test_skipped_without_credentials(self, mock_post, out):
        with patch.dict(os.environ, {"WEBEX_TOKEN": "", "WEBEX_ROOM_ID": ""}):
            self.assertEqual(main(["SUCCESS"]), 0)
        mock_post.assert_not_called()
        self.assertIn("skipped", out.getvalue())

    @patch("ci.notify_webex.git_log", return_value="Ana")
    @patch("ci.notify_webex.requests.post", side_effect=requests.exceptions.ConnectionError("offline"))
    def test_webex_problem_is_reported(self, _post, _git, out):
        with patch.dict(os.environ, ENV):
            self.assertEqual(main(["FAILURE"]), 1)
        self.assertIn("failed", out.getvalue())


if __name__ == "__main__":
    unittest.main()
