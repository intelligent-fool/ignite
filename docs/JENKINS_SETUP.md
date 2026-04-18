# IGNITE Jenkins Integration Guide

This guide explains how to set up Jenkins for running IGNITE jobs in the background with email notifications.

## Prerequisites

- Windows 10/11
- Python 3.11+
- Jenkins (see installation below)
- SMTP access for email notifications

---

## Part 1: Install Jenkins (Native Windows)

### Step 1: Install Java

Jenkins requires Java 11 or 17:

```powershell
# Option A: Download from Microsoft (Recommended)
winget install Microsoft.OpenJDK.17

# Option B: Download from https://adoptium.net/
```

Verify installation:
```powershell
java -version
```

### Step 2: Install Jenkins

**Option A: Windows Installer (Easiest)**

1. Download from: https://www.jenkins.io/download/
2. Run the MSI installer
3. Follow installation wizard
4. Jenkins will run as a Windows service on port 8080

**Option B: WAR File (Portable)**

```powershell
# Download Jenkins WAR
Invoke-WebRequest -Uri "https://get.jenkins.io/war-stable/latest/jenkins.war" -OutFile "jenkins.war"

# Run Jenkins
java -jar jenkins.war --httpPort=8080
```

### Step 3: Initial Setup

1. Open http://localhost:8080
2. Get initial admin password:
   ```powershell
   # If installed as service:
   Get-Content "C:\ProgramData\Jenkins\.jenkins\secrets\initialAdminPassword"
   
   # If running WAR:
   Get-Content "$HOME\.jenkins\secrets\initialAdminPassword"
   ```
3. Install suggested plugins
4. Create admin user (e.g., `admin` / `Giri@1234`)

---

## Part 2: Configure Jenkins

### Install Required Plugins

Go to **Manage Jenkins > Plugins > Available plugins** and install:

1. **Pipeline** - For Jenkinsfile support
2. **Email Extension Plugin** - For email notifications
3. **Pipeline Utility Steps** - For JSON parsing
4. **Build User Vars Plugin** - To get user email

### Configure Email

Go to **Manage Jenkins > System > Extended E-mail Notification**:

| Setting | Value |
|---------|-------|
| SMTP Server | `smtp.nokia.com` (or your SMTP) |
| SMTP Port | `25` (or `587` for TLS) |
| Default Recipients | `$BUILD_USER_EMAIL` |
| Default Subject | `[IGNITE] $PROJECT_NAME - Build #$BUILD_NUMBER - $BUILD_STATUS` |
| Default Content Type | HTML |

For Gmail/personal SMTP with authentication:
| Setting | Value |
|---------|-------|
| SMTP Server | `smtp.gmail.com` |
| Use TLS | Yes |
| SMTP Port | `587` |
| User Name | Your email |
| Password | App password |

### Configure Credentials

Go to **Manage Jenkins > Credentials > System > Global credentials**:

1. Add credentials for device access (optional):
   - Kind: Username with password
   - ID: `device-admin-creds`
   - Username: `admin`
   - Password: `admin123`

---

## Part 3: Create IGNITE Pipeline Job

### Step 1: Create Pipeline Job

1. Click **New Item**
2. Enter name: `IGNITE-Device-Turnup`
3. Select **Pipeline**
4. Click OK

### Step 2: Configure Pipeline

In the job configuration:

**General:**
- Check "This project is parameterized" (parameters are defined in Jenkinsfile)

**Pipeline:**
- Definition: `Pipeline script from SCM`
- SCM: Git
- Repository URL: `file:///C:/Users/gradhakr/Python Projects/IGNITE` (or your git repo URL)
- Script Path: `Jenkinsfile`

Or use "Pipeline script" and paste the Jenkinsfile content directly.

### Step 3: Save and Build

1. Click **Save**
2. Click **Build with Parameters**
3. Fill in parameters:
   - JOB_TYPE: `prechecks`
   - DEVICE_IP: `135.249.102.199`
   - etc.
4. Click **Build**

---

## Part 4: Using IGNITE with Jenkins

### Run Prechecks Job

```
JOB_TYPE: prechecks
DEVICE_IP: 135.249.102.199
DEVICE_PORT: 922
NOTIFY_EMAIL: giridhar.radhakrishnan@nokia.com
```

### Run GICI Debug Job

```
JOB_TYPE: gici_debug
DEVICE_IP: 135.249.102.199
ENABLE_GICI_FALLBACK: true
GICI_TYPE: nt-a-core1
TERMINAL_SERVER_IP: 135.249.59.221
TERMINAL_SERVER_PORT: 23
GICI_LINE_NUMBER: 2
NOTIFY_EMAIL: giridhar.radhakrishnan@nokia.com
```

### Run Full Workflow

```
JOB_TYPE: full_workflow
DEVICE_IP: 135.249.102.199
IMAGE_URL: ftp://server/images/factory.tim
NOTIFY_EMAIL: giridhar.radhakrishnan@nokia.com
```

---

## Part 5: Background Jobs via IGNITE API (Without Jenkins)

If you prefer not to use Jenkins, IGNITE has built-in background job support:

### Submit Async Job

```powershell
# Start server (if not running)
cd "C:\Users\gradhakr\Python Projects\IGNITE\backend"
python app.py

# Submit GICI debug job
$body = @{
    device_ip = "135.249.102.199"
    console_type = "telnet"
    gici_type = "nt-a-core1"
    terminal_server_ip = "135.249.59.221"
    terminal_server_port = 23
    line_number = 2
    notify_email = "giridhar.radhakrishnan@nokia.com"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:5000/api/gici/comprehensive-debug/async" `
    -Method POST -ContentType "application/json" -Body $body
```

Response:
```json
{
  "success": true,
  "job_id": "abc12345",
  "status_url": "/api/jobs/abc12345"
}
```

### Check Job Status

```powershell
Invoke-RestMethod -Uri "http://localhost:5000/api/jobs/abc12345"
```

### List All Jobs

```powershell
Invoke-RestMethod -Uri "http://localhost:5000/api/jobs"
```

### Configure Email Notifications

```powershell
$emailConfig = @{
    smtp_server = "smtp.nokia.com"
    smtp_port = 25
    use_tls = $false
    from_address = "ignite-noreply@nokia.com"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:5000/api/jobs/email-config" `
    -Method POST -ContentType "application/json" -Body $emailConfig
```

---

## Part 6: Scheduling Jobs

### Jenkins Scheduled Builds

1. In job configuration, add **Build Triggers**
2. Check "Build periodically"
3. Use cron syntax:
   ```
   # Every day at 6 AM
   0 6 * * *
   
   # Every Monday at 8 AM
   0 8 * * 1
   
   # Every 4 hours
   H */4 * * *
   ```

### Windows Task Scheduler (Alternative)

Create a scheduled task to run IGNITE:

```powershell
# Create IGNITE scheduled task
$action = New-ScheduledTaskAction -Execute "powershell" -Argument @"
cd 'C:\Users\gradhakr\Python Projects\IGNITE\backend'
python app.py &
Start-Sleep -Seconds 5
Invoke-RestMethod -Uri 'http://localhost:5000/api/prechecks/full/async' -Method POST -ContentType 'application/json' -Body '{"device_ip":"135.249.102.199","notify_email":"giridhar.radhakrishnan@nokia.com"}'
"@

$trigger = New-ScheduledTaskTrigger -Daily -At "06:00"

Register-ScheduledTask -TaskName "IGNITE Daily Prechecks" -Action $action -Trigger $trigger
```

---

## Troubleshooting

### Jenkins can't find Python

Add Python to Jenkins PATH:
1. Manage Jenkins > System > Global properties
2. Check "Environment variables"
3. Add: `PATH` = `C:\Users\gradhakr\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0;$PATH`

### Email not sending

1. Check SMTP settings in Jenkins
2. Try sending a test email: Manage Jenkins > System > Test configuration
3. Check firewall allows outbound SMTP (port 25/587)

### Job hangs/timeout

Increase timeout in Jenkinsfile:
```groovy
waitForJobCompletion(env.JOB_ID, 60)  // 60 minutes
```

Or increase GICI timeouts in config:
```powershell
$body = @{
    timeout = 120  # 2 minutes per operation
} | ConvertTo-Json
```

---

## Quick Reference: API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/jobs` | GET | List all jobs |
| `/api/jobs/<id>` | GET | Get job status |
| `/api/jobs/<id>/cancel` | POST | Cancel pending job |
| `/api/jobs/email-config` | POST | Configure email |
| `/api/prechecks/full/async` | POST | Run prechecks (background) |
| `/api/gici/comprehensive-debug/async` | POST | Run GICI debug (background) |
| `/api/workflow/execute/async` | POST | Run full workflow (background) |
