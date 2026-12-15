# Interactive CLI for REST API Testing

A Python command-line tool for testing REST API endpoints over HTTPS. Type in a method and URL, and the tool sends the request, works out whether the response is JSON, XML or plain text, checks it for problems, and shows the result as color-coded tables in your terminal.

IT26210 (DEVASC) final project.

## Features

- **Methods:** GET, POST, PUT, PATCH and DELETE, with custom headers, a JSON body and a bearer token
- **Secure by default:** HTTPS with SSL certificate verification, a 10-second timeout, and tokens masked in the saved history
- **Response parsing:** JSON, XML and text, chosen from `Content-Type`. Mislabelled bodies are detected, and XML is parsed safely with `defusedxml`
- **Validation:** each response gets a PASS, WARN or FAIL verdict based on the status code class, response time, body validity and network errors (timeout, SSL, DNS)
- **Colored output:** built with [`rich`](https://rich.readthedocs.io/): a summary table, a checks panel, a headers table and a syntax-highlighted body
- **Three modes:** an interactive menu, a single command, or a file of endpoint tests
- **Endpoint test mode:** checks real endpoints against expected results, run as Python unit tests
- **History:** the last 50 requests are saved, and any response can be exported to `.json`
- **Testing and CI:** a `unittest` suite with mocked HTTP calls, and a Jenkins pipeline triggered by a GitHub webhook

## Installation

Requires Python 3.9 or later.

```bash
git clone https://github.com/<your-org>/<your-repo>.git
cd <your-repo>
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

### Interactive menu

```bash
python -m api_tester
```

```
1 Send a request   2 Sample endpoints   3 History   4 Export last response   5 Run a test file   0 Exit
```

### Single command

```bash
# GET (the method is optional for GET)
python -m api_tester https://jsonplaceholder.typicode.com/posts/1

# POST with a JSON body and a header
python -m api_tester POST https://jsonplaceholder.typicode.com/posts -d "{\"title\": \"hello\"}" -H "X-Demo: 1"

# XML response
python -m api_tester GET https://httpbin.org/xml

# Error handling
python -m api_tester GET https://httpbin.org/status/404
python -m api_tester GET https://httpbin.org/delay/15 --timeout 3
python -m api_tester GET https://expired.badssl.com/

# Authenticated request (keep the token out of your shell history)
# PowerShell. The token is only sent over HTTPS to the host you name.
$env:API_TESTER_TOKEN="<your-token>"
$env:API_TESTER_TOKEN_HOST="api.github.com"
python -m api_tester GET https://api.github.com/user
```

### Endpoint test mode

```bash
python -m api_tester --suite examples/demo_suite.json      # all tests pass
python -m api_tester --suite examples/failing_suite.json   # two tests fail on purpose
```

Each test needs a `path` (added to `base_url`) or a full `url`, and at least one expected result:

```json
{
  "name": "My API checks",
  "base_url": "https://jsonplaceholder.typicode.com",
  "tests": [
    {"name": "Get a user", "path": "/users/1", "expect": {"status": 200, "has": ["address.city"], "equals": {"id": 1}}}
  ]
}
```

| `expect` key | Checks that |
| --- | --- |
| `status` | the status code matches |
| `format` | the body is `json`, `xml`, `text` or `empty` |
| `max_ms` | the response is not slower than this |
| `has` | these JSON fields exist (dots go deeper, e.g. `address.city`) |
| `equals` | these JSON fields have exact values |

Tests can also set `method`, `headers` and `body`. Write a secret header as `"Bearer ${MY_TOKEN}"` to read it from an
environment variable. Only run test files you trust, because they choose where requests are sent.

### Options

| Option | Meaning |
| --- | --- |
| `-H "Key: Value"` | Add a header (you can repeat it) |
| `-d '{"a": 1}'` | Send a JSON body |
| `--token TOKEN` | Bearer token (or set `API_TESTER_TOKEN` and `API_TESTER_TOKEN_HOST`) |
| `--suite FILE` | Run the endpoint tests in a JSON file |
| `--timeout N` | Timeout in seconds (default 10) |
| `--insecure` | Skip SSL verification (lab use only) |
| `--no-headers` | Hide the response headers table |

Exit codes: `0` means PASS or WARN, `1` means FAIL or a failed test, `2` means bad arguments or a bad test file.

## Project structure

```
api_tester/
  cli.py        # interactive menu + argument parsing             (Lead Python Developer)
  client.py     # sends requests over HTTPS, catches network errors (Lead Python Developer)
  parsers.py    # JSON / XML / text parsing                         (Parsing & UI Developer)
  formatter.py  # rich tables, colors, syntax highlighting          (Parsing & UI Developer)
  history.py    # history file, token masking, export               (Parsing & UI Developer)
  suite.py      # runs a file of endpoint tests as unit tests
  validator.py  # PASS / WARN / FAIL rules                          (QA & Testing Engineer)
examples/       # sample test files
tests/          # unittest suite (all HTTP calls mocked)            (QA & Testing Engineer)
Jenkinsfile     # CI pipeline                                       (Scrum Leader / DevOps)
```

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m flake8 api_tester tests
```

The tests mock every HTTP call, so they run offline in about a second.

## CI/CD with Jenkins

1. Install Jenkins, along with the **Git**, **GitHub**, **Pipeline** and **JUnit** plugins.
2. Create a **Pipeline** job and choose *Pipeline script from SCM*. Point it at this repository and set the script path to `Jenkinsfile`.
3. In the job settings, tick **GitHub hook trigger for GITScm polling**.
4. In GitHub, go to **Settings → Webhooks → Add webhook**:
   - Payload URL: `https://<your-jenkins-url>/github-webhook/`
   - Content type: `application/json`, and choose the *Just the push event* option
   - If Jenkins runs on your laptop, expose it with a tunnel such as `ngrok http 8080` and use the ngrok URL.
5. Push a commit. Jenkins then runs these stages: **Checkout → Set up Python → Lint → Unit tests → Smoke test**, and publishes the test report.

## Team workflow

- **Branches:** `main` (release), `develop` (integration) and `feature/<story-id>-<name>`
- **Pull requests:** every PR into `develop` needs 1 approving review and a green Jenkins build
- **Board:** user stories are tracked on GitHub Projects (Backlog → To Do → In Progress → In Review → Done)

## Team

| Member | Role |
| --- | --- |
| [Member 1] | Scrum Leader / DevOps (Jenkins CI/CD) |
| [Member 2] | Recorder / QA and Testing Engineer |
| [Member 3] | Lead Python Developer |
| [Member 4] | Parsing and UI Developer |

## Limitations

The tool supports REST/HTTP only (no GraphQL, SOAP or WebSockets). It sends one request at a time, so it can't be used for load testing. OAuth 2.0 flows are not supported. The history file is stored unencrypted, although known secret headers and URL parameters in it are masked. Response bodies are exported as they are.
