/**
 * IGNITE Jenkins Pipeline
 * 
 * This pipeline runs IGNITE device turn-up workflows as Jenkins jobs.
 * Email notifications are sent to the user after each build.
 * 
 * Prerequisites:
 * - Jenkins with Pipeline plugin
 * - Email Extension Plugin configured
 * - Python 3.11+ on Jenkins agent
 */

pipeline {
    agent any
    
    parameters {
        choice(
            name: 'JOB_TYPE',
            choices: ['prechecks', 'gici_debug', 'factory_image', 'cto_config', 'full_workflow'],
            description: 'Type of IGNITE job to run'
        )
        string(
            name: 'DEVICE_IP',
            defaultValue: '',
            description: 'Target device IP address'
        )
        string(
            name: 'DEVICE_USERNAME',
            defaultValue: 'admin',
            description: 'Device SSH username'
        )
        password(
            name: 'DEVICE_PASSWORD',
            defaultValue: 'admin',
            description: 'Device SSH password'
        )
        string(
            name: 'DEVICE_PORT',
            defaultValue: '22',
            description: 'SSH port (22 for regular, 922 for special)'
        )
        // GICI parameters
        booleanParam(
            name: 'ENABLE_GICI_FALLBACK',
            defaultValue: false,
            description: 'Enable GICI debug console fallback'
        )
        choice(
            name: 'GICI_TYPE',
            choices: ['nt-a-core1', 'nt-a-core0', 'nt-b-core1', 'nt-b-core0'],
            description: 'GICI console type'
        )
        string(
            name: 'TERMINAL_SERVER_IP',
            defaultValue: '',
            description: 'Terminal server IP for GICI'
        )
        string(
            name: 'TERMINAL_SERVER_PORT',
            defaultValue: '23',
            description: 'Terminal server port'
        )
        string(
            name: 'GICI_LINE_NUMBER',
            defaultValue: '2',
            description: 'Line number for telnet GICI (2=core1, 3=core0)'
        )
        // Software image parameters
        booleanParam(
            name: 'SKIP_IMAGE_OPERATION',
            defaultValue: false,
            description: 'Skip software download and proceed to Altiplano'
        )
        // Software download via NETCONF/CLI (new method)
        string(
            name: 'BUILD_URL',
            defaultValue: '',
            description: 'Software build URL (http://server/path/to/build)'
        )
        string(
            name: 'SW_NAME',
            defaultValue: '',
            description: 'Software revision name (e.g., L6GQAH62.599 or 2503.046)'
        )
        booleanParam(
            name: 'DEFAULT_DATASTORE',
            defaultValue: true,
            description: 'Clean configuration DB on activation'
        )
        booleanParam(
            name: 'VERIFY_ENABLE',
            defaultValue: false,
            description: 'Verify software signature after download'
        )
        string(
            name: 'NETCONF_USERNAME',
            defaultValue: 'admin',
            description: 'NETCONF/CLI username'
        )
        password(
            name: 'NETCONF_PASSWORD',
            defaultValue: 'admin',
            description: 'NETCONF/CLI password'
        )
        // Notification
        string(
            name: 'NOTIFY_EMAIL',
            defaultValue: '',
            description: 'Email address for notifications (leave empty for BUILD_USER_EMAIL)'
        )
    }
    
    environment {
        IGNITE_HOME = "${WORKSPACE}"
        PYTHON_PATH = "python"  // Adjust for your system
        IGNITE_API = "http://localhost:5000/api"
    }
    
    stages {
        stage('Setup') {
            steps {
                script {
                    // Validate required parameters
                    if (!params.DEVICE_IP?.trim()) {
                        error "DEVICE_IP is required"
                    }
                    
                    // Determine notification email
                    env.NOTIFICATION_EMAIL = params.NOTIFY_EMAIL?.trim() ?: 
                        (env.BUILD_USER_EMAIL ?: 'giridhar.radhakrishnan@nokia.com')
                    
                    echo "Job Type: ${params.JOB_TYPE}"
                    echo "Device IP: ${params.DEVICE_IP}"
                    echo "Notification Email: ${env.NOTIFICATION_EMAIL}"
                }
            }
        }
        
        stage('Start IGNITE Server') {
            steps {
                script {
                    // Check if server is already running
                    def serverRunning = false
                    try {
                        if (isUnix()) {
                            sh "curl -s http://localhost:5000/api/health > /dev/null"
                        } else {
                            bat "curl -s http://localhost:5000/api/health > nul 2>&1"
                        }
                        serverRunning = true
                        echo "IGNITE server is already running"
                    } catch (Exception e) {
                        echo "IGNITE server not running, starting..."
                    }
                    
                    if (!serverRunning) {
                        dir('backend') {
                            if (isUnix()) {
                                sh "nohup ${PYTHON_PATH} app.py > ../ignite_server.log 2>&1 &"
                            } else {
                                bat "start /B ${PYTHON_PATH} app.py > ..\\ignite_server.log 2>&1"
                            }
                        }
                        // Wait for server to start
                        sleep(time: 5, unit: 'SECONDS')
                    }
                }
            }
        }
        
        stage('Run IGNITE Job') {
            steps {
                script {
                    def requestBody = buildRequestBody()
                    def endpoint = getAsyncEndpoint(params.JOB_TYPE)
                    
                    echo "Submitting ${params.JOB_TYPE} job..."
                    echo "Request: ${requestBody}"
                    
                    // Submit async job
                    def response
                    if (isUnix()) {
                        response = sh(
                            script: """
                                curl -s -X POST "${IGNITE_API}${endpoint}" \
                                    -H "Content-Type: application/json" \
                                    -d '${requestBody}'
                            """,
                            returnStdout: true
                        ).trim()
                    } else {
                        // Windows - use PowerShell
                        def escapedBody = requestBody.replace('"', '\\"')
                        response = bat(
                            script: """
                                @echo off
                                powershell -Command "(Invoke-RestMethod -Uri '${IGNITE_API}${endpoint}' -Method POST -ContentType 'application/json' -Body '${escapedBody}') | ConvertTo-Json -Depth 10"
                            """,
                            returnStdout: true
                        ).trim()
                    }
                    
                    echo "Response: ${response}"
                    
                    def result = readJSON(text: response)
                    if (!result.success) {
                        error "Job submission failed: ${result.error}"
                    }
                    
                    env.JOB_ID = result.job_id
                    echo "Job submitted with ID: ${env.JOB_ID}"
                    
                    // Poll for completion
                    waitForJobCompletion(env.JOB_ID)
                }
            }
        }
        
        stage('Collect Results') {
            steps {
                script {
                    def response
                    if (isUnix()) {
                        response = sh(
                            script: "curl -s '${IGNITE_API}/jobs/${env.JOB_ID}'",
                            returnStdout: true
                        ).trim()
                    } else {
                        response = bat(
                            script: """
                                @echo off
                                powershell -Command "(Invoke-RestMethod -Uri '${IGNITE_API}/jobs/${env.JOB_ID}') | ConvertTo-Json -Depth 10"
                            """,
                            returnStdout: true
                        ).trim()
                    }
                    
                    def result = readJSON(text: response)
                    env.JOB_RESULT = response
                    env.JOB_STATUS = result.job?.status ?: 'unknown'
                    
                    // Save result to file
                    writeFile(file: 'ignite_result.json', text: response)
                    archiveArtifacts artifacts: 'ignite_result.json', fingerprint: true
                    
                    if (result.job?.status == 'failed') {
                        env.JOB_ERROR = result.job?.error ?: 'Unknown error'
                        error "IGNITE job failed: ${env.JOB_ERROR}"
                    }
                    
                    echo "Job completed successfully!"
                    echo "Result: ${env.JOB_RESULT}"
                }
            }
        }
    }
    
    post {
        always {
            script {
                // Clean up - optionally stop server
                echo "Build completed with status: ${currentBuild.result}"
            }
        }
        
        success {
            emailext(
                subject: "[IGNITE] ${params.JOB_TYPE} Success - ${params.DEVICE_IP}",
                body: '''
                    <html>
                    <body style="font-family: Arial, sans-serif;">
                        <div style="background: #27AE60; color: white; padding: 20px;">
                            <h1>IGNITE Job Completed Successfully</h1>
                        </div>
                        <div style="padding: 20px;">
                            <h2>Job Details</h2>
                            <table style="border-collapse: collapse; width: 100%;">
                                <tr><td><strong>Job Type:</strong></td><td>${JOB_TYPE}</td></tr>
                                <tr><td><strong>Device IP:</strong></td><td>${DEVICE_IP}</td></tr>
                                <tr><td><strong>Build Number:</strong></td><td>${BUILD_NUMBER}</td></tr>
                                <tr><td><strong>IGNITE Job ID:</strong></td><td>${JOB_ID}</td></tr>
                                <tr><td><strong>Duration:</strong></td><td>${currentBuild.durationString}</td></tr>
                            </table>
                            <h2>Result</h2>
                            <pre style="background: #f5f5f5; padding: 10px; overflow-x: auto;">${JOB_RESULT}</pre>
                            <p><a href="${BUILD_URL}">View Build</a></p>
                        </div>
                    </body>
                    </html>
                ''',
                mimeType: 'text/html',
                to: "${env.NOTIFICATION_EMAIL}"
            )
        }
        
        failure {
            emailext(
                subject: "[IGNITE] ${params.JOB_TYPE} Failed - ${params.DEVICE_IP}",
                body: '''
                    <html>
                    <body style="font-family: Arial, sans-serif;">
                        <div style="background: #E74C3C; color: white; padding: 20px;">
                            <h1>IGNITE Job Failed</h1>
                        </div>
                        <div style="padding: 20px;">
                            <h2>Job Details</h2>
                            <table style="border-collapse: collapse; width: 100%;">
                                <tr><td><strong>Job Type:</strong></td><td>${JOB_TYPE}</td></tr>
                                <tr><td><strong>Device IP:</strong></td><td>${DEVICE_IP}</td></tr>
                                <tr><td><strong>Build Number:</strong></td><td>${BUILD_NUMBER}</td></tr>
                                <tr><td><strong>IGNITE Job ID:</strong></td><td>${JOB_ID}</td></tr>
                            </table>
                            <h2>Error</h2>
                            <pre style="background: #fdf2f2; padding: 10px; color: #c0392b;">${JOB_ERROR}</pre>
                            <p><a href="${BUILD_URL}console">View Console Log</a></p>
                        </div>
                    </body>
                    </html>
                ''',
                mimeType: 'text/html',
                to: "${env.NOTIFICATION_EMAIL}"
            )
        }
    }
}

// Helper functions
def buildRequestBody() {
    def body = [
        device_ip: params.DEVICE_IP,
        username: params.DEVICE_USERNAME,
        password: params.DEVICE_PASSWORD,
        port: params.DEVICE_PORT.toInteger(),
        notify_email: env.NOTIFICATION_EMAIL
    ]
    
    if (params.ENABLE_GICI_FALLBACK && params.TERMINAL_SERVER_IP?.trim()) {
        if (params.JOB_TYPE == 'gici_debug') {
            body.console_type = 'telnet'
            body.gici_type = params.GICI_TYPE
            body.terminal_server_ip = params.TERMINAL_SERVER_IP
            body.terminal_server_port = params.TERMINAL_SERVER_PORT.toInteger()
            body.line_number = params.GICI_LINE_NUMBER.toInteger()
        } else {
            body.gici_config = [
                enabled: true,
                console_type: 'telnet',
                gici_type: params.GICI_TYPE,
                terminal_server_ip: params.TERMINAL_SERVER_IP,
                terminal_server_port: params.TERMINAL_SERVER_PORT.toInteger(),
                line_number: params.GICI_LINE_NUMBER.toInteger()
            ]
        }
    }
    
    // Software download workflow (via NETCONF/CLI)
    if (params.JOB_TYPE == 'factory_image') {
        if (params.SKIP_IMAGE_OPERATION) {
            body.skip_image_operation = true
        } else if (params.BUILD_URL?.trim() && params.SW_NAME?.trim()) {
            // Use new software download workflow
            body.build_url = params.BUILD_URL
            body.sw_name = params.SW_NAME
            body.default_datastore = params.DEFAULT_DATASTORE
            body.verify_enable = params.VERIFY_ENABLE
            body.prefer_netconf = true
            
            if (params.NETCONF_USERNAME?.trim()) {
                body.netconf_username = params.NETCONF_USERNAME
            }
            if (params.NETCONF_PASSWORD?.trim()) {
                body.netconf_password = params.NETCONF_PASSWORD
            }
        }
    }
    
    return groovy.json.JsonOutput.toJson(body)
}

def getAsyncEndpoint(jobType) {
    switch(jobType) {
        case 'prechecks':
            return '/prechecks/full/async'
        case 'gici_debug':
            return '/gici/comprehensive-debug/async'
        case 'factory_image':
            return '/software/download/async'
        case 'full_workflow':
            return '/workflow/execute/async'
        default:
            return '/workflow/execute/async'
    }
}

def waitForJobCompletion(jobId, maxWaitMinutes = 30) {
    def startTime = System.currentTimeMillis()
    def maxWaitMs = maxWaitMinutes * 60 * 1000
    
    while (true) {
        sleep(time: 10, unit: 'SECONDS')
        
        def response
        if (isUnix()) {
            response = sh(
                script: "curl -s '${IGNITE_API}/jobs/${jobId}'",
                returnStdout: true
            ).trim()
        } else {
            response = bat(
                script: """
                    @echo off
                    powershell -Command "(Invoke-RestMethod -Uri '${IGNITE_API}/jobs/${jobId}') | ConvertTo-Json -Depth 5"
                """,
                returnStdout: true
            ).trim()
        }
        
        def result = readJSON(text: response)
        def status = result.job?.status
        def progress = result.job?.progress ?: 0
        def message = result.job?.message ?: ''
        
        echo "Job ${jobId}: ${status} (${progress}%) - ${message}"
        
        if (status in ['completed', 'failed', 'cancelled']) {
            return result
        }
        
        if (System.currentTimeMillis() - startTime > maxWaitMs) {
            error "Job timed out after ${maxWaitMinutes} minutes"
        }
    }
}
