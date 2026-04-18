# IGNITE - Intelligent Gateway Network Initialization and Turn-up Engine

A comprehensive device turn-up automation tool for Nokia Lightspan network device provisioning and configuration, with Nokia Altiplano AAC integration.

## Features

### Core Functionality
- **Prechecks**: Device reachability and accessibility validation with GICI fallback debugging
- **Software Management**: Check current version, factory image deployment, target software preparation
- **CTO Configuration**: Apply Config-To-Order templates based on deployment topology
- **Artifact Management**: Download artifacts from Nokia Artifactory and import to Altiplano AAC
- **Profile Management**: Create and associate profiles (NTP Server, Connector Port, OAM) to intent types
- **Intent Creation**: Create device-xx and device-config-xx intents in Altiplano
- **Software Upgrade**: Automated software upgrade via Altiplano *(coming soon)*
- **Full Workflow**: End-to-end automation tying all steps together *(coming soon)*

### User Interface
- **Visual Homepage**: Interactive workflow diagram showing the 7-step turn-up procedure
- **Dark Mode**: Optional dark theme with localStorage persistence
- **Responsive Sidebar**: Collapsible with hover tooltips
- **Real-time Progress**: Live monitoring of all operations
- **Job History**: Track and review past operations

## Supported Device Types

| Family | Device Types | Shelf Types |
|--------|-------------|-------------|
| **FX** | FANT-F, FANT-G, FANT-H, FANT-M | FX-4, FX-8, FX-16 |
| **MF** | LANT-A, LBNT-A, LMNT-A, LMNT-B, LMNT-C, LMNT-D | MF-2, MF-8, MF-14 |
| **SF** | SFMB-A, SFMB-B | SF-8 |
| **DF** | DFMB-C | DF-32 |

## Project Structure

```
IGNITE/
├── backend/
│   ├── app.py                  # Flask API server
│   ├── config/
│   │   └── settings.py         # Application settings
│   ├── modules/
│   │   ├── prechecks.py        # Device reachability & accessibility
│   │   ├── cli_ops.py          # CLI operations (factory image, CTO)
│   │   ├── altiplano.py        # Altiplano automation (Selenium)
│   │   ├── artifact_downloader.py  # Nokia Artifactory integration
│   │   ├── gici.py             # GICI debug console
│   │   ├── gici_debug.py       # GICI comprehensive debugging
│   │   ├── image_manager.py    # Image management
│   │   ├── software_manager.py # Software management
│   │   └── job_manager.py      # Background job management
│   └── artifacts/              # Downloaded artifacts storage
├── frontend/
│   ├── index.html              # Main UI with home page
│   ├── css/
│   │   └── styles.css          # Styling (includes dark mode)
│   └── js/
│       └── app.js              # Frontend logic
├── config/
│   ├── turnup_config.json      # Dynamic configuration
│   └── topology_templates/     # CTO templates (10+ topologies)
├── debug_outputs/              # GICI debug session outputs
├── job_outputs/                # Background job results
├── docs/
│   └── JENKINS_SETUP.md        # CI/CD documentation
└── skill.md                    # Execution guide
```

## Quick Start

1. Install dependencies:
   ```bash
   pip install -r backend/requirements.txt
   ```

2. Start the backend server:
   ```bash
   cd backend && python app.py
   ```

3. Open browser and navigate to `http://localhost:5000`

4. Click on the IGNITE logo or "Home" to see the workflow overview

## Configuration

Edit `config/turnup_config.json` to customize:
- Default image paths
- Artifact locations
- Altiplano server settings
- Deployment topologies

## Turn-up Workflow

The device turn-up procedure consists of 7 streamlined steps:

1. **Prechecks** - Verify device connectivity & SSH access
2. **Software Management** - Check & prepare device software
3. **CTO Configuration** - Apply base configurations
4. **Import Artifacts** - Device extensions & blueprints
5. **Create Profiles** - NTP, Connector Port, OAM profiles
6. **Associate Profiles** - Link profiles to intent types
7. **Create Intents** - Device and device-config intents

## Intent Types

| Intent Type | Purpose | Input Fields |
|-------------|---------|-------------|
| **device-xx** | Create device in Altiplano | Device Name, Type, Shelf Type, IP, Version, iHub Version, Boards |
| **device-config-xx** | Configure device settings | Device Name (from device-xx), NTP Server Profile |
| **uplink-connection** | Establish uplink connections | Device Name, Connector Profile (optional), Uplink Ports with L1 Profiles |

## Profile Types

| Profile | Purpose | Required For | Intent Type Mapping |
|---------|---------|--------------|---------------------|
| **NTP Server Profile** | NTP synchronization | All devices | `device-config-{family}` |
| **Connector Port Profile** | QSFP breakout/RS-FEC/TCA | FX family only | `uplink-connection` |
| **Device OAM Connectivity Account** | OAM credentials | All devices | `device-{family}` |

## Building Standalone Executable

You can build IGNITE as a standalone Windows executable that doesn't require Python to be installed on the target machine.

### Option 1: Using build script (Windows)
```batch
build.bat
```

### Option 2: Manual build
```bash
# Install build dependencies
pip install -r requirements-dev.txt

# Build executable (creates dist/IGNITE folder)
python build_exe.py

# OR build as single .exe file
python build_exe.py --single
```

### Distribution
- **Folder mode** (`--onedir`): Copy the entire `dist/IGNITE` folder to target machine
- **Single file** (`--onefile`): Just copy `dist/IGNITE.exe`

## UI Features

### Dark Mode
Toggle between light and dark themes using the sun/moon switch in the header. Your preference is saved automatically.

### Responsive Design
- Full sidebar at large screens (>1200px)
- Collapsed sidebar with tooltips at medium screens
- Minimum 60px sidebar at small screens

## Technology Stack

- **Backend**: Flask 2.x, Selenium WebDriver, Paramiko (SSH)
- **Frontend**: Vanilla HTML/CSS/JS, Font Awesome icons
- **Automation**: Chrome/ChromeDriver for Altiplano UI automation
- **Protocols**: SSH, SFTP, FTP, HTTPS, NETCONF

Run the executable and open http://localhost:5000 in your browser.

---

## Nokia Artifactory Integration

IGNITE downloads device artifacts directly from Nokia Artifactory.

### Supported Artifacts

| Artifact Type | Description | Example Path |
|---------------|-------------|--------------|
| **Shelf-NE** | Shelf device extension | `ls-fx`, `ls-mf`, `ls-sf`, `ls-df-cfxr-f` |
| **IHUB-NE** | IHUB device extension | `ihub-ne` |
| **Blueprint** | Device blueprint | `blueprint-downloader-ls-fx-{version}` |

### Device-Specific Blueprint Paths

| Device Type | Blueprint Path | Suffix |
|-------------|---------------|--------|
| FANT-* | `ls-fx` | `-1` |
| LANT-A, LBNT-A, LMNT-* | `ls-mf` | (none) |
| SFMB-* | `ls-sf` | (none) |
| DFMB-C | `ls-df-cfxr-f` | `-1` |

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/artifacts/urls` | POST | Get all artifact URLs for a device |
| `/api/artifacts/download` | POST | Download artifacts to local storage |
| `/api/artifacts/list-versions` | POST | List available versions |
| `/api/artifacts/blueprint-versions` | POST | List blueprint versions |
| `/api/artifacts/blueprint-url` | POST | Get specific blueprint URL |

### Example: Download Artifacts

```bash
curl -X POST http://localhost:5000/api/artifacts/download \
  -H "Content-Type: application/json" \
  -d '{
    "device_type": "DFMB-C",
    "shelf_type": "DF-32",
    "sw_version": "26.3",
    "download_shelf_ne": true,
    "download_ihub_ne": true,
    "download_blueprint": true
  }'
```

---

## Nokia Altiplano AAC Integration

IGNITE automates Nokia Altiplano Access Controller (AAC) operations using Selenium WebDriver.

### Prerequisites

```bash
pip install selenium webdriver-manager
```

Chrome browser must be installed on the system.

### AAC Sections Automated

| Section | Description |
|---------|-------------|
| **System Administration** | Import artifacts (blueprints, device-extensions) |
| **Profile Manager** | Create profiles and associate to intent-types |
| **Device Extensions** | Verify imported extensions |

### Features

| Operation | Description | Status |
|-----------|-------------|--------|
| **Import Artifacts** | Import device extensions and blueprints | ✅ Implemented |
| **Verify Imports** | Check Status=Deployed, CAPS field | ✅ Implemented |
| **Create NTP Profile** | NTP Server Profile with server configuration | ✅ Implemented |
| **Create Connector Port Profile** | For QSFP-capable devices (FX family) | ✅ Implemented |
| **Create OAM Profile** | Device OAM Connectivity Account Profile | ✅ Implemented |
| **Associate Profiles** | Link profiles to intent types | ✅ Implemented |
| **Create device-xx Intent** | Create device intent with boards config | ✅ Implemented |
| **Create device-config-xx Intent** | Configure device with NTP profile | ✅ Implemented |

### Import Artifacts Flow

1. Navigate to System Administration → Load Artifacts
2. Import **device extensions first** (shelf-ne, ihub-ne)
3. Import **blueprints** after extensions
4. Click "Ok" button after each import result
5. Verify imports in Device Extensions page

### Profile Creation Flow

1. Navigate to Profiles page
2. Search for profile type (e.g., "NTP Server Profile")
3. Click "Create Profile" icon
4. Fill profile form with specific element IDs
5. Click "Create" button
6. Navigate tree: Profile Type → Lightspan → User Profile → Version 1 → Associations
7. Select intent type checkboxes
8. Click "Associate" to confirm

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/altiplano/import-artifacts` | POST | Import artifacts to AAC |
| `/api/altiplano/create-profiles` | POST | Create and associate profiles |
| `/api/altiplano/status/<task_id>` | GET | Get task status |
| `/api/altiplano/progress/<task_id>` | GET | Get operation progress |

### Example: Import Artifacts

```bash
curl -X POST http://localhost:5000/api/altiplano/import-artifacts \
  -H "Content-Type: application/json" \
  -d '{
    "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
    "username": "admin",
    "password": "password",
    "artifacts_dir": "backend/artifacts/DFMB-C_DF-32_26.3",
    "headless": false
  }'
```

### Example: Create Profiles

```bash
curl -X POST http://localhost:5000/api/altiplano/create-profiles \
  -H "Content-Type: application/json" \
  -d '{
    "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
    "username": "admin",
    "password": "password",
    "device_type": "DFMB-C",
    "profile_config": {
      "ntp_server": {
        "name": "NTP-SERVER",
        "ntp_server_name": "ntp-server",
        "ntp_server_address": "10.131.211.254"
      },
      "oam_connectivity": {
        "name": "OAM-CONNECTIVITY",
        "oam_username": "admin",
        "oam_password": "admin"
      }
    },
    "headless": false
  }'
```

### UI Element IDs Used

#### NTP Server Profile Creation

| Field | Element ID |
|-------|------------|
| Profile Name | `createProfileName` |
| Add NTP Server | `ntp-servers_addNewCriteriaIconButton` |
| NTP Server Name | `ntp-server-profiles#ntp-server-profiles#ntp-servers#name-input` |
| NTP Server Address | `ntp-server-profiles#ntp-server-profiles#ntp-servers#address-input` |
| Burst Sync | `ntp-server-profiles#ntp-server-profiles#ntp-servers#iburst-checkboxInput` |
| Preferred | `ntp-server-profiles#ntp-server-profiles#ntp-servers#prefer-checkboxInput` |

#### Profile Association (Tree Navigation)

| Element | Selector |
|---------|----------|
| Search Input | `#tree_view_search_input` |
| Lightspan Toggle | `//button[@aria-label='Toggle Lightspan']` |
| Profile Toggle | `//button[@aria-label='Toggle {profile_name}']` |
| Version 1 | `//div[text()='Version 1']` |
| Associations | `//div[contains(text(), 'Associations')]` |
| Associate Button | `#associate_button` |
| Intent Checkbox | `//span[text()='{intent_type}']/ancestor::div[@role='row']//input[@type='checkbox']` |
| Confirm Button | `#btn_apply` |

### Response with Progress

```json
{
  "success": true,
  "task_id": "abc-123",
  "progress": {
    "operation": "create_profiles",
    "status": "completed",
    "current_step": 5,
    "total_steps": 5,
    "percentage": 100,
    "steps": [
      {"step_number": 1, "name": "Initialize browser and login", "status": "completed"},
      {"step_number": 2, "name": "Create NTP Server Profile", "status": "completed"},
      {"step_number": 3, "name": "Create Connector Port Profile", "status": "skipped"},
      {"step_number": 4, "name": "Create Device OAM Connectivity Account Profile", "status": "completed"},
      {"step_number": 5, "name": "Associate profiles to intent types", "status": "completed"}
    ]
  }
}
```

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.2.0 | 2026-04-05 | Intent Creation: device-xx (all families with boards config), device-config-xx (NTP profile), uplink-connection (ports with L1 profiles), results table with step-by-step status |
| 1.1.0 | 2026-03-26 | Profile Creation & Association: NTP Server, Connector Port, Device OAM with intent type mapping |
| 1.0.3 | 2026-03-25 | UI Enhancements: Dark mode, visual homepage with flowchart, responsive sidebar |
| 1.0.2 | 2026-03-22 | Artifact Import: Import device extensions and blueprints to Altiplano AAC |
| 1.0.1 | 2026-03-20 | Artifact Download: Nokia Artifactory integration for all device families |
| 1.0.0 | 2026-03-06 | Initial release: Prechecks, GICI debug, Software Mgmt, CTO Configuration |
