"""
IGNITE - Intelligent Gateway Network Initialization and Turn-up Engine
Main Flask Application
"""

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import sys
import json
import logging
import signal
import atexit

# Add modules to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.prechecks import PrecheckManager
from modules.cli_ops import CLIOperationsManager
from modules.altiplano import AltiplanoManager
from modules.gici import GICIManager, create_gici_config
from modules.job_manager import job_manager, JobType, JobStatus
from modules.image_manager import ImageManager, ImageWorkflowConfig, check_device_image, run_image_upgrade
from modules.software_manager import SoftwareManager, SoftwareConfig, download_software, check_software_ports
from modules.artifact_downloader import ArtifactDownloader, ArtifactType, get_artifact_urls
from config.settings import Settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('IGNITE')

app = Flask(__name__, static_folder='../frontend')
CORS(app)

# Initialize managers
settings = Settings()
precheck_mgr = PrecheckManager()
cli_ops_mgr = CLIOperationsManager()
altiplano_mgr = AltiplanoManager()
gici_mgr = GICIManager()


# ============================================================================
# API Routes - Health & Info
# ============================================================================

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'IGNITE',
        'version': '1.0.0'
    })


@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current configuration"""
    config_path = os.path.join(
        os.path.dirname(__file__), 
        '..', 'config', 'turnup_config.json'
    )
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        return jsonify({'success': True, 'config': config})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/config', methods=['POST'])
def update_config():
    """Update configuration"""
    config_path = os.path.join(
        os.path.dirname(__file__), 
        '..', 'config', 'turnup_config.json'
    )
    try:
        data = request.get_json()
        with open(config_path, 'w') as f:
            json.dump(data, f, indent=2)
        return jsonify({'success': True, 'message': 'Configuration updated'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================================
# API Routes - Prechecks
# ============================================================================

@app.route('/api/prechecks/reachability', methods=['POST'])
def check_reachability():
    """Check device reachability via ping"""
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'Device IP is required'}), 400
    
    result = precheck_mgr.check_reachability(device_ip)
    return jsonify(result)


@app.route('/api/prechecks/accessibility', methods=['POST'])
def check_accessibility():
    """Check device accessibility via SSH"""
    data = request.get_json()
    device_ip = data.get('device_ip')
    username = data.get('username')
    password = data.get('password')
    port = data.get('port', 22)
    
    if not all([device_ip, username, password]):
        return jsonify({
            'success': False, 
            'error': 'Device IP, username, and password are required'
        }), 400
    
    result = precheck_mgr.check_accessibility(device_ip, username, password, port)
    return jsonify(result)


@app.route('/api/prechecks/full', methods=['POST'])
def full_precheck():
    """Run full prechecks (reachability + accessibility) with optional GICI fallback"""
    data = request.get_json()
    device_ip = data.get('device_ip')
    username = data.get('username')
    password = data.get('password')
    port = data.get('port', 22)
    gici_config = data.get('gici_config')  # Optional GICI configuration for fallback
    
    if not all([device_ip, username, password]):
        return jsonify({
            'success': False, 
            'error': 'Device IP, username, and password are required'
        }), 400
    
    # Use GICI-enabled prechecks if GICI config is provided
    if gici_config and gici_config.get('enabled', False):
        result = precheck_mgr.run_full_prechecks_with_gici_fallback(
            device_ip, username, password, port, gici_config
        )
    else:
        result = precheck_mgr.run_full_prechecks(device_ip, username, password, port)
    
    return jsonify(result)


# ============================================================================
# API Routes - GICI (Debug Console) Operations
# ============================================================================

@app.route('/api/gici/connect', methods=['POST'])
def gici_connect():
    """Connect to GICI console for device debugging"""
    data = request.get_json()
    
    required_fields = ['console_type', 'gici_type', 'terminal_server_ip']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False,
                'error': f'{field} is required'
            }), 400
    
    try:
        config = create_gici_config(data)
        result = gici_mgr.connect_gici(config)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/gici/debug-reachability', methods=['POST'])
def gici_debug_reachability():
    """Debug device reachability issues using GICI consoles"""
    data = request.get_json()
    
    required_fields = ['console_type', 'terminal_server_ip']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False,
                'error': f'{field} is required'
            }), 400
    
    try:
        # Default to nt-a-core1 for debugging
        if 'gici_type' not in data:
            data['gici_type'] = 'nt-a-core1'
        
        config = create_gici_config(data)
        result = gici_mgr.debug_reachability(config)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/gici/check-builds', methods=['POST'])
def gici_check_builds():
    """Check builds present on device via core0 console"""
    data = request.get_json()
    
    required_fields = ['console_type', 'terminal_server_ip']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False,
                'error': f'{field} is required'
            }), 400
    
    try:
        # Force core0 for build checking
        gici_type = data.get('gici_type', 'nt-a-core0')
        if 'core1' in gici_type:
            gici_type = gici_type.replace('core1', 'core0')
        data['gici_type'] = gici_type
        
        config = create_gici_config(data)
        result = gici_mgr.check_builds(config)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/gici/check-management-config', methods=['POST'])
def gici_check_management_config():
    """Check management configuration via core1 console"""
    data = request.get_json()
    
    required_fields = ['console_type', 'terminal_server_ip']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False,
                'error': f'{field} is required'
            }), 400
    
    try:
        # Force core1 for management config checking
        gici_type = data.get('gici_type', 'nt-a-core1')
        if 'core0' in gici_type:
            gici_type = gici_type.replace('core0', 'core1')
        data['gici_type'] = gici_type
        
        config = create_gici_config(data)
        result = gici_mgr.check_management_config(config)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/gici/types', methods=['GET'])
def get_gici_types():
    """Get available GICI types and their descriptions"""
    return jsonify({
        'success': True,
        'gici_types': {
            'nt-a-core0': {
                'description': 'NT-A Core0 - Linux shell',
                'capabilities': ['check_builds', 'check_active_build', 'check_system_status'],
                'default_credentials': {'username': 'root', 'password': '2x2=4'}
            },
            'nt-a-core1': {
                'description': 'NT-A Core1 - IHUB MD-CLI',
                'capabilities': ['check_management_config', 'check_interfaces', 'debug_reachability'],
                'default_credentials': {'username': 'admin', 'password': 'admin'}
            },
            'nt-b-core0': {
                'description': 'NT-B Core0 - Linux shell',
                'capabilities': ['check_builds', 'check_active_build', 'check_system_status'],
                'default_credentials': {'username': 'root', 'password': '2x2=4'}
            },
            'nt-b-core1': {
                'description': 'NT-B Core1 - IHUB MD-CLI',
                'capabilities': ['check_management_config', 'check_interfaces', 'debug_reachability'],
                'default_credentials': {'username': 'admin', 'password': 'admin'}
            }
        },
        'console_types': {
            'telnet': {
                'description': 'Terminal server based (telnet)',
                'default_credentials': {'username': 'admin', 'password': 'FNBBNchenn@!'}
            },
            'rpi': {
                'description': 'Raspberry Pi based serial console',
                'default_credentials': {'username': 'pi', 'password': 'FNBBNchenn@!'}
            }
        }
    })


@app.route('/api/gici/comprehensive-debug', methods=['POST'])
def gici_comprehensive_debug():
    """
    Run comprehensive debug session via GICI console.
    Runs all relevant commands, parses outputs, and provides diagnosis.
    """
    data = request.get_json()
    
    if not data.get('terminal_server_ip'):
        return jsonify({
            'success': False, 
            'error': 'Terminal server IP is required'
        }), 400
    
    try:
        config = create_gici_config(data)
        device_ip = data.get('device_ip', 'unknown')
        result = gici_mgr.run_comprehensive_debug(config, device_ip)
        return jsonify(result)
    except Exception as e:
        logger.exception(f"GICI comprehensive debug error: {e}")
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500


@app.route('/api/gici/debug-sessions', methods=['GET'])
def list_debug_sessions():
    """List all stored debug sessions"""
    try:
        from modules.gici_debug import DebugOutputStorage
        storage = DebugOutputStorage()
        sessions = storage.list_sessions()
        return jsonify({
            'success': True,
            'sessions': sessions
        })
    except Exception as e:
        logger.exception(f"Error listing debug sessions: {e}")
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500


@app.route('/api/gici/debug-session/<session_id>', methods=['GET'])
def get_debug_session(session_id):
    """Get a specific debug session by ID"""
    try:
        from modules.gici_debug import DebugOutputStorage
        storage = DebugOutputStorage()
        session = storage.get_session(session_id)
        if session:
            return jsonify({
                'success': True,
                'session': session
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Session not found'
            }), 404
    except Exception as e:
        logger.exception(f"Error getting debug session: {e}")
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500


@app.route('/api/gici/analyze-results', methods=['POST'])
def analyze_debug_results():
    """Analyze debug results and provide fix recommendations"""
    data = request.get_json()
    
    if not data.get('session_id') and not data.get('debug_results'):
        return jsonify({
            'success': False,
            'error': 'Either session_id or debug_results is required'
        }), 400
    
    try:
        from modules.gici_debug import DebugOutputStorage, DiagnosticAnalyzer
        
        # Get results from session or direct input
        if data.get('session_id'):
            storage = DebugOutputStorage()
            session = storage.get_session(data['session_id'])
            if not session:
                return jsonify({
                    'success': False,
                    'error': 'Session not found'
                }), 404
            debug_results = session.get('results', [])
            gici_type = session.get('gici_type', 'unknown')
        else:
            debug_results = data.get('debug_results', [])
            gici_type = data.get('gici_type', 'unknown')
        
        # Run analysis based on type
        if 'core0' in gici_type:
            analysis = DiagnosticAnalyzer.analyze_core0_results(debug_results)
        else:
            analysis = DiagnosticAnalyzer.analyze_core1_results(debug_results)
        
        # Generate recommendations
        recommendations = DiagnosticAnalyzer.generate_fix_suggestions(analysis)
        
        return jsonify({
            'success': True,
            'analysis': analysis,
            'recommendations': recommendations,
            'gici_type': gici_type
        })
    except Exception as e:
        logger.exception(f"Error analyzing debug results: {e}")
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500


# ============================================================================
# API Routes - CLI Operations
# ============================================================================

@app.route('/api/cli/download-factory-image', methods=['POST'])
def download_factory_image():
    """Download factory image to device"""
    data = request.get_json()
    
    required_fields = ['device_ip', 'username', 'password', 'image_url']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = cli_ops_mgr.download_factory_image(
        device_ip=data['device_ip'],
        username=data['username'],
        password=data['password'],
        image_url=data['image_url'],
        destination_path=data.get('destination_path', '/cf3/'),
        port=data.get('port', 22)
    )
    return jsonify(result)


@app.route('/api/cli/apply-cto', methods=['POST'])
def apply_cto_config():
    """Apply CTO configuration based on topology"""
    data = request.get_json()
    
    required_fields = ['device_ip', 'username', 'password', 'topology_type']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    # Support dry run mode
    if data.get('dry_run'):
        result = cli_ops_mgr.preview_cto_commands(
            topology_type=data['topology_type'],
            custom_config=data.get('custom_config')
        )
        result['dry_run'] = True
        return jsonify(result)
    
    result = cli_ops_mgr.apply_cto_configuration(
        device_ip=data['device_ip'],
        username=data['username'],
        password=data['password'],
        topology_type=data['topology_type'],
        custom_config=data.get('custom_config'),
        port=data.get('port', 922),
        edited_commands=data.get('edited_commands')
    )
    return jsonify(result)


@app.route('/api/cli/cto-preview', methods=['POST'])
def preview_cto_config():
    """Preview CTO configuration commands without applying"""
    data = request.get_json()
    
    if 'topology_type' not in data:
        return jsonify({
            'success': False,
            'error': 'topology_type is required'
        }), 400
    
    result = cli_ops_mgr.preview_cto_commands(
        topology_type=data['topology_type'],
        custom_config=data.get('custom_config')
    )
    return jsonify(result)


@app.route('/api/cli/get-topologies', methods=['GET'])
def get_topologies():
    """Get available deployment topologies"""
    result = cli_ops_mgr.get_available_topologies()
    return jsonify(result)


# ============================================================================
# API Routes - Altiplano Operations
# ============================================================================

@app.route('/api/altiplano/download-artifacts', methods=['POST'])
def download_artifacts():
    """Download artifacts for target image"""
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'artifact_path']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.download_artifacts(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        artifact_path=data['artifact_path'],
        device_type=data.get('device_type', 'IHUB'),
        target_version=data.get('target_version')
    )
    return jsonify(result)


@app.route('/api/altiplano/upload-artifact', methods=['POST'])
def upload_artifact():
    """Upload artifact (blueprint, device-extension, software-package) to Altiplano"""
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'artifact_path']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.upload_artifact(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        artifact_path=data['artifact_path'],
        artifact_type=data.get('artifact_type', 'blueprint')
    )
    return jsonify(result)


@app.route('/api/altiplano/list-artifacts', methods=['POST'])
def list_artifacts():
    """List available artifacts in Altiplano"""
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.list_available_artifacts(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        artifact_type=data.get('artifact_type')
    )
    return jsonify(result)


@app.route('/api/altiplano/create-intent-profile', methods=['POST'])
def create_intent_profile():
    """Create intent and profile in Altiplano"""
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'intent_config']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.create_intent_profile(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        intent_config=data['intent_config']
    )
    return jsonify(result)


@app.route('/api/altiplano/software-upgrade', methods=['POST'])
def software_upgrade():
    """Perform software upgrade via Altiplano"""
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'device_id', 'target_version']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.perform_software_upgrade(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        device_id=data['device_id'],
        target_version=data['target_version'],
        upgrade_options=data.get('upgrade_options', {})
    )
    return jsonify(result)


@app.route('/api/altiplano/import-artifacts', methods=['POST'])
def import_artifacts_to_altiplano():
    """
    Import artifacts (device extensions/blueprints) to Altiplano AAC.
    
    Request body:
    {
        "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
        "username": "admin",
        "password": "password",
        "artifact_files": ["/path/to/ext1.zip", "/path/to/ext2.zip"],
        "headless": true  // optional, default true
    }
    """
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'artifact_files']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    artifact_files = data['artifact_files']
    if not isinstance(artifact_files, list) or len(artifact_files) == 0:
        return jsonify({
            'success': False,
            'error': 'artifact_files must be a non-empty list of file paths'
        }), 400
    
    # Verify all files exist
    missing_files = [f for f in artifact_files if not os.path.exists(f)]
    if missing_files:
        return jsonify({
            'success': False,
            'error': f'Files not found: {missing_files}'
        }), 400
    
    result = altiplano_mgr.import_artifacts(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        artifact_files=artifact_files,
        headless=data.get('headless', True)
    )
    return jsonify(result)


@app.route('/api/altiplano/create-profiles', methods=['POST'])
def create_profiles():
    """
    Create mandatory profiles in Altiplano AAC.
    
    Mandatory Profiles:
    1. NTP Server Profile
    2. Connector Port Profile (only for FANT-F, FANT-G, FANT-H, LMNT-A)
    3. Device OAM Connectivity Account Profile
    
    Request body:
    {
        "altiplano_url": "https://10.131.211.24/nokia-altiplano-ac/",
        "username": "admin",
        "password": "password",
        "device_type": "FANT-F",  // Required - determines which profiles to create
        "profile_config": {       // Optional - configuration for profiles
            "ntp_server": {
                "name": "NTP-SERVER",
                "ntp_server_name": "ntp-server",
                "ntp_server_address": "10.0.0.1",
                "port": 123
            },
            "connector_port": {
                "name": "CONNECTOR-PORT"
            },
            "oam_connectivity": {
                "name": "OAM-CONNECTIVITY"
            }
        },
        "headless": true  // optional, default true
    }
    """
    data = request.get_json()
    
    required_fields = ['altiplano_url', 'username', 'password', 'device_type']
    for field in required_fields:
        if field not in data:
            return jsonify({
                'success': False, 
                'error': f'{field} is required'
            }), 400
    
    result = altiplano_mgr.create_profiles(
        altiplano_url=data['altiplano_url'],
        username=data['username'],
        password=data['password'],
        device_type=data['device_type'],
        profile_config=data.get('profile_config', {}),
        headless=data.get('headless', True)
    )
    return jsonify(result)


@app.route('/api/altiplano/status/<task_id>', methods=['GET'])
def get_task_status(task_id):
    """Get status of an ongoing Altiplano task"""
    result = altiplano_mgr.get_task_status(task_id)
    return jsonify(result)


@app.route('/api/altiplano/progress/<task_id>', methods=['GET'])
def get_operation_progress(task_id):
    """Get detailed progress of an Altiplano operation"""
    result = altiplano_mgr.get_operation_progress(task_id)
    return jsonify(result)


# ============================================================================
# API Routes - Artifact Downloader (Nokia Artifactory)
# ============================================================================

@app.route('/api/artifacts/urls', methods=['POST'])
def get_all_artifact_urls():
    """
    Get artifact URLs for a device configuration.
    Returns URLs for shelf-ne, ihub-ne, and blueprint artifacts.
    """
    data = request.get_json()
    
    device_type = data.get('device_type')
    shelf_type = data.get('shelf_type')
    sw_version = data.get('sw_version')
    
    if not all([device_type, shelf_type, sw_version]):
        return jsonify({
            'success': False,
            'error': 'device_type, shelf_type, and sw_version are required'
        }), 400
    
    try:
        urls = get_artifact_urls(device_type, shelf_type, sw_version)
        return jsonify({
            'success': True,
            'device_type': device_type,
            'shelf_type': shelf_type,
            'sw_version': sw_version,
            'urls': urls
        })
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error getting artifact URLs: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/artifacts/download', methods=['POST'])
def download_device_artifacts():
    """
    Download artifacts for a device configuration from Nokia Artifactory.
    
    Request body:
    {
        "device_type": "FANT-F",
        "shelf_type": "FX-4",
        "sw_version": "24.9",
        "artifact_types": ["shelf-ne", "ihub-ne", "blueprint"],  // optional, defaults to all
        "download_dir": "/path/to/download"  // optional
    }
    """
    data = request.get_json()
    
    device_type = data.get('device_type')
    shelf_type = data.get('shelf_type')
    sw_version = data.get('sw_version')
    artifact_types_str = data.get('artifact_types', ['shelf-ne', 'ihub-ne', 'blueprint'])
    download_dir = data.get('download_dir', './artifacts')
    
    if not all([device_type, shelf_type, sw_version]):
        return jsonify({
            'success': False,
            'error': 'device_type, shelf_type, and sw_version are required'
        }), 400
    
    try:
        # Convert string artifact types to enum
        artifact_types = []
        for at in artifact_types_str:
            if at == 'shelf-ne':
                artifact_types.append(ArtifactType.SHELF_NE)
            elif at == 'ihub-ne':
                artifact_types.append(ArtifactType.IHUB_NE)
            elif at == 'blueprint':
                artifact_types.append(ArtifactType.BLUEPRINT)
        
        downloader = ArtifactDownloader(download_dir=download_dir)
        results = downloader.download_all_artifacts(
            device_type=device_type,
            shelf_type=shelf_type,
            sw_version=sw_version,
            artifact_types=artifact_types
        )
        
        # Convert results to JSON-serializable format
        results_json = {}
        all_success = True
        for artifact_type, result in results.items():
            results_json[artifact_type.value] = {
                'success': result.success,
                'url': result.url,
                'local_path': result.local_path,
                'file_size': result.file_size,
                'error': result.error
            }
            if not result.success:
                all_success = False
        
        return jsonify({
            'success': all_success,
            'device_type': device_type,
            'shelf_type': shelf_type,
            'sw_version': sw_version,
            'results': results_json
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error downloading artifacts: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/artifacts/supported-devices', methods=['GET'])
def get_supported_devices():
    """Get list of supported device type and shelf type combinations"""
    devices = ArtifactDownloader.get_supported_devices()
    return jsonify({
        'success': True,
        'devices': devices,
        'count': len(devices)
    })


@app.route('/api/artifacts/validate', methods=['POST'])
def validate_device_config():
    """
    Validate if a device type and shelf type combination is supported.
    """
    data = request.get_json()
    
    device_type = data.get('device_type')
    shelf_type = data.get('shelf_type')
    
    if not all([device_type, shelf_type]):
        return jsonify({
            'success': False,
            'error': 'device_type and shelf_type are required'
        }), 400
    
    is_valid, error = ArtifactDownloader.validate_device_config(device_type, shelf_type)
    
    return jsonify({
        'success': True,
        'device_type': device_type,
        'shelf_type': shelf_type,
        'is_valid': is_valid,
        'error': error if not is_valid else None
    })


@app.route('/api/artifacts/list', methods=['POST'])
def list_artifacts_at_path():
    """
    List available artifact files for a device configuration.
    
    Request body:
    {
        "device_type": "FANT-F",
        "shelf_type": "FX-4",
        "sw_version": "24.9",
        "artifact_type": "shelf-ne"  // shelf-ne, ihub-ne, or blueprint
    }
    """
    data = request.get_json()
    
    device_type = data.get('device_type')
    shelf_type = data.get('shelf_type')
    sw_version = data.get('sw_version')
    artifact_type_str = data.get('artifact_type', 'shelf-ne')
    
    if not all([device_type, shelf_type, sw_version]):
        return jsonify({
            'success': False,
            'error': 'device_type, shelf_type, and sw_version are required'
        }), 400
    
    try:
        # Convert string to enum
        artifact_type_map = {
            'shelf-ne': ArtifactType.SHELF_NE,
            'ihub-ne': ArtifactType.IHUB_NE,
            'blueprint': ArtifactType.BLUEPRINT
        }
        artifact_type = artifact_type_map.get(artifact_type_str)
        if not artifact_type:
            return jsonify({
                'success': False,
                'error': f'Invalid artifact_type: {artifact_type_str}. Must be: shelf-ne, ihub-ne, or blueprint'
            }), 400
        
        downloader = ArtifactDownloader()
        url = downloader.get_artifact_url(device_type, shelf_type, sw_version, artifact_type)
        files = downloader.list_artifacts(device_type, shelf_type, sw_version, artifact_type)
        
        return jsonify({
            'success': True,
            'device_type': device_type,
            'shelf_type': shelf_type,
            'sw_version': sw_version,
            'artifact_type': artifact_type_str,
            'url': url,
            'files': files,
            'count': len(files)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error listing artifacts: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/artifacts/blueprint/versions', methods=['POST'])
def list_blueprint_versions():
    """
    List available Altiplano versions for a blueprint.
    
    Request body:
    {
        "shelf_family": "fx",  // fx, mf, sf, or df
        "sw_version": "24.9",
        "device_type": "DFMB-C",  // optional, for special handling
        "shelf_type": "DF-32"     // optional, for special handling
    }
    """
    data = request.get_json()
    
    shelf_family = data.get('shelf_family', '').lower()
    sw_version = data.get('sw_version')
    device_type = data.get('device_type')  # Optional
    shelf_type = data.get('shelf_type')  # Optional
    
    if not all([shelf_family, sw_version]):
        return jsonify({
            'success': False,
            'error': 'shelf_family and sw_version are required'
        }), 400
    
    if shelf_family not in ['fx', 'mf', 'sf', 'df']:
        return jsonify({
            'success': False,
            'error': f'Invalid shelf_family: {shelf_family}. Must be: fx, mf, sf, or df'
        }), 400
    
    try:
        downloader = ArtifactDownloader()
        versions = downloader.list_blueprint_versions(shelf_family, sw_version, device_type, shelf_type)
        
        return jsonify({
            'success': True,
            'shelf_family': shelf_family,
            'sw_version': sw_version,
            'device_type': device_type,
            'shelf_type': shelf_type,
            'versions': versions,
            'count': len(versions)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error listing blueprint versions: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/artifacts/download-blueprint', methods=['POST'])
def download_blueprint_by_family():
    """
    Download blueprint by shelf family, SW version, and optional Altiplano version.
    Blueprints are family-based (fx, mf, sf, df), not device-specific.
    For DFMB-C, pass device_type and shelf_type for special handling.
    
    Request body:
    {
        "shelf_family": "fx",           // fx, mf, sf, or df
        "sw_version": "24.9",           // Device SW version
        "ap_version": "24.12.0-REL_116", // Altiplano version (optional, defaults to latest REL)
        "device_type": "DFMB-C",        // optional, for special handling
        "shelf_type": "DF-32",          // optional, for special handling
        "download_dir": "/path/to/download"  // optional
    }
    """
    data = request.get_json()
    
    shelf_family = data.get('shelf_family', '').lower()
    sw_version = data.get('sw_version')
    ap_version = data.get('ap_version')  # Optional
    device_type = data.get('device_type')  # Optional
    shelf_type = data.get('shelf_type')  # Optional
    download_dir = data.get('download_dir', './artifacts')
    
    if not all([shelf_family, sw_version]):
        return jsonify({
            'success': False,
            'error': 'shelf_family and sw_version are required'
        }), 400
    
    if shelf_family not in ['fx', 'mf', 'sf', 'df']:
        return jsonify({
            'success': False,
            'error': f'Invalid shelf_family: {shelf_family}. Must be: fx, mf, sf, or df'
        }), 400
    
    try:
        downloader = ArtifactDownloader(download_dir=download_dir)
        result = downloader.download_blueprint(
            shelf_family=shelf_family,
            sw_version=sw_version,
            ap_version=ap_version,
            device_type=device_type,
            shelf_type=shelf_type
        )
        
        return jsonify({
            'success': result.success,
            'shelf_family': shelf_family,
            'sw_version': sw_version,
            'ap_version': ap_version or 'latest',
            'url': result.url,
            'local_path': result.local_path,
            'file_size': result.file_size,
            'error': result.error
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error downloading blueprint: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/artifacts/downloaded', methods=['GET'])
def list_downloaded_artifacts():
    """
    List all downloaded artifacts from the artifacts directory.
    Returns files grouped by type (shelf-ne, ihub-ne, blueprint, software).
    """
    download_dir = request.args.get('download_dir', './artifacts')
    
    result = {
        'success': True,
        'download_dir': os.path.abspath(download_dir),
        'artifacts': [],
        'count': 0
    }
    
    if not os.path.exists(download_dir):
        return jsonify(result)
    
    try:
        # Walk through the download directory and find all artifact files
        for root, dirs, files in os.walk(download_dir):
            for filename in files:
                # Only include .zip and .tar files
                if filename.endswith(('.zip', '.tar', '.tar.gz')):
                    filepath = os.path.join(root, filename)
                    file_size = os.path.getsize(filepath)
                    
                    # Determine artifact type based on filename and directory structure
                    filename_lower = filename.lower()
                    root_lower = root.lower()
                    
                    # Software packages (Lightspan-*.tar from ESAM)
                    if filename.startswith('Lightspan-') and filename.endswith('.tar'):
                        artifact_type = 'software'
                    # Processed blueprints (from shell script execution)
                    elif filename_lower.startswith('downloaded-ls-') or filename_lower.startswith('downloaded-'):
                        artifact_type = 'blueprint'
                    elif 'ihub' in filename_lower:
                        artifact_type = 'ihub-ne'
                    elif 'blueprint' in filename_lower:
                        # Skip raw blueprint-downloader zips - only show processed ones
                        if 'blueprint-downloader' in filename_lower:
                            continue  # Skip raw blueprint zips
                        artifact_type = 'blueprint'
                    elif 'ihub-ne' in root_lower or 'ihub_ne' in root_lower:
                        artifact_type = 'ihub-ne'
                    elif 'shelf-ne' in root_lower or 'shelf_ne' in root_lower:
                        artifact_type = 'shelf-ne'
                    elif 'software' in root_lower:
                        artifact_type = 'software'
                    elif 'blueprint' in root_lower:
                        # Skip files in blueprint folders that aren't the final downloaded-* files
                        if 'downloaded-' not in filename_lower:
                            continue
                        artifact_type = 'blueprint'
                    elif 'device-extension' in filename_lower:
                        # Device extension without "ihub" = shelf-ne
                        artifact_type = 'shelf-ne'
                    else:
                        artifact_type = 'unknown'
                    
                    result['artifacts'].append({
                        'filename': filename,
                        'path': filepath,
                        'type': artifact_type,
                        'size': file_size,
                        'modified': os.path.getmtime(filepath)
                    })
        
        # Sort by modification time (newest first)
        result['artifacts'].sort(key=lambda x: x['modified'], reverse=True)
        result['count'] = len(result['artifacts'])
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Error listing downloaded artifacts: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# ============================================================================
# API Routes - Full Workflow Execution
# ============================================================================

@app.route('/api/workflow/execute', methods=['POST'])
def execute_workflow():
    """Execute full turn-up workflow"""
    data = request.get_json()
    
    workflow_steps = data.get('steps', [])
    workflow_config = data.get('config', {})
    
    results = {
        'success': True,
        'steps_completed': [],
        'steps_failed': [],
        'details': {}
    }
    
    for step in workflow_steps:
        step_name = step.get('name')
        step_config = step.get('config', {})
        
        try:
            if step_name == 'prechecks':
                result = precheck_mgr.run_full_prechecks(**step_config)
            elif step_name == 'download_factory_image':
                result = cli_ops_mgr.download_factory_image(**step_config)
            elif step_name == 'apply_cto':
                result = cli_ops_mgr.apply_cto_configuration(**step_config)
            elif step_name == 'download_artifacts':
                result = altiplano_mgr.download_artifacts(**step_config)
            elif step_name == 'create_intent_profile':
                result = altiplano_mgr.create_intent_profile(**step_config)
            elif step_name == 'software_upgrade':
                result = altiplano_mgr.perform_software_upgrade(**step_config)
            else:
                result = {'success': False, 'error': f'Unknown step: {step_name}'}
            
            results['details'][step_name] = result
            
            if result.get('success'):
                results['steps_completed'].append(step_name)
            else:
                results['steps_failed'].append(step_name)
                results['success'] = False
                if not data.get('continue_on_failure', False):
                    break
                    
        except Exception as e:
            logger.exception(f"Error executing step {step_name}")
            results['steps_failed'].append(step_name)
            results['details'][step_name] = {'success': False, 'error': str(e)}
            results['success'] = False
            if not data.get('continue_on_failure', False):
                break
    
    return jsonify(results)


# ============================================================================
# API Routes - Background Jobs
# ============================================================================

@app.route('/api/jobs', methods=['GET'])
def list_jobs():
    """List all background jobs"""
    limit = request.args.get('limit', 50, type=int)
    job_type = request.args.get('type')
    
    if job_type:
        try:
            jt = JobType(job_type)
            jobs = job_manager.get_jobs_by_type(jt)
        except ValueError:
            jobs = job_manager.get_all_jobs(limit)
    else:
        jobs = job_manager.get_all_jobs(limit)
    
    return jsonify({
        'success': True,
        'jobs': [j.to_dict() for j in jobs],
        'running_count': len(job_manager.get_running_jobs())
    })


@app.route('/api/jobs/<job_id>', methods=['GET'])
def get_job(job_id):
    """Get job details by ID"""
    job = job_manager.get_job(job_id)
    if job:
        return jsonify({'success': True, 'job': job.to_dict()})
    return jsonify({'success': False, 'error': 'Job not found'}), 404


@app.route('/api/jobs/<job_id>/cancel', methods=['POST'])
def cancel_job(job_id):
    """Cancel a pending job"""
    if job_manager.cancel_job(job_id):
        return jsonify({'success': True, 'message': 'Job cancelled'})
    return jsonify({'success': False, 'error': 'Cannot cancel job (may already be running)'}), 400


@app.route('/api/jobs/email-config', methods=['POST'])
def configure_job_email():
    """Configure email settings for job notifications"""
    data = request.get_json()
    try:
        job_manager.configure_email(data)
        return jsonify({'success': True, 'message': 'Email configured'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/gici/comprehensive-debug/async', methods=['POST'])
def gici_comprehensive_debug_async():
    """
    Run comprehensive GICI debug as a background job.
    Returns immediately with job ID for status tracking.
    """
    data = request.get_json()
    
    if not data.get('terminal_server_ip'):
        return jsonify({
            'success': False, 
            'error': 'Terminal server IP is required'
        }), 400
    
    notify_email = data.get('notify_email')
    
    def run_debug_job(job=None, **params):
        """Job function that runs GICI debug"""
        config = create_gici_config(params)
        device_ip = params.get('device_ip', 'unknown')
        
        # Update progress
        if job:
            job_manager.update_progress(job.id, 10, "Connecting to GICI console...")
        
        result = gici_mgr.run_comprehensive_debug(config, device_ip)
        
        if job:
            job_manager.update_progress(job.id, 90, "Processing results...")
        
        return result
    
    # Submit job
    job = job_manager.submit_job(
        job_type=JobType.GICI_DEBUG,
        func=run_debug_job,
        kwargs=data,
        input_params={
            'device_ip': data.get('device_ip'),
            'gici_type': data.get('gici_type'),
            'terminal_server_ip': data.get('terminal_server_ip')
        },
        notify_email=notify_email
    )
    
    return jsonify({
        'success': True,
        'message': 'Job submitted',
        'job_id': job.id,
        'status_url': f'/api/jobs/{job.id}'
    })


@app.route('/api/prechecks/full/async', methods=['POST'])
def run_full_prechecks_async():
    """
    Run full prechecks as a background job.
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'Device IP is required'}), 400
    
    notify_email = data.get('notify_email')
    
    def run_precheck_job(job=None, **params):
        """Job function that runs prechecks"""
        if job:
            job_manager.update_progress(job.id, 10, "Starting reachability check...")
        
        result = precheck_mgr.run_full_prechecks(
            device_ip=params['device_ip'],
            username=params.get('username', 'admin'),
            password=params.get('password', 'admin'),
            port=params.get('port', 22)
        )
        
        if job:
            job_manager.update_progress(job.id, 80, "Prechecks complete")
        
        # Handle GICI fallback if needed
        gici_config = params.get('gici_config')
        if not result.get('success') and gici_config and gici_config.get('enabled'):
            if job:
                job_manager.update_progress(job.id, 85, "Running GICI fallback...")
            
            from modules.gici import create_gici_config
            config = create_gici_config(gici_config)
            gici_result = gici_mgr.debug_reachability(config, params['device_ip'])
            result['gici_fallback'] = {
                'enabled': True,
                'executed': True,
                'result': gici_result
            }
        
        return result
    
    job = job_manager.submit_job(
        job_type=JobType.PRECHECKS,
        func=run_precheck_job,
        kwargs=data,
        input_params={'device_ip': device_ip},
        notify_email=notify_email
    )
    
    return jsonify({
        'success': True,
        'message': 'Prechecks job submitted',
        'job_id': job.id,
        'status_url': f'/api/jobs/{job.id}'
    })


@app.route('/api/workflow/execute/async', methods=['POST'])
def execute_workflow_async():
    """
    Run full turn-up workflow as a background job.
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'Device IP is required'}), 400
    
    notify_email = data.get('notify_email')
    
    def run_workflow_job(job=None, **params):
        """Job function that runs full workflow"""
        results = {
            'success': True,
            'steps_completed': [],
            'steps_failed': [],
            'details': {}
        }
        
        steps = params.get('steps', ['prechecks', 'factory_image', 'cto_config'])
        total_steps = len(steps)
        
        for idx, step in enumerate(steps):
            progress = int((idx / total_steps) * 100)
            if job:
                job_manager.update_progress(job.id, progress, f"Running {step}...")
            
            try:
                if step == 'prechecks':
                    step_result = precheck_mgr.run_full_prechecks(
                        device_ip=params['device_ip'],
                        username=params.get('username', 'admin'),
                        password=params.get('password', 'admin'),
                        port=params.get('port', 22)
                    )
                elif step == 'factory_image':
                    step_result = cli_ops_mgr.download_factory_image(
                        device_ip=params['device_ip'],
                        username=params.get('username', 'admin'),
                        password=params.get('password', 'admin'),
                        image_url=params.get('image_url', ''),
                        destination_path=params.get('destination_path', '/cf3/')
                    )
                elif step == 'cto_config':
                    step_result = cli_ops_mgr.apply_cto_config(
                        device_ip=params['device_ip'],
                        username=params.get('username', 'admin'),
                        password=params.get('password', 'admin'),
                        config_data=params.get('cto_config', {})
                    )
                else:
                    step_result = {'success': False, 'error': f'Unknown step: {step}'}
                
                results['details'][step] = step_result
                if step_result.get('success'):
                    results['steps_completed'].append(step)
                else:
                    results['steps_failed'].append(step)
                    results['success'] = False
                    if not params.get('continue_on_failure'):
                        break
                        
            except Exception as e:
                results['details'][step] = {'success': False, 'error': str(e)}
                results['steps_failed'].append(step)
                results['success'] = False
                if not params.get('continue_on_failure'):
                    break
        
        return results
    
    job = job_manager.submit_job(
        job_type=JobType.FULL_WORKFLOW,
        func=run_workflow_job,
        kwargs=data,
        input_params={'device_ip': device_ip, 'steps': data.get('steps', [])},
        notify_email=notify_email
    )
    
    return jsonify({
        'success': True,
        'message': 'Workflow job submitted',
        'job_id': job.id,
        'status_url': f'/api/jobs/{job.id}'
    })


# ============================================================================
# API Routes - Image Management
# ============================================================================

@app.route('/api/image/check', methods=['POST'])
def check_image():
    """
    Check current device image and detect BB (Bad Boot) images.
    
    Connects via SSH to IHUB (port 922) and runs 'show version'.
    
    Request JSON:
    - device_ip: str (required)
    - port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    
    Returns:
    - success: bool
    - image_info: dict with version, is_bb, etc.
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'device_ip is required'}), 400
    
    port = data.get('port', 922)
    username = data.get('username', 'admin')
    password = data.get('password', 'admin')
    
    try:
        result = check_device_image(device_ip, port, username, password)
        return jsonify(result)
    except Exception as e:
        logger.exception("Image check failed")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/image/workflow', methods=['POST'])
def run_image_workflow():
    """
    Run image upgrade/downgrade workflow.
    
    Request JSON:
    - device_ip: str (required)
    - port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    - use_current_as_source: bool (default True) - use current image as source
    - source_image_url: str (optional) - download source image from this URL
    - target_image_url: str (optional) - download target image from this URL
    - ftp_username: str (optional) - FTP server username
    - ftp_password: str (optional) - FTP server password
    - skip_image_operation: bool (default False) - skip and proceed to Altiplano
    
    Returns workflow result with steps completed.
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'device_ip is required'}), 400
    
    # Build config dict
    config = {
        'device_ip': device_ip,
        'device_port': data.get('port', 922),
        'username': data.get('username', 'admin'),
        'password': data.get('password', 'admin'),
        'use_current_as_source': data.get('use_current_as_source', True),
        'source_image_url': data.get('source_image_url', ''),
        'target_image_url': data.get('target_image_url', ''),
        'ftp_username': data.get('ftp_username', 'anonymous'),
        'ftp_password': data.get('ftp_password', ''),
        'skip_image_operation': data.get('skip_image_operation', False)
    }
    
    try:
        result = run_image_upgrade(config)
        return jsonify(result)
    except Exception as e:
        logger.exception("Image workflow failed")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/image/workflow/async', methods=['POST'])
def run_image_workflow_async():
    """
    Run image workflow as async background job.
    
    Same parameters as /api/image/workflow, plus:
    - notify_email: str (optional) - email to notify on completion
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'device_ip is required'}), 400
    
    notify_email = data.get('notify_email')
    
    # Build config dict
    config = {
        'device_ip': device_ip,
        'device_port': data.get('port', 922),
        'username': data.get('username', 'admin'),
        'password': data.get('password', 'admin'),
        'use_current_as_source': data.get('use_current_as_source', True),
        'source_image_url': data.get('source_image_url', ''),
        'target_image_url': data.get('target_image_url', ''),
        'ftp_username': data.get('ftp_username', 'anonymous'),
        'ftp_password': data.get('ftp_password', ''),
        'skip_image_operation': data.get('skip_image_operation', False)
    }
    
    def run_job(**kwargs):
        return run_image_upgrade(kwargs)
    
    job = job_manager.submit_job(
        job_type=JobType.FACTORY_IMAGE,
        func=run_job,
        kwargs=config,
        input_params={'device_ip': device_ip, 'target_image': data.get('target_image_url', '')},
        notify_email=notify_email
    )
    
    return jsonify({
        'success': True,
        'message': 'Image workflow job submitted',
        'job_id': job.id,
        'status_url': f'/api/jobs/{job.id}'
    })


@app.route('/api/image/download', methods=['POST'])
def download_image():
    """
    Download an image to the device.
    
    Request JSON:
    - device_ip: str (required)
    - port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    - image_url: str (required) - URL to download from (ftp://server/path/image.tim)
    - ftp_username: str (optional)
    - ftp_password: str (optional)
    - destination: str (default '/cf3:/')
    - verify_checksum: bool (default False)
    - expected_checksum: str (optional)
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    image_url = data.get('image_url')
    
    if not device_ip or not image_url:
        return jsonify({'success': False, 'error': 'device_ip and image_url are required'}), 400
    
    from modules.image_manager import ImageDownloadConfig
    
    config = ImageWorkflowConfig(
        device_ip=device_ip,
        device_port=data.get('port', 922),
        username=data.get('username', 'admin'),
        password=data.get('password', 'admin')
    )
    
    download_config = ImageDownloadConfig.from_url(
        image_url,
        data.get('ftp_username', 'anonymous'),
        data.get('ftp_password', '')
    )
    download_config.destination_path = data.get('destination', '/cf3:/')
    download_config.verify_checksum = data.get('verify_checksum', False)
    download_config.expected_checksum = data.get('expected_checksum', '')
    
    manager = ImageManager(config)
    
    try:
        success, msg = manager.connect()
        if not success:
            return jsonify({'success': False, 'error': f'Connection failed: {msg}'}), 500
        
        success, result = manager.download_image(download_config)
        manager.disconnect()
        
        if success:
            return jsonify({'success': True, 'file_path': result})
        else:
            return jsonify({'success': False, 'error': result}), 500
            
    except Exception as e:
        logger.exception("Image download failed")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        manager.disconnect()


@app.route('/api/image/activate', methods=['POST'])
def activate_image():
    """
    Activate an image on the device.
    
    Request JSON:
    - device_ip: str (required)
    - port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    - image_path: str (required) - path to image on device (e.g., cf3:/image.tim)
    - partition: str (default 'primary') - 'primary' or 'secondary'
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    image_path = data.get('image_path')
    
    if not device_ip or not image_path:
        return jsonify({'success': False, 'error': 'device_ip and image_path are required'}), 400
    
    partition = data.get('partition', 'primary')
    
    config = ImageWorkflowConfig(
        device_ip=device_ip,
        device_port=data.get('port', 922),
        username=data.get('username', 'admin'),
        password=data.get('password', 'admin')
    )
    
    manager = ImageManager(config)
    
    try:
        success, msg = manager.connect()
        if not success:
            return jsonify({'success': False, 'error': f'Connection failed: {msg}'}), 500
        
        success, result = manager.activate_image(image_path, partition)
        manager.disconnect()
        
        if success:
            return jsonify({'success': True, 'message': result})
        else:
            return jsonify({'success': False, 'error': result}), 500
            
    except Exception as e:
        logger.exception("Image activation failed")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        manager.disconnect()


@app.route('/api/image/list', methods=['POST'])
def list_images():
    """
    List images on device storage.
    
    Request JSON:
    - device_ip: str (required)
    - port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    - path: str (default 'cf3:/') - storage path to list
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'device_ip is required'}), 400
    
    path = data.get('path', 'cf3:/')
    
    config = ImageWorkflowConfig(
        device_ip=device_ip,
        device_port=data.get('port', 922),
        username=data.get('username', 'admin'),
        password=data.get('password', 'admin')
    )
    
    manager = ImageManager(config)
    
    try:
        success, msg = manager.connect()
        if not success:
            return jsonify({'success': False, 'error': f'Connection failed: {msg}'}), 500
        
        success, images = manager.get_image_list(path)
        manager.disconnect()
        
        if success:
            return jsonify({'success': True, 'images': images})
        else:
            return jsonify({'success': False, 'error': 'Failed to list images'}), 500
            
    except Exception as e:
        logger.exception("Image listing failed")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        manager.disconnect()


# ============================================================================
# API Routes - Software Management (Download/Activate/Commit)
# ============================================================================

@app.route('/api/software/ports', methods=['POST'])
def check_software_ports_api():
    """
    Check which ports are available for software operations.
    
    Request JSON:
    - device_ip: str (required)
    
    Returns:
    - ports.netconf_832: bool
    - ports.cli_940: bool
    - recommended_method: 'netconf' | 'cli' | 'none'
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    
    if not device_ip:
        return jsonify({'success': False, 'error': 'device_ip is required'}), 400
    
    try:
        result = check_software_ports(device_ip)
        return jsonify(result)
    except Exception as e:
        logger.exception("Port check failed")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/software/download', methods=['POST'])
def software_download():
    """
    Download software to device via NETCONF (port 832) or CLI macros (port 940).
    
    Request JSON:
    - device_ip: str (required)
    - build_url: str (required) - URL to download from (http/ftp)
    - sw_name: str (required) - Software revision name (e.g., L6GQAH62.599)
    - default_datastore: bool (default True) - Clean config DB on activation
    - verify_enable: bool (default False) - Verify software after download
    - prefer_netconf: bool (default True) - Try NETCONF first
    - netconf_username/password: str (optional)
    - cli_username/password: str (optional)
    
    Returns workflow result with download status.
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    build_url = data.get('build_url')
    sw_name = data.get('sw_name')
    
    if not all([device_ip, build_url, sw_name]):
        return jsonify({
            'success': False, 
            'error': 'device_ip, build_url, and sw_name are required'
        }), 400
    
    config = {
        'device_ip': device_ip,
        'build_url': build_url,
        'sw_name': sw_name,
        'default_datastore': data.get('default_datastore', True),
        'verify_enable': data.get('verify_enable', False),
        'prefer_netconf': data.get('prefer_netconf', True),
        'netconf_username': data.get('netconf_username', 'admin'),
        'netconf_password': data.get('netconf_password', 'admin'),
        'cli_username': data.get('cli_username', 'cli_user'),
        'cli_password': data.get('cli_password', 'cli_user')
    }
    
    try:
        result = download_software(config)
        return jsonify(result)
    except Exception as e:
        logger.exception("Software download failed")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/software/download/async', methods=['POST'])
def software_download_async():
    """
    Run software download as async background job.
    
    Same parameters as /api/software/download, plus:
    - notify_email: str (optional) - email to notify on completion
    """
    data = request.get_json()
    device_ip = data.get('device_ip')
    build_url = data.get('build_url')
    sw_name = data.get('sw_name')
    
    if not all([device_ip, build_url, sw_name]):
        return jsonify({
            'success': False, 
            'error': 'device_ip, build_url, and sw_name are required'
        }), 400
    
    notify_email = data.get('notify_email')
    
    config = {
        'device_ip': device_ip,
        'build_url': build_url,
        'sw_name': sw_name,
        'default_datastore': data.get('default_datastore', True),
        'verify_enable': data.get('verify_enable', False),
        'prefer_netconf': data.get('prefer_netconf', True),
        # NETCONF credentials (Port 832 - shelf-ne NETCONF)
        'netconf_username': data.get('netconf_username', 'admin'),
        'netconf_password': data.get('netconf_password', 'admin'),
        'netconf_password2': data.get('netconf_password2', ''),
        # CLI/Macros credentials (Port 940 - shelf-ne CLI: cli_user=macros, techsupport=CLI)
        'cli_username': data.get('cli_username', 'cli_user'),
        'cli_password': data.get('cli_password', 'cli_user'),
        'cli_password2': data.get('cli_password2', '')
    }
    
    def run_job(**kwargs):
        return download_software(kwargs)
    
    job = job_manager.submit_job(
        job_type=JobType.FACTORY_IMAGE,  # Reuse FACTORY_IMAGE type for software
        func=run_job,
        kwargs=config,
        input_params={'device_ip': device_ip, 'sw_name': sw_name, 'build_url': build_url},
        notify_email=notify_email
    )
    
    return jsonify({
        'success': True,
        'message': 'Software download job submitted',
        'job_id': job.id,
        'status_url': f'/api/jobs/{job.id}'
    })


# ============================================================================
# ESAM Package API
# ============================================================================

@app.route('/api/esam/packages', methods=['POST'])
def find_esam_packages():
    """
    Find software packages from ESAM FTP server.
    
    Request body:
    {
        "device_type": "DFMB-C",
        "family": "df",
        "target_version": "26.6",     # optional
        "min_version": "26.3"         # optional - minimum version (e.g., Altiplano version)
    }
    
    Returns list of available packages sorted by version (newest first).
    """
    from modules.software_manager import find_esam_packages as _find_esam_packages
    
    data = request.get_json()
    device_type = data.get('device_type')
    family = data.get('family')
    
    if not device_type or not family:
        return jsonify({
            'success': False,
            'error': 'device_type and family are required'
        }), 400
    
    try:
        result = _find_esam_packages(
            device_type=device_type,
            family=family,
            target_version=data.get('target_version'),
            min_version=data.get('min_version'),
            include_daily=data.get('include_daily', True)
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error finding ESAM packages")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/esam/download', methods=['POST'])
def download_esam_package():
    """
    Download a software package from ESAM FTP server.
    Uses background job for large files.
    
    Request body:
    {
        "package_url": "https://fn-antwerp..../Lightspan-DF-CFXR-F_26.6-204.tar",
        "output_dir": "backend/artifacts/software",  # optional
        "device_type": "DFMB-C",
        "family": "df",
        "async": true  # optional - use job system for background download
    }
    """
    from modules.software_manager import download_esam_package as _download_esam_package
    
    data = request.get_json()
    package_url = data.get('package_url')
    
    if not package_url:
        return jsonify({
            'success': False,
            'error': 'package_url is required'
        }), 400
    
    # Default output directory - use the backend directory
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    output_dir = data.get('output_dir', os.path.join(backend_dir, 'artifacts', 'software'))
    use_async = data.get('async', True)  # Default to async for large files
    
    if use_async:
        # Run download as background job
        def run_download(**kwargs):
            # Remove 'job' parameter injected by job_manager
            kwargs.pop('job', None)
            return _download_esam_package(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,  # Reuse for software downloads
            func=run_download,
            kwargs={
                'package_url': package_url,
                'output_dir': output_dir,
                'device_type': data.get('device_type', ''),
                'family': data.get('family', '')
            },
            input_params={'package_url': package_url}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': 'Download started in background',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous download (for smaller files or testing)
    try:
        result = _download_esam_package(
            package_url=package_url,
            output_dir=output_dir,
            device_type=data.get('device_type', ''),
            family=data.get('family', '')
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error downloading ESAM package")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/altiplano/version', methods=['GET'])
def get_altiplano_version():
    """
    Get the captured Altiplano version from the last login.
    
    Returns:
    {
        "version": "26.6.0",
        "major_release": "26.6",
        "captured": true
    }
    """
    # Use a global or session-stored manager instance if available
    # For now, return from environment or last known state
    version_info = {
        'version': os.environ.get('ALTIPLANO_VERSION'),
        'major_release': os.environ.get('ALTIPLANO_MAJOR_RELEASE'),
        'captured': os.environ.get('ALTIPLANO_VERSION') is not None
    }
    return jsonify(version_info)


@app.route('/api/altiplano/upload-software', methods=['POST'])
def upload_device_software():
    """
    Upload device software to Altiplano and create multi-board package.
    
    Request body:
    {
        "altiplano_url": "https://10.131.211.24",
        "username": "admin",
        "password": "password",
        "software_files": ["/path/to/Lightspan-SF-SFMB-A_26.3-105.tar"],
        "package_name": "SFMB-A_26.3",  // optional
        "create_multiboard": true,       // optional, default true
        "async": true                    // optional, default true
    }
    
    Returns:
    {
        "success": true,
        "job_id": "...",  // if async
        "imported_software": ["Lightspan-SF-SFMB-A_26.3-105"],
        "multiboard_package": "SFMB-A_26.3"
    }
    """
    data = request.get_json()
    
    # Required fields
    altiplano_url = data.get('altiplano_url')
    username = data.get('username')
    password = data.get('password')
    software_files = data.get('software_files', [])
    
    if not altiplano_url or not username or not password:
        return jsonify({
            'success': False,
            'error': 'altiplano_url, username, and password are required'
        }), 400
    
    if not software_files:
        return jsonify({
            'success': False,
            'error': 'software_files list is required'
        }), 400
    
    # Optional fields
    package_name = data.get('package_name')
    create_multiboard = data.get('create_multiboard', True)
    use_async = data.get('async', True)
    headless = data.get('headless', True)  # Default to headless
    
    if use_async:
        # Run as background job
        def run_upload(**kwargs):
            kwargs.pop('job', None)  # Remove job parameter injected by job_manager
            return altiplano_mgr.upload_device_software(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,  # Reuse for software operations
            func=run_upload,
            kwargs={
                'altiplano_url': altiplano_url,
                'username': username,
                'password': password,
                'software_files': software_files,
                'package_name': package_name,
                'create_multiboard': create_multiboard,
                'headless': headless
            },
            input_params={'software_files': software_files, 'package_name': package_name}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': 'Software upload started in background',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous upload
    try:
        result = altiplano_mgr.upload_device_software(
            altiplano_url=altiplano_url,
            username=username,
            password=password,
            software_files=software_files,
            package_name=package_name,
            create_multiboard=create_multiboard,
            headless=headless
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error uploading device software")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/altiplano/navigate-intent', methods=['POST'])
def navigate_to_intent():
    """
    Navigate to a specific intent type in Altiplano.
    
    Request body:
    {
        "altiplano_url": "https://...",
        "username": "admin",
        "password": "...",
        "intent_type": "device-df",  // e.g., device-sf, device-config-df, uplink-connection
        "target_release": "2606",    // e.g., 2603, 2606
        "headless": false,           // Optional, default false for debugging
        "async": true                // Optional, default true
    }
    """
    data = request.get_json()
    
    # Required fields
    altiplano_url = data.get('altiplano_url')
    username = data.get('username')
    password = data.get('password')
    intent_type = data.get('intent_type')
    target_release = data.get('target_release')
    
    if not all([altiplano_url, username, password, intent_type, target_release]):
        return jsonify({
            'success': False,
            'error': 'altiplano_url, username, password, intent_type, and target_release are required'
        }), 400
    
    # Optional fields
    use_async = data.get('async', True)
    headless = data.get('headless', False)  # Default to non-headless for debugging
    
    if use_async:
        # Run as background job
        def run_navigate(**kwargs):
            kwargs.pop('job', None)  # Remove job parameter injected by job_manager
            return altiplano_mgr.navigate_to_intent_type(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,  # Reuse for intent operations
            func=run_navigate,
            kwargs={
                'altiplano_url': altiplano_url,
                'username': username,
                'password': password,
                'intent_type': intent_type,
                'target_release': target_release,
                'headless': headless
            },
            input_params={'intent_type': intent_type, 'target_release': target_release}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': f'Navigating to intent {intent_type}',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous execution
    try:
        result = altiplano_mgr.navigate_to_intent_type(
            altiplano_url=altiplano_url,
            username=username,
            password=password,
            intent_type=intent_type,
            target_release=target_release,
            headless=headless
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error navigating to intent")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/altiplano/create-device-intent', methods=['POST'])
def create_device_intent():
    """
    Create a device-xx intent in Altiplano.
    
    This endpoint assumes the browser is already on the device intent page
    (after calling navigate-intent).
    
    Request body:
    {
        "device_name": "nt-a-shelf1",
        "device_type": "FANT-F",        // FANT-F/G/H/M, LANT-A, LBNT-A, LMNT-A/B/C/D, SFMB-A/B, DFMB-C
        "shelf_type": "FX-4",           // FX-4/8/16, MF-2/8/14, SF-8, DF-32
        "version": "26.6",              // Software version
        "ihub_version": "26.6",         // iHub version
        "ip_address": "10.131.1.100",   // Device IP address
        "fallback_oam_profile": "my-oam-profile",  // Optional: Fallback OAM profile name
        "boards_config": [              // Optional: Custom boards configuration
            {"slot_name": "NTA", "planned_type": null},
            {"slot_name": "NTB", "planned_type": null}
        ],
        "async": true                   // Optional, default true
    }
    """
    data = request.get_json()
    
    # Required fields
    device_name = data.get('device_name')
    device_type = data.get('device_type')
    shelf_type = data.get('shelf_type')
    version = data.get('version')
    ihub_version = data.get('ihub_version')
    ip_address = data.get('ip_address')
    
    if not all([device_name, device_type, shelf_type, version, ihub_version, ip_address]):
        return jsonify({
            'success': False,
            'error': 'device_name, device_type, shelf_type, version, ihub_version, and ip_address are required'
        }), 400
    
    # Optional fields
    fallback_oam_profile = data.get('fallback_oam_profile')
    boards_config = data.get('boards_config')
    use_async = data.get('async', True)
    
    if use_async:
        # Run as background job
        def run_create(**kwargs):
            kwargs.pop('job', None)  # Remove job parameter injected by job_manager
            return altiplano_mgr.create_device_intent(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,
            func=run_create,
            kwargs={
                'device_name': device_name,
                'device_type': device_type,
                'shelf_type': shelf_type,
                'version': version,
                'ihub_version': ihub_version,
                'ip_address': ip_address,
                'fallback_oam_profile': fallback_oam_profile,
                'boards_config': boards_config
            },
            input_params={'device_name': device_name, 'device_type': device_type}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': f'Creating device intent: {device_name}',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous execution
    try:
        result = altiplano_mgr.create_device_intent(
            device_name=device_name,
            device_type=device_type,
            shelf_type=shelf_type,
            version=version,
            ihub_version=ihub_version,
            ip_address=ip_address,
            fallback_oam_profile=fallback_oam_profile,
            boards_config=boards_config
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error creating device intent")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/altiplano/create-device-config-intent', methods=['POST'])
def create_device_config_intent():
    """
    Create a device-config-xx intent in Altiplano.
    
    This endpoint assumes the browser is already on the device-config intent page
    (after calling navigate-intent with device-config-xx intent type).
    
    Request body:
    {
        "device_name": "nt-a-shelf1",   // Device name from existing device-xx intent
        "ntp_profile": "my-ntp-profile", // NTP Server Profile name
        "async": true                    // Optional, default true
    }
    """
    data = request.get_json()
    
    # Required fields
    device_name = data.get('device_name')
    ntp_profile = data.get('ntp_profile')
    
    if not all([device_name, ntp_profile]):
        return jsonify({
            'success': False,
            'error': 'device_name and ntp_profile are required'
        }), 400
    
    use_async = data.get('async', True)
    
    if use_async:
        # Run as background job
        def run_create(**kwargs):
            kwargs.pop('job', None)  # Remove job parameter injected by job_manager
            return altiplano_mgr.create_device_config_intent(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,
            func=run_create,
            kwargs={
                'device_name': device_name,
                'ntp_profile': ntp_profile
            },
            input_params={'device_name': device_name, 'ntp_profile': ntp_profile}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': f'Creating device config intent for: {device_name}',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous execution
    try:
        result = altiplano_mgr.create_device_config_intent(
            device_name=device_name,
            ntp_profile=ntp_profile
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error creating device config intent")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/altiplano/create-uplink-connection-intent', methods=['POST'])
def create_uplink_connection_intent():
    """
    Create an uplink-connection intent in Altiplano.
    
    This endpoint assumes the browser is already on the uplink-connection intent page
    (after calling navigate-intent with uplink-connection intent type).
    
    Request body:
    {
        "device_name": "nt-a-shelf1",           // Device name from existing device-xx intent
        "connector_profile": "my-connector",     // Optional: Connector Port Profile name
        "uplink_ports": [                        // List of uplink port configurations
            {"port_name": "1/1/c1/1", "l1_profile": "25GE"},
            {"port_name": "1/1/c1/2", "l1_profile": "10GE"}
        ],
        "async": true                            // Optional, default true
    }
    """
    data = request.get_json()
    
    # Required fields
    device_name = data.get('device_name')
    uplink_ports = data.get('uplink_ports', [])
    
    if not device_name:
        return jsonify({
            'success': False,
            'error': 'device_name is required'
        }), 400
    
    if not uplink_ports or len(uplink_ports) == 0:
        return jsonify({
            'success': False,
            'error': 'At least one uplink port is required'
        }), 400
    
    # Optional fields
    connector_profile = data.get('connector_profile')
    use_async = data.get('async', True)
    
    if use_async:
        # Run as background job
        def run_create(**kwargs):
            kwargs.pop('job', None)  # Remove job parameter injected by job_manager
            return altiplano_mgr.create_uplink_connection_intent(**kwargs)
        
        job = job_manager.submit_job(
            job_type=JobType.FACTORY_IMAGE,
            func=run_create,
            kwargs={
                'device_name': device_name,
                'connector_profile': connector_profile,
                'uplink_ports': uplink_ports
            },
            input_params={'device_name': device_name, 'ports_count': len(uplink_ports)}
        )
        
        return jsonify({
            'success': True,
            'async': True,
            'message': f'Creating uplink connection intent for: {device_name}',
            'job_id': job.id,
            'status_url': f'/api/jobs/{job.id}'
        })
    
    # Synchronous execution
    try:
        result = altiplano_mgr.create_uplink_connection_intent(
            device_name=device_name,
            connector_profile=connector_profile,
            uplink_ports=uplink_ports
        )
        return jsonify(result)
    except Exception as e:
        logger.exception("Error creating uplink connection intent")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# ============================================================================
# Static File Serving
# ============================================================================

@app.route('/')
def serve_frontend():
    """Serve the frontend"""
    return send_from_directory('../frontend', 'index.html')


@app.route('/<path:path>')
def serve_static(path):
    """Serve static files"""
    return send_from_directory('../frontend', path)


# ============================================================================
# Graceful Shutdown Handler
# ============================================================================

def graceful_shutdown(signum=None, frame=None):
    """Clean up resources on shutdown"""
    logger.info("Shutting down IGNITE server gracefully...")
    
    # Clean up Altiplano manager (quit any open browser sessions)
    try:
        if hasattr(altiplano_mgr, 'driver') and altiplano_mgr.driver:
            altiplano_mgr.driver.quit()
            logger.info("Closed Selenium browser session")
    except Exception as e:
        logger.warning(f"Error closing browser: {e}")
    
    # Clean up job manager
    try:
        job_manager.shutdown()
        logger.info("Job manager stopped")
    except Exception as e:
        logger.warning(f"Error stopping job manager: {e}")
    
    logger.info("IGNITE shutdown complete")
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, graceful_shutdown)
signal.signal(signal.SIGTERM, graceful_shutdown)

# Register atexit handler for normal exits
atexit.register(graceful_shutdown)

# ============================================================================
# Main
# ============================================================================

if __name__ == '__main__':
    port = int(os.environ.get('IGNITE_PORT', 5000))
    debug = os.environ.get('IGNITE_DEBUG', 'true').lower() == 'true'
    
    logger.info(f"Starting IGNITE server on port {port}")
    # Disable reloader to prevent dual process issues
    app.run(host='0.0.0.0', port=port, debug=debug, use_reloader=False)
