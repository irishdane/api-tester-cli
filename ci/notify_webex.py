"""Post the Jenkins build result to a Webex room.

Jenkins runs: python ci/notify_webex.py SUCCESS
Needs WEBEX_TOKEN and WEBEX_ROOM_ID as environment variables.
"""

import os
import subprocess
import sys

import requests

WEBEX_URL = "https://webexapis.com/v1/messages"


def git_log(fmt: str) -> str:
    """Read one detail of the latest commit, e.g. %an for the author's name."""
    result = subprocess.run(["git", "log", "-1", f"--format={fmt}"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    return result.stdout.strip() or "unknown"


def build_message(status: str, env, author: str, subject: str) -> str:
    result = "✅ Build passed" if status == "SUCCESS" else "❌ Build failed"
    lines = [
        f"{result}: {env.get('JOB_NAME', 'api-tester-cli')} #{env.get('BUILD_NUMBER', '?')}",
        f"Commit by {author}: {subject}",
    ]
    if env.get("BUILD_URL"):
        lines.append(env["BUILD_URL"])
    return "\n".join(lines)


def send_message(token: str, room_id: str, text: str) -> None:
    response = requests.post(WEBEX_URL, headers={"Authorization": f"Bearer {token}"},
                             json={"roomId": room_id, "text": text}, timeout=10)
    response.raise_for_status()


def main(argv) -> int:
    if len(argv) != 1 or argv[0] not in ("SUCCESS", "FAILURE"):
        print("Usage: python ci/notify_webex.py SUCCESS|FAILURE")
        return 2
    token, room_id = os.environ.get("WEBEX_TOKEN"), os.environ.get("WEBEX_ROOM_ID")
    if not token or not room_id:
        print("Webex message skipped: WEBEX_TOKEN or WEBEX_ROOM_ID is not set.")
        return 0
    try:
        send_message(token, room_id, build_message(argv[0], os.environ, git_log("%an"), git_log("%s")))
    except requests.exceptions.RequestException as exc:
        print(f"Webex message failed: {exc}")
        return 1
    print("Webex message sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
