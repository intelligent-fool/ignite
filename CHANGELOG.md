# Changelog

All notable changes to IGNITE will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned
- Software Upgrade via Altiplano NMS
- Full end-to-end workflow automation

---

## [1.2.0] - 2026-04-05

### Added
- **Intent Creation**: Complete support for all device families
  - `device-xx` intents (FX, MF, SF, DF) with board configuration
  - `device-config-xx` intents with NTP profile selection
  - `uplink-connection` intents with L1 profile and port configuration
- Step-by-step progress tracking with detailed status tables
- Linux server deployment scripts (`deploy/` directory)
- Docker support with Dockerfile and docker-compose

### Changed
- Improved Selenium element selection with fallback strategies
- Enhanced error handling with automatic screenshots

### Fixed
- AG-Grid row detection for dynamic column ordering
- Profile association navigation for Connector Port profiles

---

## [1.1.0] - 2026-03-26

### Added
- **Profile Creation & Association**
  - NTP Server Profile with server address configuration
  - Connector Port Profile with per-port breakout/RS-FEC/TCA settings
  - Device OAM Connectivity Account Profile
- Intent type mapping for profile associations
- Support for LS-FX, LS-MF, LS-SF, LS-DF-CFXR-F profile types

### Changed
- Refactored profile creation into modular methods
- Improved tree view navigation with dynamic search

---

## [1.0.3] - 2026-03-25

### Added
- **UI Enhancements**
  - Dark mode toggle with localStorage persistence
  - Visual homepage with interactive 7-step flowchart
  - Responsive collapsible sidebar with hover tooltips

### Changed
- Modernized CSS with CSS variables for theming
- Improved mobile responsiveness

---

## [1.0.2] - 2026-03-22

### Added
- **Artifact Import to Altiplano**
  - Import device extensions (shelf-ne, ihub-ne)
  - Import blueprints via shell script execution
  - Automatic verification of deployment status

### Changed
- Enhanced file upload with progress indication
- Better error messages for import failures

---

## [1.0.1] - 2026-03-20

### Added
- **Nokia Artifactory Integration**
  - Download shelf-NE device extensions
  - Download IHUB-NE device extensions  
  - Download device blueprints for all families
- Version detection and URL construction
- Support for all device families: FX, MF, SF, DF

---

## [1.0.0] - 2026-03-06

### Added
- **Initial Release**
- **Prechecks Module**
  - ICMP reachability testing
  - SSH port accessibility check
  - SSH authentication validation
- **GICI Debug Console**
  - Telnet and RPI console support
  - Core0 (Linux) and Core1 (IHUB MD-CLI) access
  - Comprehensive debug command execution
  - MS Image vs Black Build detection
- **Software Management**
  - Check current software version
  - Factory image download (FTP/SFTP/HTTP)
  - NETCONF-based software workflow
- **CTO Configuration**
  - 10+ topology templates (standalone, ring, mesh, etc.)
  - CLI-based configuration application
- **Web Interface**
  - Flask backend with REST API
  - Vanilla HTML/CSS/JS frontend
  - Real-time job progress monitoring
  - Job history tracking

---

## Version Numbering

- **MAJOR**: Incompatible API changes
- **MINOR**: New functionality (backwards compatible)
- **PATCH**: Bug fixes (backwards compatible)
