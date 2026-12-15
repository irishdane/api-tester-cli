# Jenkins and Webex setup

## 1. Install Jenkins

1. Install a Java version listed as supported on https://www.jenkins.io/doc/book/platform-information/support-policy-java/
2. Install Jenkins from https://www.jenkins.io/download/ and open http://localhost:8080
3. Choose **Install suggested plugins**, then create an admin user with a strong password.
4. Under **Manage Jenkins > Plugins**, check that **Git**, **GitHub**, **Pipeline**, **JUnit** and
   **Credentials Binding** are installed.

Git and Python 3.9 or later must also be installed on the same computer.

**Windows:** Jenkins may run as a different Windows user that cannot find your Python. If *Set up Python* fails, go to
**Manage Jenkins > System > Global properties > Environment variables** and add `PYTHON_EXE` with the full path to
`python.exe`. The path must have no spaces, and the account that runs Jenkins must be able to open it.

## 2. Create the job

1. **New Item > Pipeline**, named `api-cli-tester`.
2. Tick **GitHub hook trigger for GITScm polling**.
3. Under **Pipeline**, choose **Pipeline script from SCM > Git**.
4. Repository URL: `https://github.com/irishdane/api-tester-cli.git`
5. Branch: `*/develop`. Script Path: `Jenkinsfile`.
6. Save, then click **Build Now** once. The first build also turns on the trigger in the Jenkinsfile.

## 3. Connect GitHub

GitHub cannot reach `localhost`. The GitHub CLI can receive push events and pass them to Jenkins, so Jenkins stays private:

```
gh extension install cli/gh-webhook
gh webhook forward --repo=irishdane/api-tester-cli --events=push --url=http://localhost:8080/github-webhook/
```

Sign in with `gh auth login` first, using an account with admin access to the repo. Keep the last slash in the URL.
Leave the command running during the demo. It creates a temporary webhook and stops forwarding when you press Ctrl+C.

This method is meant for testing. A permanent server would use **Settings > Webhooks** on GitHub with a public HTTPS
address and a webhook secret.

## 4. Webex messages (optional)

1. Create a bot at https://developer.webex.com/my-apps/new/bot and copy its token.
2. Add the bot to your team's Webex room.
3. Find the room's ID with the List Rooms page: https://developer.webex.com/docs/api/v1/rooms/list-rooms
   (use the bot's token).
4. In Jenkins, go to **Manage Jenkins > Credentials** and add two **Secret text** entries:
   - ID `webex-token`: the bot token
   - ID `webex-room-id`: the room ID

Never put the token in the code or in a screenshot. Without these entries, builds still run and skip the message.

## 5. Demo

1. Push a small commit to a branch and merge its pull request into `develop`.
2. Jenkins starts a build, runs the stages and posts the result to Webex.
3. Open the build to show the stages and the test report.
