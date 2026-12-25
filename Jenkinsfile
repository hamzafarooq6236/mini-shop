def SERVICES = ['frontend', 'product-service', 'order-service']

pipeline {
    agent any

    triggers {
        githubPush() // started by the GitHub webhook
    }

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 3, unit: 'HOURS')
        buildDiscarder(logRotator(numToKeepStr: '15'))
    }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '15',
               description: 'How long the app, Prometheus and Grafana stay up before cleanup')
        string(name: 'REGISTRY', defaultValue: '',
               description: 'Leave empty for DockerHub, or give another registry, e.g. http://192.168.49.1:5000')
    }

    environment {
        DOCKERHUB = credentials('dockerhub') // sets DOCKERHUB_USR and DOCKERHUB_PSW
    }

    stages {
        stage('Code Fetch') {
            steps {
                script {
                    def scmInfo = checkout scm
                    env.TAG = "${env.BUILD_NUMBER}-${scmInfo.GIT_COMMIT.take(7)}"
                    env.PREFIX = params.REGISTRY
                        ? "${params.REGISTRY.replaceFirst('https?://', '')}/${env.DOCKERHUB_USR}"
                        : env.DOCKERHUB_USR
                    echo """
                        |Repository:      ${scmInfo.GIT_URL}
                        |Branch:          ${scmInfo.GIT_BRANCH}
                        |Commit:          ${scmInfo.GIT_COMMIT}
                        |Checkout status: ${currentBuild.currentResult}
                        |Image tag:       ${env.TAG}""".stripMargin()
                }
                sh 'git log -1 --stat && git status'
            }
        }

        stage('Code Build') {
            matrix {
                axes {
                    axis {
                        name 'SERVICE'
                        values 'frontend', 'product-service', 'order-service'
                    }
                }
                agent {
                    docker {
                        image 'python:3.12-slim'
                        reuseNode true
                    }
                }
                stages {
                    stage('Build service') {
                        steps {
                            dir("services/${SERVICE}") {
                                sh '''
                                    rm -rf .venv
                                    python -m venv .venv
                                    .venv/bin/pip install --no-cache-dir --disable-pip-version-check -r requirements-dev.txt
                                    .venv/bin/pip check
                                    .venv/bin/python -m compileall -q app.py
                                '''
                            }
                        }
                    }
                }
            }
        }

        stage('Unit Tests') {
            matrix {
                axes {
                    axis {
                        name 'SERVICE'
                        values 'frontend', 'product-service', 'order-service'
                    }
                }
                agent {
                    docker {
                        image 'python:3.12-slim'
                        reuseNode true
                    }
                }
                stages {
                    stage('Test service') {
                        steps {
                            dir("services/${SERVICE}") {
                                sh '.venv/bin/python -m pytest -v -o junit_suite_name=$SERVICE --junitxml=reports/unit.xml'
                            }
                        }
                        post {
                            always {
                                junit "services/${SERVICE}/reports/unit.xml"
                            }
                        }
                    }
                }
            }
        }

        stage('Docker Images') {
            steps {
                script {
                    docker.withRegistry(params.REGISTRY, 'dockerhub') {
                        SERVICES.each { service ->
                            def image = docker.build("${env.DOCKERHUB_USR}/shop-${service}:${env.TAG}",
                                "--build-arg APP_VERSION=${env.TAG} services/${service}")
                            image.push()
                        }
                        // A second frontend version, used later to demonstrate a rolling update.
                        docker.build("${env.DOCKERHUB_USR}/shop-frontend:${env.TAG}-v2",
                            "--build-arg APP_VERSION=${env.TAG}-v2 services/frontend").push()
                    }
                }
                sh 'docker images | grep shop-'
            }
        }

        stage('Functional Tests') {
            steps {
                sh 'rm -rf reports && docker compose -p shop-test --profile test up -d --no-build --wait --wait-timeout 180'
                script {
                    docker.image('python:3.12-slim').inside('--network shop-test_default') {
                        sh '''
                            python -m venv .venv-functional
                            .venv-functional/bin/pip install --no-cache-dir --disable-pip-version-check -q -r tests/functional/requirements.txt
                            .venv-functional/bin/python -m pytest tests/functional -v -p no:cacheprovider \
                                --junitxml=reports/functional/results.xml \
                                --html=reports/functional/index.html --self-contained-html
                        '''
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/functional/results.xml'
                    publishHTML(target: [reportName: 'Functional Test Report', reportDir: 'reports/functional',
                                         reportFiles: 'index.html', keepAll: true, alwaysLinkToLastBuild: true,
                                         allowMissing: true])
                    archiveArtifacts artifacts: 'reports/functional/screenshots/*.png', allowEmptyArchive: true
                }
                unsuccessful {
                    sh 'docker compose -p shop-test --profile test logs --no-color --tail 100'
                }
                success {
                    script {
                        // Only images that passed every test become "latest".
                        docker.withRegistry(params.REGISTRY, 'dockerhub') {
                            SERVICES.each { docker.image("${env.DOCKERHUB_USR}/shop-${it}:${env.TAG}").push('latest') }
                        }
                    }
                }
                cleanup {
                    sh 'docker compose -p shop-test --profile test down -v'
                }
            }
        }

        stage('Kubernetes Deployment') {
            stages {
                stage('Start Minikube') {
                    steps { sh 'scripts/minikube-up.sh' }
                }
                stage('Deploy Application') {
                    steps { sh 'scripts/deploy.sh' }
                }
                stage('Verify Services') {
                    steps { sh 'scripts/verify.sh' }
                }
                stage('Fault Recovery') {
                    steps { sh 'scripts/fault-test.sh' }
                }
                stage('Rolling Update') {
                    steps { sh 'NEW_TAG=$TAG-v2 scripts/rolling-update.sh' }
                }
            }
        }

        stage('Prometheus and Grafana') {
            steps { sh 'scripts/deploy-monitoring.sh' }
        }

        stage('Load Test and Autoscaling') {
            steps { sh 'scripts/load-test.sh' }
        }

        stage('Cleanup') {
            steps {
                echo "Application and dashboards stay up for ${params.CLEANUP_DELAY_MINUTES} minutes"
                sleep time: params.CLEANUP_DELAY_MINUTES.toInteger(), unit: 'MINUTES'
                sh 'scripts/cleanup.sh'
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'results/**', allowEmptyArchive: true
        }
        unsuccessful {
            // Record why it failed, then leave nothing running.
            sh '''
                if minikube status >/dev/null 2>&1; then
                    kubectl -n shop get pods,hpa,events || true
                    kubectl -n monitoring get pods || true
                fi
                [ ! -x scripts/cleanup.sh ] || scripts/cleanup.sh
            '''
        }
    }
}
