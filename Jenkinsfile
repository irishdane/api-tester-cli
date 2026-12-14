// CI pipeline: runs on every push received from the GitHub webhook.
// Works on both Linux and Windows Jenkins agents.

def run(String cmd) {
    if (isUnix()) { sh cmd } else { bat cmd }
}

def venvPython() {
    return isUnix() ? '.venv/bin/python' : '.venv\\Scripts\\python.exe'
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
                    run(isUnix() ? 'python3 -m venv .venv' : 'py -m venv .venv')
                    run("${venvPython()} -m pip install --upgrade pip")
                    run("${venvPython()} -m pip install -r requirements.txt -r requirements-dev.txt")
                }
            }
        }

        stage('Lint') {
            steps {
                script { run("${venvPython()} -m flake8 api_tester tests") }
            }
        }

        stage('Unit tests') {
            steps {
                script { run("${venvPython()} -m xmlrunner discover -s tests -t . -o test-reports -v") }
            }
        }

        stage('Smoke test') {
            steps {
                // Make sure the CLI starts and prints its version
                script { run("${venvPython()} -m api_tester --version") }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'test-reports/*.xml'
        }
        success {
            echo "Build #${env.BUILD_NUMBER} passed: all tests green."
        }
        failure {
            echo "Build #${env.BUILD_NUMBER} failed: check the Lint / Unit tests stage output."
        }
    }
}
