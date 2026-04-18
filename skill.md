# IGNITE - Device Turn-up Skill

## Skill Overview

**Name:** IGNITE - Device Turn-up Procedure  
**Version:** 1.2.0  
**Description:** Automated device turn-up procedure for Nokia Lightspan network device provisioning including prechecks, factory image deployment, CTO configuration, artifact management, profile creation/association, intent creation (device-xx, device-config-xx), and Altiplano integration.

---

## Implementation Status

| Feature | Status | Notes |
|---------|--------|-------|
| Prechecks | ✅ Complete | SSH/ping with GICI fallback |
| Software Management | ✅ Complete | Check version, factory image |
| CTO Configuration | ✅ Complete | 10+ topology templates |
| Artifact Download | ✅ Complete | Nokia Artifactory integration |
| Artifact Import | ✅ Complete | Altiplano device extensions & blueprints |
| Profile Creation | ✅ Complete | NTP, Connector Port, OAM profiles |
| Profile Association | ✅ Complete | Intent type mapping |
| Intent Creation (device-xx) | ✅ Complete | All families: FX, MF, SF, DF |
| Intent Creation (device-config-xx) | ✅ Complete | Device config with NTP profile |
| Intent Creation (uplink-connection) | ✅ Complete | Uplink ports with L1 profiles |
| Software Upgrade (Altiplano) | 🔄 Pending | NMS-based upgrade |
| Full Workflow | 🔄 Pending | End-to-end automation |

---

## Execution Instructions

### Prerequisites

1. Python 3.8+ installed
2. Chrome browser (for Selenium automation)
3. Network access to target devices
4. Credentials for devices and Altiplano (if applicable)

### Quick Start

```bash
cd ~/IGNITE

# Install dependencies
pip install -r backend/requirements.txt

# Start the backend server
cd backend && python app.py

# Open frontend in browser
# Navigate to http://localhost:5000
```

---

## Dynamic Inputs Configuration

The skill accepts dynamic inputs via `config/turnup_config.json` or through the UI.

### Required Inputs

| Parameter | Description | Example |
|-----------|-------------|---------|
| `device_ip` | IP address of target device | `192.168.1.100` |
| `username` | Device SSH username | `admin` |
| `password` | Device SSH password | `admin123` |
| `topology_type` | Deployment topology | `standalone`, `ring`, `mesh`, `dual_homing`, `lag_hierarchy` |

### Optional Inputs

| Parameter | Description | Default |
|-----------|-------------|---------|
| `ssh_port` | SSH port number | `22` |
| `image_url` | Factory image download URL | - |
| `destination_path` | Image destination on device | `/cf3/` |
| `altiplano_url` | Altiplano server URL | - |
| `alt_username` | Altiplano username | - |
| `alt_password` | Altiplano password | - |
| `artifact_path` | Path to download artifacts | `/opt/altiplano/artifacts/` |
| `target_version` | Target software version | - |

### GICI Debug Console Configuration (Optional)

When device is not reachable, GICI (debug consoles) can be used for fallback debugging.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `gici_config.enabled` | Enable GICI fallback | `false` |
| `gici_config.console_type` | Console type: `telnet` or `rpi` | `telnet` |
| `gici_config.gici_type` | GICI type (see below) | `nt-a-core1` |
| `gici_config.terminal_server_ip` | Terminal server IP | - |
| `gici_config.terminal_server_port` | Port (telnet port or RPI port#) | `23` |
| `gici_config.line_number` | Telnet line number | `2` |
| `gici_config.terminal_server_username` | Terminal server username | `admin` |
| `gici_config.terminal_server_password` | Terminal server password | `FNBBNchenn@!` |

**GICI Types:**

| Type | Shell | Credentials | Capabilities |
|------|-------|-------------|--------------|
| `nt-a-core0` | Linux | root/2x2=4 | Check builds, active build, system status |
| `nt-a-core1` | IHUB MD-CLI | admin/admin | Check management config, interfaces, debug reachability |
| `nt-b-core0` | Linux | root/2x2=4 | Check builds, active build, system status |
| `nt-b-core1` | IHUB MD-CLI | admin/admin | Check management config, interfaces, debug reachability |

**Console Types:**

| Type | Description | Default Credentials |
|------|-------------|---------------------|
| `telnet` | Terminal server based | admin/FNBBNchenn@! |
| `rpi` | Raspberry Pi serial console | pi/FNBBNchenn@! |

---

## Workflow Steps

### Step 1: Prechecks

**Purpose:** Verify device is ready for turn-up

**Checks performed:**
- ICMP reachability (ping)
- SSH port accessibility
- SSH authentication
- GICI fallback debugging (optional, when device not reachable)

**API Endpoint:** `POST /api/prechecks/full`

**Input (Basic):**
```json
{
  "device_ip": "192.168.1.100",
  "username": "admin",
  "password": "admin123",
  "port": 22
}
```

**Input (With GICI Fallback):**
```json
{
  "device_ip": "192.168.1.100",
  "username": "admin",
  "password": "admin123",
  "port": 922,
  "gici_config": {
    "enabled": true,
    "console_type": "telnet",
    "gici_type": "nt-a-core1",
    "terminal_server_ip": "135.249.59.221",
    "terminal_server_port": 23,
    "line_number": 2,
    "terminal_server_username": "admin",
    "terminal_server_password": "FNBBNchenn@!"
  }
}
```

**Expected Output:**
```json
{
  "success": true,
  "message": "All prechecks passed successfully",
  "checks": {
    "reachability": {"success": true},
    "port_open": {"success": true},
    "accessibility": {"success": true}
  }
}
```

**Output with GICI Fallback (when device not reachable):**
```json
{
  "success": false,
  "message": "Device is not reachable (GICI debugging completed - see gici_fallback for details)",
  "checks": {
    "reachability": {"success": false}
  },
  "gici_fallback": {
    "enabled": true,
    "executed": true,
    "result": {
      "success": true,
      "gici_type": "nt-a-core1",
      "details": {"device_info": "..."}
    }
  }
}
```

---

### GICI Debug Console API

**Endpoints for direct GICI access:**

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/gici/types` | GET | Get available GICI types |
| `/api/gici/connect` | POST | Connect to GICI console |
| `/api/gici/debug-reachability` | POST | Debug device reachability |
| `/api/gici/check-builds` | POST | Check builds via core0 |
| `/api/gici/check-management-config` | POST | Check mgmt config via core1 |

**Example: Connect to GICI (Telnet)**
```json
{
  "console_type": "telnet",
  "gici_type": "nt-a-core1",
  "terminal_server_ip": "135.249.59.221",
  "terminal_server_port": 23,
  "line_number": 2
}
```

**Example: Connect to GICI (RPI)**
```json
{
  "console_type": "rpi",
  "gici_type": "nt-a-core0",
  "terminal_server_ip": "135.249.102.251",
  "terminal_server_port": 3
}
```

---

### Comprehensive GICI Debug

Run comprehensive debug session to collect all device information via GICI console.

**API Endpoint:** `POST /api/gici/comprehensive-debug`

**Core-0 (Linux) Debug Commands:**
- `swim_dump --json` - Package manager status and active build
- `hostname` / `uname -a` - System identification
- `ls -la /sw` - Software directory check
- `ls -la /ihub` - IHUB directory check
- `confd_cli -C -u techsupport` → `show hardware-state component Chassis software` - Software revisions

**Core-1 (IHUB MD-CLI) Debug Commands:**
- `show version` - Software version and build info (MS image vs black build detection)
- `show router interface` - Management interface configuration
- `show service service-using` - Active services
- `show service sap-using` - Service access points
- `show port` - Physical port status
- `show lag` - LAG configuration
- `show router route-table` - Routing table
- `show router static-route` - Static routes
- `show router arp` - ARP table

**MS Image vs Black Build Detection:**
- MS Image: Version contains "built by bmc"
- Black Build: Version contains "built by" other user (e.g., ccsjava_s)

**Input:**
```json
{
  "device_ip": "135.249.102.199",
  "console_type": "telnet",
  "gici_type": "nt-a-core1",
  "terminal_server_ip": "135.249.59.221",
  "terminal_server_port": 23,
  "line_number": 2
}
```

**Output:**
```json
{
  "success": true,
  "gici_type": "nt-a-core1",
  "device_ip": "135.249.102.199",
  "timestamp": "2024-01-15T10:30:00",
  "debug_results": [
    {
      "command": "show version",
      "output": "TiMOS-B-24.3.R1...",
      "success": true,
      "parsed_data": {
        "build_type": "ms_image",
        "version": "24.3.R1",
        "built_by": "bmc"
      }
    }
  ],
  "analysis": {
    "build_type": "ms_image",
    "interfaces_configured": true,
    "services_active": 2
  },
  "recommendations": [
    {
      "title": "Check Management IP",
      "description": "Verify management interface is configured correctly",
      "command": "show router interface"
    }
  ],
  "output_file": "debug_outputs/debug_135_249_102_199_nt-a-core1_20240115_103000.json"
}
```

---

### Debug Session Management

**List Stored Sessions:** `GET /api/gici/debug-sessions`

**Get Session Details:** `GET /api/gici/debug-session/{session_id}`

**Analyze Results:** `POST /api/gici/analyze-results`
```json
{
  "session_id": "debug_135_249_102_199_nt-a-core1_20240115_103000.json"
}
```

---

### Step 2: Software Management

**Purpose:** Check current software version and optionally prepare device with a different version

The device will be running a specific software version. IGNITE allows you to:
1. **Continue with current version** - Proceed directly to onboarding with existing software
2. **Prepare with different version** - Download, activate, and commit a specific version before onboarding

> **Note on Target Software:**  
> If using **Altiplano for device management** (recommended), software upgrades/downgrades are handled through the Altiplano GUI after onboarding. The "Target Software" option is only needed when managing devices **without Altiplano**.

#### Check Current Image

**API Endpoint:** `POST /api/image/check`

**Input:**
```json
{
  "device_ip": "192.168.1.100",
  "username": "admin",
  "password": "admin",
  "port": 922
}
```

**Output:**
```json
{
  "success": true,
  "image_info": {
    "built_by": "release_builder",
    "build_date": "2025-01-15",
    "is_bb": false,
    "active_path": "/cf3/images/L6GQAH62.599"
  }
}
```

#### Download Factory Image (CLI) - Initial Preparation

**API Endpoint:** `POST /api/cli/download-factory-image`

**Input:**
```json
{
  "device_ip": "192.168.1.100",
  "username": "admin",
  "password": "admin123",
  "image_url": "ftp://server.example.com/images/ihub-23.3.R1.tim",
  "destination_path": "/cf3/"
}
```

**Supported Protocols:**
- FTP: `ftp://server/path/image.tim`
- SFTP: `sftp://user@server/path/image.tim`
- HTTP/HTTPS: `https://server/path/image.tim`

#### Target Software (Manual - Without Altiplano)

**API Endpoint:** `POST /api/software/workflow`

Downloads, activates, and commits target software using NETCONF (port 832) or CLI macros (port 940).

**Input:**
```json
{
  "device_ip": "192.168.1.100",
  "build_url": "http://server/path/to/build",
  "sw_name": "L6GQAH62.599",
  "default_datastore": "true",
  "verify_enable": "false",
  "netconf_username": "admin",
  "netconf_password": "admin"
}
```

---

### Step 3: Apply CTO Configuration (CLI)

**Purpose:** Apply initial Config-To-Order configuration based on deployment topology

**API Endpoint:** `POST /api/cli/apply-cto`

**Supported Topologies:**

| Topology | Description | Required Parameters |
|----------|-------------|---------------------|
| `standalone` | Single device | `system_name`, `mgmt_ip` |
| `ring` | Ethernet ring protection | `system_name`, `ring_id`, `ring_port0`, `ring_port1` |
| `mesh` | Full mesh connectivity | `system_name` |
| `dual_homing` | Dual-homed redundancy | `system_name`, `primary_uplink`, `secondary_uplink` |
| `lag_hierarchy` | LAG hierarchy | `system_name`, `lag_id`, `member_ports` |

**Input:**
```json
{
  "device_ip": "192.168.1.100",
  "username": "admin",
  "password": "admin123",
  "topology_type": "ring",
  "custom_config": {
    "system_name": "IHUB-RING-001",
    "ring_id": 1,
    "ring_port0": "1/1/1",
    "ring_port1": "1/1/2"
  }
}
```

---

### Step 4: Download Artifacts (Nokia Artifactory)

**Purpose:** Download device-extensions and blueprints from Nokia Artifactory

> **What are Artifacts?**  
> Device-extensions and blueprints that hold device capabilities for successful configuration and Altiplano AAC synchronization.

**API Endpoint:** `POST /api/artifacts/download`

**Supported Device Families:**

| Family | Device Types | Shelf Types | Blueprint Path |
|--------|-------------|-------------|----------------|
| **FX** | FANT-F, FANT-G, FANT-H, FANT-M | FX-4, FX-8, FX-16 | `ls-fx` |
| **MF** | LANT-A, LBNT-A, LMNT-A/B/C/D | MF-2, MF-8, MF-14 | `ls-mf` |
| **SF** | SFMB-A, SFMB-B | SF-8 | `ls-sf` |
| **DF** | DFMB-C | DF-32 | `ls-df-cfxr-f` |

**Artifact Types:**
- **Shelf-NE Extension**: Device extension for shelf type
- **IHUB-NE Extension**: IHUB device extension
- **Blueprint**: Device blueprint with profile use cases

**Input:**
```json
{
  "device_type": "DFMB-C",
  "shelf_type": "DF-32",
  "sw_version": "26.3",
  "download_shelf_ne": true,
  "download_ihub_ne": true,
  "download_blueprint": true
}
```

**Response:**
```json
{
  "success": true,
  "download_dir": "backend/artifacts/DFMB-C_DF-32_26.3",
  "artifacts": {
    "shelf_ne": {"success": true, "path": "shelf-ne/..."},
    "ihub_ne": {"success": true, "path": "ihub-ne/..."},
    "blueprint": {"success": true, "path": "blueprint-downloader-ls-df-cfxr-f-..."}
  }
}
```

---

### Step 4b: Import Artifacts to Altiplano

**Purpose:** Import downloaded artifacts into Altiplano AAC

**API Endpoint:** `POST /api/altiplano/import-artifacts`

**Import Order:**
1. **Device Extensions first** (shelf-ne, ihub-ne) - sorted by priority
2. **Blueprints** - imported after extensions are deployed

**Verification:**
- Navigate to Device Extensions page after import
- Check **Status** = "Deployed"
- Check **CAPS** field contains version info (not "Missing")

**Input:**
```json
{
  "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
  "username": "admin",
  "password": "password",
  "artifacts_dir": "backend/artifacts/DFMB-C_DF-32_26.3",
  "headless": false
}
```

**Response:**
```json
{
  "success": true,
  "artifacts_imported": [
    {"name": "shelf-ne-26.3.zip", "type": "device-extension", "status": "success"},
    {"name": "ihub-ne-26.3.zip", "type": "device-extension", "status": "success"},
    {"name": "blueprint-downloader-ls-df-cfxr-f-26.3.sh", "type": "blueprint", "status": "success"}
  ],
  "verification": {
    "device_extensions_verified": true,
    "all_deployed": true
  }
}
```

---

### Step 5: Create Profiles (Altiplano)

**Purpose:** Create mandatory profiles and associate them to intent types

**API Endpoint:** `POST /api/altiplano/create-profiles`

**Mandatory Profiles:**

| Profile | Description | Required For | Intent Type Mapping |
|---------|-------------|--------------|---------------------|
| **NTP Server Profile** | NTP synchronization settings | All devices | `device-config-{family}` (e.g., device-config-fx) |
| **Connector Port Profile** | QSFP breakout/RS-FEC/TCA config | FX family only | `uplink-connection` |
| **Device OAM Connectivity Account Profile** | OAM username/password | All devices | `device-{family}` (e.g., device-fx) |

**Profile Creation Flow:**
1. Navigate to Profiles page (`/profiles/#/app/profiles/`)
2. Search for profile type in tree view
3. Expand tree: Profile Type → Lightspan → LS-{family} (for Connector Port)
4. Click "Create profile" button
5. Fill profile form fields using specific element IDs
6. Click "Create" button
7. Click "Ok" on success dialog

**Profile Association Flow:**
1. Search for profile in tree view using exact search terms
2. Expand tree: Profile Type → Lightspan → User Profile → Version 1
3. Click "Associations" div
4. Click "Associate" button
5. Select intent type checkboxes
6. Click "Associate" to confirm

---

#### NTP Server Profile Element IDs

| Field | Element ID |
|-------|------------|
| Profile Name | `createProfileName` |
| Add NTP Server Button | `ntp-server-profile#ntp-server-profile#ntp-servers_addNewCriteriaIconButton` |
| NTP Server Address | `ntp-server-profile#ntp-server-address#address-input` |
| Add Button (dialog) | `//button[@id='apFormApplyButton']//span[text()='Add']` |
| Create Button | `//button[@id='apFormApplyButton']//span[text()='Create']` |

**Search Term for Association:** `NTP Server Profile`  
**Navigation:** NTP Server Profile → Lightspan → {profile_name} → Version 1

---

#### Connector Port Profile Element IDs

**Navigation:** Connector Port Profile → Lightspan → LS-{family} (e.g., LS-FX) → Create profile

| Field | Element ID |
|-------|------------|
| Profile Name | `createProfileName` |
| Add Port Button | `connector-ports_addNewCriteriaIconButton` |
| Port Selection | `connector-port-profile#connector-ports#connector-port-dropdown` |
| Breakout Mode | `connector-port-profile#connector-ports#breakout-mode-dropdown` |
| RS-FEC Mode | `connector-port-profile#connector-ports#rs-fec-dropdown` |
| TCA Monitoring | `connector-port-profile#connector-ports#tca-monitoring-dropdown` |
| Add Button (dialog) | `//button[@id='apFormApplyButton']//span[text()='Add']` |
| Create Button | `//button[@id='apFormApplyButton']//span[text()='Create']` |

**Port Options by Shelf Type:**
- FX-4: 1/1/c1, 1/1/c2
- FX-8: 1/1/c1 - 1/1/c4
- FX-16: 1/1/c1 - 1/1/c8

**Search Term for Association:** `Connector Port Profile`  
**Intent Type:** `uplink-connection`

---

#### Device OAM Connectivity Account Profile Element IDs

| Field | Element ID |
|-------|------------|
| Profile Name | `createProfileName` |
| Description | `device-oam-connectivity-account#device-oam-connectivity-account#description-input` |
| Username | `device-oam-connectivity-account#device-oam-connectivity-account#username-input` |
| Password | `device-oam-connectivity-account#device-oam-connectivity-account#password-input` |
| Create Button | `//button[@id='apFormApplyButton']//span[text()='Create']` |

**Search Term for Association:** `Device OAM Connectivity Account` (WITHOUT "Profile")  
**Toggle Button aria-label:** `Toggle Device OAM Connectivity Account` (WITHOUT "Profile")

---

**Input:**
```json
{
  "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
  "username": "admin",
  "password": "password",
  "device_type": "FANT-F",
  "device_family": "FX",
  "shelf_type": "FX-8",
  "profile_config": {
    "ntp_server": {
      "enabled": true,
      "name": "NTP-SERVER",
      "ntp_server_address": "10.131.211.254"
    },
    "connector_port": {
      "enabled": true,
      "name": "CONNECTOR-PORT",
      "ports": [
        {"port": "1/1/c1", "breakout_mode": "4x25GE", "rs_fec": "Enabled", "tca_monitoring": "Disabled"},
        {"port": "1/1/c2", "breakout_mode": "1x100GE", "rs_fec": "Enabled", "tca_monitoring": "Enabled"}
      ]
    },
    "oam_connectivity": {
      "enabled": true,
      "name": "OAM-CONNECTIVITY",
      "description": "OAM credentials for device",
      "oam_username": "admin",
      "oam_password": "admin"
    }
  },
  "headless": false
}
```

**Response:**
```json
{
  "success": true,
  "details": {
    "profiles_created": [
      {"type": "NTP Server Profile", "name": "NTP-SERVER", "success": true},
      {"type": "Connector Port Profile", "name": "CONNECTOR-PORT", "success": true},
      {"type": "Device OAM Connectivity Account Profile", "name": "OAM-CONNECTIVITY", "success": true}
    ],
    "associations": [
      {"profile": "NTP-SERVER", "intent_type": "device-config-fx", "success": true},
      {"profile": "CONNECTOR-PORT", "intent_type": "uplink-connection", "success": true},
      {"profile": "OAM-CONNECTIVITY", "intent_type": "device-fx", "success": true}
    ]
  }
}
```

---

### Step 6: Create Intents (Altiplano)

**Purpose:** Create device intents and device-config intents in Altiplano

IGNITE supports creating two types of intents:
1. **device-xx** - Creates the device in Altiplano (FX, MF, SF, DF families)
2. **device-config-xx** - Configures device settings (requires device-xx first)

---

#### Step 6a: Create device-xx Intent

**API Endpoint:** `POST /api/altiplano/navigate-intent` (Step 1)  
**API Endpoint:** `POST /api/altiplano/create-device-intent` (Step 2)

**Workflow:**
1. Navigate to Intent & Profiles page
2. Search for device-xx intent type (e.g., device-df, device-fx)
3. Filter by target release (e.g., 2606)
4. Click on the intent type row
5. Click "Create Intent" button
6. Fill form fields (Device Name, Type, Version, IP, Boards)
7. Click "Create" button

**device-xx Form Fields:**

| Field | Description | Example |
|-------|-------------|---------|
| Device Name | Unique device identifier | `nt-a-shelf1` |
| Device Manager | Auto-selected first option | - |
| Type/Shelf NE Type | Hardware type (pattern match) | `LS-DF-CFXR-F`, `LS-FX-FANT-G-FX4` |
| Version | Software version | `26.6` |
| iHub Version | IHUB software version | `26.6` |
| Connection | Direct connection | `Direct` |
| IP Address | Device management IP | `10.131.1.100` |
| Port | SSH port (DF only: 832) | `832` |
| Transport Protocol | SSH | `SSH` |
| OAM Connectivity | Main + Fallback profiles | `nokia-default-oam-connectivity-account` |
| Boards | NTA, NTB with Planned Type | `FANT-G`, `DFMB-C` |
| Board Profile (DF only) | Board service profile | `Embedded-ONT` |

**Input:**
```json
{
  "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
  "username": "admin",
  "password": "password",
  "intent_type": "device-df",
  "target_release": "2606",
  "headless": false
}
```
Then:
```json
{
  "device_name": "nt-a-shelf1",
  "device_type": "DFMB-C",
  "shelf_type": "DF-32",
  "version": "26.6",
  "ihub_version": "26.6",
  "ip_address": "10.131.1.100",
  "fallback_oam_profile": "nokia-fallback",
  "async": true
}
```

**Response:**
```json
{
  "success": true,
  "operation": "create_device_intent",
  "device_name": "nt-a-shelf1",
  "message": "Successfully created device intent: nt-a-shelf1",
  "details": {
    "summary": {
      "total_steps": 15,
      "completed_steps": 15,
      "failed_steps": 0
    },
    "fields_completed": [
      {"field": "Device Name", "value": "nt-a-shelf1", "status": "success"},
      {"field": "Type/Shelf NE Type", "value": "LS-DF-CFXR-F", "status": "success"}
    ]
  },
  "progress": {
    "steps": [
      {"name": "Click Create Intent button", "status": "completed"},
      {"name": "Enter device name", "status": "completed"},
      {"name": "Select Device Manager", "status": "completed"},
      {"name": "Select device hardware type", "status": "completed"},
      {"name": "Select device version", "status": "completed"},
      {"name": "Select iHub version", "status": "completed"},
      {"name": "Select Direct connection", "status": "completed"},
      {"name": "Enter IP address", "status": "completed"},
      {"name": "Enter Port for DF device", "status": "completed"},
      {"name": "Select SSH transport protocol", "status": "completed"},
      {"name": "Configure OAM connectivity", "status": "completed"},
      {"name": "Add boards", "status": "completed"},
      {"name": "Click Create button", "status": "completed"}
    ]
  }
}
```

---

#### Step 6b: Create device-config-xx Intent

**API Endpoint:** `POST /api/altiplano/navigate-intent` (Step 1)  
**API Endpoint:** `POST /api/altiplano/create-device-config-intent` (Step 2)

**Prerequisites:**
- device-xx intent must exist for the device name

**Workflow:**
1. Navigate to Intent & Profiles page
2. Search for device-config-xx intent type (e.g., device-config-df)
3. Click on the intent type row
4. Click "Create Intent" button
5. Select Device Name from dropdown (shows existing devices)
6. Select NTP Server Profile from dropdown
7. Click "Create" button

**device-config-xx Form Fields:**

| Field | Element ID | Description |
|-------|------------|-------------|
| Device Name | `device-name-input` | Dropdown with existing device-xx devices |
| NTP Server Profile | `device-config-{family}#device-config-{family}#ntp-server-profile-input` | NTP profile from Profile Creation |

**Input:**
```json
{
  "device_name": "nt-a-shelf1",
  "ntp_profile": "my-ntp-profile",
  "async": true
}
```

**Response:**
```json
{
  "success": true,
  "operation": "create_device_config_intent",
  "device_name": "nt-a-shelf1",
  "ntp_profile": "my-ntp-profile",
  "message": "Successfully created device config intent for: nt-a-shelf1",
  "details": {
    "summary": {
      "total_steps": 5,
      "completed_steps": 5,
      "failed_steps": 0
    },
    "fields_completed": [
      {"field": "Device Name", "value": "nt-a-shelf1", "status": "success"},
      {"field": "NTP Server Profile", "value": "my-ntp-profile", "status": "success"}
    ]
  },
  "progress": {
    "steps": [
      {"name": "Click Create Intent button", "status": "completed"},
      {"name": "Select Device Name", "status": "completed"},
      {"name": "Select NTP Server Profile", "status": "completed"},
      {"name": "Scroll to Create button", "status": "completed"},
      {"name": "Click Create button", "status": "completed"}
    ]
  }
}
```

---

#### Step 6c: Create uplink-connection Intent

**API Endpoint:** `POST /api/altiplano/navigate-intent` (Step 1)  
**API Endpoint:** `POST /api/altiplano/create-uplink-connection-intent` (Step 2)

**Prerequisites:**
- device-xx intent must exist for the device name
- Connector Port Profile (optional, for FX family devices)

**Workflow:**
1. Navigate to Intent & Profiles page
2. Search for uplink-connection intent type
3. Click on the intent type row
4. Click "Create Intent" button
5. Select Device Name from dropdown (shows existing devices)
6. Select Connector Port Profile from dropdown (optional)
7. Click "Add new row" for Uplink Ports
8. Fill Port Name and L1 Profile
9. Click "Add" button
10. Repeat 7-9 for additional ports
11. Click "Create" button

**uplink-connection Form Fields:**

| Field | Element ID | Description |
|-------|------------|-------------|
| Device Name | `device-name-input` | Dropdown with existing device-xx devices |
| Connector Port Profile | `uplink-connection#uplink-connection#connector-port-profile-input` | Optional profile from Profile Creation |
| Add Uplink Port | `uplink-ports_addNewCriteriaIconButton` | Button to add new port row |
| Port Name | `uplink-connection#uplink-connection#uplink-ports#port-id-input` | Port identifier (e.g., 1/1/c1/1) |
| L1 Profile | `uplink-connection#uplink-connection#uplink-ports#l1-profile-input` | Speed profile (25GE, 10GE, 1GE, etc.) |

**Input:**
```json
{
  "device_name": "nt-a-shelf1",
  "connector_profile": "my-connector-profile",
  "uplink_ports": [
    {"port_name": "1/1/c1/1", "l1_profile": "25GE"},
    {"port_name": "1/1/c1/2", "l1_profile": "10GE"}
  ],
  "async": true
}
```

**Response:**
```json
{
  "success": true,
  "operation": "create_uplink_connection_intent",
  "device_name": "nt-a-shelf1",
  "connector_profile": "my-connector-profile",
  "message": "Successfully created uplink connection intent for: nt-a-shelf1",
  "details": {
    "summary": {
      "total_steps": 7,
      "completed_steps": 7,
      "failed_steps": 0,
      "ports_count": 2
    },
    "fields_completed": [
      {"field": "Device Name", "value": "nt-a-shelf1", "status": "success"},
      {"field": "Connector Port Profile", "value": "my-connector-profile", "status": "success"}
    ],
    "ports_added": [
      {"port_name": "1/1/c1/1", "l1_profile": "25GE", "status": "success"},
      {"port_name": "1/1/c1/2", "l1_profile": "10GE", "status": "success"}
    ]
  },
  "progress": {
    "steps": [
      {"name": "Click Create Intent button", "status": "completed"},
      {"name": "Select Device Name", "status": "completed"},
      {"name": "Select Connector Port Profile", "status": "completed"},
      {"name": "Add uplink port 1: 1/1/c1/1", "status": "completed"},
      {"name": "Add uplink port 2: 1/1/c1/2", "status": "completed"},
      {"name": "Scroll to Create button", "status": "completed"},
      {"name": "Click Create button", "status": "completed"}
    ]
  }
}
```

---

### Step 7: Software Upgrade (Altiplano)

**Purpose:** Perform software upgrade via Altiplano NMS

**API Endpoint:** `POST /api/altiplano/software-upgrade`

**Automation Features:**
- **Progress Tracking:** 8 steps with detailed status
- **Device Search:** Flexible device search with multiple selectors
- **Upgrade Options:** Backup, reboot, scheduling support

**Input:**
```json
{
  "altiplano_url": "https://altiplano.example.com",
  "username": "alt_admin",
  "password": "alt_pass123",
  "device_id": "IHUB-001",
  "target_version": "23.3.R1",
  "upgrade_options": {
    "backup_config": true,
    "reboot_after": true,
    "schedule": null
  }
}
```

**Progress Steps:**
1. Initialize browser
2. Login to Altiplano
3. Navigate to Devices
4. Search device
5. Open Software Management
6. Configure upgrade options
7. Start upgrade
8. Verify upgrade started

---

### Altiplano Progress Monitoring

**Purpose:** Check operation progress in real-time

**API Endpoint:** `GET /api/altiplano/progress/<task_id>`

**Response:**
```json
{
  "success": true,
  "task_id": "abc-123",
  "progress": {
    "operation": "software_upgrade",
    "status": "in_progress",
    "current_step": 5,
    "total_steps": 8,
    "percentage": 62,
    "steps": [
      {"step_number": 1, "name": "Initialize browser", "status": "completed"},
      {"step_number": 2, "name": "Login to Altiplano", "status": "completed"},
      {"step_number": 3, "name": "Navigate to Devices", "status": "completed"},
      {"step_number": 4, "name": "Search device", "status": "completed"},
      {"step_number": 5, "name": "Open Software Management", "status": "in_progress"}
    ],
    "started_at": "2024-01-15T10:30:00.000Z"
  }
}
```

---

## Full Workflow Execution

Execute all steps in sequence using a single API call:

**API Endpoint:** `POST /api/workflow/execute`

**Input:**
```json
{
  "steps": [
    {
      "name": "prechecks",
      "config": {
        "device_ip": "192.168.1.100",
        "username": "admin",
        "password": "admin123"
      }
    },
    {
      "name": "download_factory_image",
      "config": {
        "device_ip": "192.168.1.100",
        "username": "admin",
        "password": "admin123",
        "image_url": "ftp://server/images/ihub.tim"
      }
    },
    {
      "name": "apply_cto",
      "config": {
        "device_ip": "192.168.1.100",
        "username": "admin",
        "password": "admin123",
        "topology_type": "standalone",
        "custom_config": {
          "system_name": "IHUB-001"
        }
      }
    },
    {
      "name": "download_artifacts",
      "config": {
        "altiplano_url": "https://altiplano.example.com",
        "username": "alt_admin",
        "password": "alt_pass",
        "artifact_path": "/opt/altiplano/artifacts/",
        "device_type": "IHUB"
      }
    },
    {
      "name": "create_intent_profile",
      "config": {
        "altiplano_url": "https://altiplano.example.com",
        "username": "alt_admin",
        "password": "alt_pass",
        "intent_config": {
          "intent_name": "IHUB_Onboarding",
          "intent_type": "device-onboarding"
        }
      }
    },
    {
      "name": "software_upgrade",
      "config": {
        "altiplano_url": "https://altiplano.example.com",
        "username": "alt_admin",
        "password": "alt_pass",
        "device_id": "IHUB-001",
        "target_version": "23.3.R1"
      }
    }
  ],
  "continue_on_failure": false
}
```

---

## Configuration File Reference

### turnup_config.json

```json
{
  "application": {
    "name": "IGNITE",
    "version": "1.0.0"
  },
  "device_defaults": {
    "ssh_port": 22,
    "ssh_timeout": 30,
    "ping_timeout": 5,
    "ping_count": 3
  },
  "factory_image": {
    "default_destination": "/cf3/images/",
    "download_servers": [
      {
        "name": "Primary FTP",
        "protocol": "ftp",
        "host": "ftp.example.com",
        "path": "/releases/"
      }
    ]
  },
  "altiplano": {
    "default_url": "https://altiplano.example.com",
    "artifacts": {
      "base_path": "/opt/altiplano/artifacts/"
    }
  },
  "topologies": {
    "available": ["standalone", "ring", "mesh", "dual_homing", "lag_hierarchy"]
  }
}
```

---

## Troubleshooting

### Common Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| Connection timeout | Device unreachable | Check network connectivity, firewall rules |
| Authentication failed | Wrong credentials | Verify username/password |
| Image download failed | Invalid URL or network issue | Check URL accessibility, protocol support |
| Altiplano login failed | Invalid Altiplano credentials | Verify Altiplano username/password |
| Selenium error | ChromeDriver not found | Install ChromeDriver or use headless mode |

### Logs

Backend logs are written to console and can be configured in settings:
```bash
# Set log level
export IGNITE_LOG_LEVEL=DEBUG

# View logs
tail -f /var/log/ignite/ignite.log
```

### Screenshots

Selenium captures screenshots on errors in `/tmp/ignite_screenshots/`

---

## API Reference

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Health check |
| `/api/config` | GET/POST | Get/Update configuration |
| `/api/prechecks/reachability` | POST | Check device reachability |
| `/api/prechecks/accessibility` | POST | Check device SSH access |
| `/api/prechecks/full` | POST | Run all prechecks (with optional GICI fallback) |
| `/api/gici/types` | GET | Get available GICI types |
| `/api/gici/connect` | POST | Connect to GICI console |
| `/api/gici/debug-reachability` | POST | Debug device reachability via GICI |
| `/api/gici/check-builds` | POST | Check builds via core0 console |
| `/api/gici/check-management-config` | POST | Check management config via core1 |
| `/api/gici/comprehensive-debug` | POST | Run comprehensive debug session |
| `/api/gici/debug-sessions` | GET | List stored debug sessions |
| `/api/cli/download-factory-image` | POST | Download factory image |
| `/api/cli/apply-cto` | POST | Apply CTO configuration |
| `/api/cli/get-topologies` | GET | Get available topologies |
| `/api/image/check` | POST | Check current software version |
| `/api/software/workflow` | POST | Software download/activate/commit workflow |
| `/api/artifacts/urls` | POST | Get artifact URLs for device |
| `/api/artifacts/download` | POST | Download artifacts from Nokia Artifactory |
| `/api/artifacts/list-versions` | POST | List available versions |
| `/api/artifacts/blueprint-versions` | POST | List blueprint versions |
| `/api/artifacts/blueprint-url` | POST | Get specific blueprint URL |
| `/api/altiplano/import-artifacts` | POST | Import artifacts to Altiplano AAC |
| `/api/altiplano/create-profiles` | POST | Create and associate profiles |
| `/api/altiplano/create-intent` | POST | Create device-config intent (pending) |
| `/api/altiplano/software-upgrade` | POST | Perform software upgrade (pending) |
| `/api/altiplano/status/<task_id>` | GET | Get task status |
| `/api/altiplano/progress/<task_id>` | GET | Get detailed operation progress |
| `/api/workflow/execute` | POST | Execute full workflow (pending) |
| `/api/jobs` | GET | List background jobs |
| `/api/jobs/<job_id>` | GET | Get job details |

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.2.0 | 2026-04-05 | Intent Creation: device-xx (all families with boards config), device-config-xx (NTP profile), uplink-connection (ports with L1 profiles), results table with step-by-step status |
| 1.1.0 | 2026-03-26 | Profile Creation & Association: NTP Server, Connector Port (per-port config), Device OAM with intent type mapping |
| 1.0.3 | 2026-03-25 | UI Enhancements: Dark mode, visual homepage with flowchart, responsive sidebar |
| 1.0.2 | 2026-03-22 | Artifact Import: Import device extensions and blueprints to Altiplano AAC |
| 1.0.1 | 2026-03-20 | Artifact Download: Nokia Artifactory integration for all device families |
| 1.0.0 | 2026-03-06 | Initial release: Prechecks, GICI debug, Software Mgmt, CTO Configuration |
