// CI pipeline: runs on every push received from the GitHub webhook.
// Works on both Linux and Windows Jenkins agents.

def run(String cmd) {
    if (isUnix()) { sh cmd } else { bat cmd }
}

def venvPython() {
    return isUnix() ? '.venv/bin/python' : '.venv\\Scripts\\python.exe'
}

def notifyWebex(String status) {
    // A Webex problem must never change the build result
    try {
        withCredentials([
            string(credentialsId: 'webex-token', variable: 'WEBEX_TOKEN'),
            string(credentialsId: 'webex-room-id', variable: 'WEBEX_ROOM_ID')
        ]) {
            run("${venvPython()} ci/notify_webex.py ${status}")
        }
    } catch (err) {
        echo "Webex message not sent: ${err.message}"
    }
}

pipeline {
    agent any

    triggers {
        githubPush()   // needs the GitHub plugin + a webhook to <jenkins-url>/github-webhook/
    }

    options {
        timeout(time: 10, unit: 'MINUTES')
    }

    stages {
        stage('Checkout') {
            steps { checkout scm }
        }

        stage('Set up Python') {
            steps {
                script {
                    // Set PYTHON_EXE in Jenkins if the default command is not found
                    run("${env.PYTHON_EXE ?: (isUnix() ? 'python3' : 'py')} -m venv .venv")
                    run("${venvPython()} -m pip install --upgrade pip")
                    run("${venvPython()} -m pip install -r requirements.txt -r requirements-dev.txt")
                }
            }
        }

        stage('Lint') {
            steps {
                script { run("${venvPython()} -m flake8 api_tester ci tests") }
            }
        }

        stage('Unit tests') {
            steps {
                // Remove reports from earlier builds so only this build's tests are counted
                dir('test-reports') { deleteDir() }
                script { run("${venvPython()} -m xmlrunner discover -s tests -t . -o test-reports -v") }
            }
        }

        stage('Smoke test') {
            steps {
                // Make sure the CLI starts and prints its version
                script { run("${venvPython()} -m api_tester --version") }
            }
        }

        stage('Endpoint tests') {
            steps {
                // Uses a live API, so an outage marks this stage unstable without failing the build
                catchError(buildResult: 'SUCCESS', stageResult: 'UNSTABLE') {
                    script { run("${venvPython()} -m api_tester --suite examples/demo_suite.json") }
                }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'test-reports/*.xml'
        }
        success {
            echo "Build #${env.BUILD_NUMBER} passed: unit tests are green."
            script { notifyWebex('SUCCESS') }
        }
        failure {
            echo "Build #${env.BUILD_NUMBER} failed: check the Lint / Unit tests stage output."
            script { notifyWebex('FAILURE') }
        }
    }
}
