"""
IGNITE - GICI Debug Commands and Analysis Module
Contains debug commands, output parsing, and diagnostic analysis
"""

import json
import re
import os
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import logging

logger = logging.getLogger('IGNITE.GICI.Debug')

# Output storage directory
DEBUG_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'debug_outputs')


@dataclass
class DebugResult:
    """Container for debug command results"""
    command: str
    output: str
    timestamp: str
    success: bool
    parsed_data: Dict[str, Any] = field(default_factory=dict)
    diagnosis: str = ""
    recommendations: List[str] = field(default_factory=list)


class Core0DebugCommands:
    """Debug commands for Core-0 (Linux shell)"""
    
    # Primary build check command
    SWIM_DUMP = "swim_dump --json"
    
    # Alternative build check via shelf-ne CLI
    CONFD_CLI_LOGIN = "confd_cli -u techsupport"
    SHOW_SOFTWARE = "show hardware-state component Chassis software software application_software"
    CONFD_CLI_EXIT = "exit"
    
    # Path checks
    CHECK_SW_PATH = "ls -la /isam/software/"
    CHECK_IHUB_PATH = "ls -la /mnt/cf/ihub/"
    
    # System info
    HOSTNAME = "hostname"
    UNAME = "uname -a"
    UPTIME = "uptime"
    MEMORY = "free -h"
    DISK = "df -h"


class Core1DebugCommands:
    """Debug commands for Core-1 (IHUB MD-CLI)"""
    
    # Version check (MS image vs black build)
    SHOW_VERSION = "show version"
    
    # Management interface status
    SHOW_ROUTER_INTERFACE = "show router interface"
    
    # Service status
    SHOW_SERVICE_USING = "/show service service-using"
    SHOW_SAP_USING = "/show service sap-using"
    
    # Port/LAG status
    SHOW_PORT = "/show port"
    SHOW_LAG = "/show lag"
    
    # Routing and connectivity
    SHOW_ROUTE_TABLE = "/show router route-table"
    SHOW_STATIC_ROUTE = "/show router static-route"
    SHOW_ARP = "/show router arp"
    
    # System info
    SHOW_SYSTEM_INFO = "show system information"
    SHOW_CHASSIS = "/show chassis"


class DebugOutputStorage:
    """Handles storage of debug outputs for user review"""
    
    def __init__(self, output_dir: str = None):
        self.output_dir = output_dir or DEBUG_OUTPUT_DIR
        os.makedirs(self.output_dir, exist_ok=True)
    
    def save_debug_session(self, device_ip: str, gici_type: str, 
                           results: List[DebugResult]) -> str:
        """
        Save debug session results to file
        
        Returns:
            Path to the saved file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"debug_{device_ip.replace('.', '_')}_{gici_type}_{timestamp}.json"
        filepath = os.path.join(self.output_dir, filename)
        
        session_data = {
            'device_ip': device_ip,
            'gici_type': gici_type,
            'timestamp': datetime.now().isoformat(),
            'results': [
                {
                    'command': r.command,
                    'output': r.output,
                    'timestamp': r.timestamp,
                    'success': r.success,
                    'parsed_data': r.parsed_data,
                    'diagnosis': r.diagnosis,
                    'recommendations': r.recommendations
                }
                for r in results
            ],
            'summary': self._generate_summary(results)
        }
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(session_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Debug session saved to {filepath}")
        return filepath
    
    def _generate_summary(self, results: List[DebugResult]) -> Dict[str, Any]:
        """Generate summary of debug session"""
        issues = []
        recommendations = []
        
        for r in results:
            if r.diagnosis:
                issues.append({
                    'command': r.command,
                    'diagnosis': r.diagnosis
                })
            recommendations.extend(r.recommendations)
        
        return {
            'total_commands': len(results),
            'successful_commands': sum(1 for r in results if r.success),
            'issues_found': len(issues),
            'issues': issues,
            'recommendations': list(set(recommendations))  # deduplicate
        }
    
    def get_latest_debug_session(self, device_ip: str = None) -> Optional[Dict]:
        """Get the latest debug session, optionally filtered by device IP"""
        try:
            files = os.listdir(self.output_dir)
            debug_files = [f for f in files if f.startswith('debug_') and f.endswith('.json')]
            
            if device_ip:
                ip_pattern = device_ip.replace('.', '_')
                debug_files = [f for f in debug_files if ip_pattern in f]
            
            if not debug_files:
                return None
            
            # Sort by modification time, get latest
            debug_files.sort(key=lambda f: os.path.getmtime(
                os.path.join(self.output_dir, f)
            ), reverse=True)
            
            latest_file = os.path.join(self.output_dir, debug_files[0])
            with open(latest_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error reading debug session: {e}")
            return None
    
    def list_debug_sessions(self, limit: int = 20) -> List[Dict]:
        """List recent debug sessions"""
        try:
            files = os.listdir(self.output_dir)
            debug_files = [f for f in files if f.startswith('debug_') and f.endswith('.json')]
            
            # Sort by modification time
            debug_files.sort(key=lambda f: os.path.getmtime(
                os.path.join(self.output_dir, f)
            ), reverse=True)
            
            sessions = []
            for f in debug_files[:limit]:
                filepath = os.path.join(self.output_dir, f)
                with open(filepath, 'r', encoding='utf-8') as file:
                    data = json.load(file)
                    sessions.append({
                        'filename': f,
                        'device_ip': data.get('device_ip'),
                        'gici_type': data.get('gici_type'),
                        'timestamp': data.get('timestamp'),
                        'issues_found': data.get('summary', {}).get('issues_found', 0)
                    })
            
            return sessions
        except Exception as e:
            logger.error(f"Error listing debug sessions: {e}")
            return []
    
    def list_sessions(self, limit: int = 20) -> List[Dict]:
        """Alias for list_debug_sessions for API compatibility"""
        return self.list_debug_sessions(limit)
    
    def get_session(self, session_id: str) -> Optional[Dict]:
        """
        Get a specific debug session by filename/ID
        
        Args:
            session_id: The filename of the session (without path)
        
        Returns:
            Session data dict or None if not found
        """
        try:
            # If session_id doesn't end with .json, add it
            if not session_id.endswith('.json'):
                session_id = f"{session_id}.json"
            
            filepath = os.path.join(self.output_dir, session_id)
            
            if os.path.exists(filepath):
                with open(filepath, 'r', encoding='utf-8') as f:
                    return json.load(f)
            
            return None
        except Exception as e:
            logger.error(f"Error getting debug session {session_id}: {e}")
            return None


class DebugOutputParser:
    """Parser for debug command outputs"""
    
    @staticmethod
    def parse_swim_dump(output: str) -> Dict[str, Any]:
        """
        Parse swim_dump --json output
        
        Returns parsed package information including active build
        """
        result = {
            'success': False,
            'active_package': None,
            'packages': [],
            'active_build_info': None
        }
        
        try:
            # Find JSON in output
            json_match = re.search(r'\{[\s\S]*\}', output)
            if json_match:
                data = json.loads(json_match.group())
                result['success'] = True
                result['active_package'] = data.get('active_package')
                result['packages'] = data.get('packages', [])
                
                # Find active build details
                active_idx = int(data.get('active_package', '1')) - 1
                if 0 <= active_idx < len(result['packages']):
                    result['active_build_info'] = result['packages'][active_idx]
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse swim_dump output: {e}")
        
        return result
    
    @staticmethod
    def parse_software_revisions(output: str) -> Dict[str, Any]:
        """
        Parse 'show hardware-state component Chassis software' output
        
        Returns revision information
        """
        result = {
            'success': False,
            'download_state': None,
            'revisions': []
        }
        
        try:
            # Parse download state
            state_match = re.search(r'download current-state state (\w+)', output)
            if state_match:
                result['download_state'] = state_match.group(1)
            
            # Parse revisions
            revision_blocks = re.split(r'revisions revision (\S+)', output)
            for i in range(1, len(revision_blocks), 2):
                name = revision_blocks[i]
                block = revision_blocks[i + 1] if i + 1 < len(revision_blocks) else ""
                
                revision = {'name': name}
                
                # Extract fields
                for field, pattern in [
                    ('version', r'version\s+(\S+)'),
                    ('is_valid', r'is-valid\s+(true|false)'),
                    ('is_committed', r'is-committed\s+(true|false)'),
                    ('is_active', r'is-active\s+(true|false)'),
                    ('source', r'source\s+(\S+)'),
                    ('product_code', r'product-code\s+(\S+)'),
                ]:
                    match = re.search(pattern, block)
                    if match:
                        value = match.group(1)
                        if value in ('true', 'false'):
                            value = value == 'true'
                        revision[field] = value
                
                result['revisions'].append(revision)
            
            result['success'] = len(result['revisions']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse software revisions: {e}")
        
        return result
    
    @staticmethod
    def parse_show_version(output: str) -> Dict[str, Any]:
        """
        Parse 'show version' output to determine if MS image or black build
        
        MS image: Built on <date> by bmc
        Black build: Built on <date> by <username>
        """
        result = {
            'success': False,
            'timos_version': None,
            'platform': None,
            'build_date': None,
            'build_by': None,
            'is_ms_image': None,
            'build_path': None
        }
        
        try:
            # Parse TiMOS version line
            version_match = re.search(r'TiMOS-(\S+)\s+(\S+)\s+Nokia\s+(\S+)', output)
            if version_match:
                result['timos_version'] = version_match.group(1)
                result['platform'] = version_match.group(3)
            
            # Parse build line
            build_match = re.search(
                r'Built on\s+(.+?)\s+by\s+(\w+)\s+in\s+(\S+)',
                output
            )
            if build_match:
                result['build_date'] = build_match.group(1)
                result['build_by'] = build_match.group(2)
                result['build_path'] = build_match.group(3)
                
                # Determine if MS image (built by bmc) or black build
                result['is_ms_image'] = result['build_by'].lower() == 'bmc'
                result['success'] = True
        except Exception as e:
            logger.warning(f"Failed to parse show version: {e}")
        
        return result
    
    @staticmethod
    def parse_router_interface(output: str) -> Dict[str, Any]:
        """
        Parse 'show router interface' output
        
        Returns interface status information
        """
        result = {
            'success': False,
            'interfaces': [],
            'management_interface': None,
            'issues': []
        }
        
        try:
            # Parse interface lines
            # Format: Interface-Name  Adm  Opr(v4/v6)  Mode  Port/SapId
            lines = output.split('\n')
            current_interface = None
            
            for line in lines:
                # Match interface line
                intf_match = re.match(
                    r'(\S+)\s+(Up|Down)\s+(Up|Down)/(Up|Down)\s+(\S+)\s+(\S+)',
                    line.strip()
                )
                if intf_match:
                    current_interface = {
                        'name': intf_match.group(1),
                        'admin_state': intf_match.group(2),
                        'oper_state_v4': intf_match.group(3),
                        'oper_state_v6': intf_match.group(4),
                        'mode': intf_match.group(5),
                        'port': intf_match.group(6),
                        'ip_address': None
                    }
                    result['interfaces'].append(current_interface)
                    
                    # Check for issues
                    if current_interface['admin_state'] == 'Up' and current_interface['oper_state_v4'] == 'Down':
                        result['issues'].append(
                            f"Interface {current_interface['name']} is Admin Up but Operationally Down"
                        )
                
                # Match IP address line (follows interface line)
                elif current_interface and re.match(r'\s+\d+\.\d+\.\d+\.\d+', line):
                    ip_match = re.search(r'(\d+\.\d+\.\d+\.\d+/\d+)', line)
                    if ip_match:
                        current_interface['ip_address'] = ip_match.group(1)
                        # Check if this looks like management interface
                        if current_interface['name'] in ['telnet', 'management', 'mgmt']:
                            result['management_interface'] = current_interface
            
            result['success'] = len(result['interfaces']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse router interface: {e}")
        
        return result
    
    @staticmethod
    def parse_service_using(output: str) -> Dict[str, Any]:
        """Parse 'show service service-using' output"""
        result = {
            'success': False,
            'services': [],
            'issues': []
        }
        
        try:
            lines = output.split('\n')
            for line in lines:
                # Match service line: ServiceId Type Adm Opr CustomerId Service Name
                svc_match = re.match(
                    r'\s*(\d+)\s+(\S+)\s+(Up|Down)\s+(Up|Down)\s+(\d+)\s+(.*)',
                    line.strip()
                )
                if svc_match:
                    service = {
                        'service_id': svc_match.group(1),
                        'type': svc_match.group(2),
                        'admin_state': svc_match.group(3),
                        'oper_state': svc_match.group(4),
                        'customer_id': svc_match.group(5),
                        'name': svc_match.group(6).strip()
                    }
                    result['services'].append(service)
                    
                    if service['admin_state'] == 'Up' and service['oper_state'] == 'Down':
                        result['issues'].append(
                            f"Service {service['service_id']} ({service['type']}) is Admin Up but Oper Down"
                        )
            
            result['success'] = len(result['services']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse service-using: {e}")
        
        return result
    
    @staticmethod
    def parse_sap_using(output: str) -> Dict[str, Any]:
        """Parse 'show service sap-using' output"""
        result = {
            'success': False,
            'saps': [],
            'issues': []
        }
        
        try:
            lines = output.split('\n')
            for line in lines:
                # Match SAP line: PortId SvcId Ing.QoS Ing.Fltr Egr.Fltr Adm Opr
                sap_match = re.match(
                    r'\s*(\S+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(Up|Down)\s+(Up|Down)',
                    line.strip()
                )
                if sap_match:
                    sap = {
                        'port_id': sap_match.group(1),
                        'service_id': sap_match.group(2),
                        'ing_qos': sap_match.group(3),
                        'ing_filter': sap_match.group(4),
                        'egr_filter': sap_match.group(5),
                        'admin_state': sap_match.group(6),
                        'oper_state': sap_match.group(7)
                    }
                    result['saps'].append(sap)
                    
                    if sap['admin_state'] == 'Up' and sap['oper_state'] == 'Down':
                        result['issues'].append(
                            f"SAP {sap['port_id']} on Service {sap['service_id']} is Admin Up but Oper Down"
                        )
            
            result['success'] = len(result['saps']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse sap-using: {e}")
        
        return result
    
    @staticmethod
    def parse_arp_table(output: str) -> Dict[str, Any]:
        """Parse 'show router arp' output"""
        result = {
            'success': False,
            'arp_entries': [],
            'gateway_arp_found': False
        }
        
        try:
            lines = output.split('\n')
            for line in lines:
                # Match ARP entry
                arp_match = re.search(
                    r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F:]+)\s+(\S+)\s+(\S+)',
                    line
                )
                if arp_match:
                    entry = {
                        'ip_address': arp_match.group(1),
                        'mac_address': arp_match.group(2),
                        'interface': arp_match.group(3),
                        'type': arp_match.group(4)
                    }
                    result['arp_entries'].append(entry)
            
            result['success'] = len(result['arp_entries']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse ARP table: {e}")
        
        return result
    
    @staticmethod
    def parse_route_table(output: str) -> Dict[str, Any]:
        """Parse 'show router route-table' output"""
        result = {
            'success': False,
            'routes': [],
            'has_default_route': False
        }
        
        try:
            lines = output.split('\n')
            for line in lines:
                # Look for route entries
                route_match = re.search(
                    r'(\d+\.\d+\.\d+\.\d+/\d+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\S+)',
                    line
                )
                if route_match:
                    route = {
                        'prefix': route_match.group(1),
                        'protocol': route_match.group(2),
                        'preference': route_match.group(3),
                        'metric': route_match.group(4),
                        'next_hop': route_match.group(5)
                    }
                    result['routes'].append(route)
                    
                    if route['prefix'] == '0.0.0.0/0':
                        result['has_default_route'] = True
            
            result['success'] = len(result['routes']) > 0
        except Exception as e:
            logger.warning(f"Failed to parse route table: {e}")
        
        return result


class DiagnosticAnalyzer:
    """Analyzes debug outputs and provides recommendations"""
    
    @staticmethod
    def analyze_core0_results(results: List[DebugResult]) -> Dict[str, Any]:
        """Analyze Core-0 debug results and provide diagnosis"""
        analysis = {
            'build_status': 'unknown',
            'active_build': None,
            'all_builds': [],
            'issues': [],
            'recommendations': []
        }
        
        for result in results:
            if 'swim_dump' in result.command:
                if result.parsed_data.get('success'):
                    analysis['build_status'] = 'determined'
                    analysis['active_build'] = result.parsed_data.get('active_build_info')
                    analysis['all_builds'] = result.parsed_data.get('packages', [])
                    
                    # Check for uncommitted builds
                    for pkg in analysis['all_builds']:
                        if pkg.get('committed') == 'uncommitted':
                            analysis['issues'].append(
                                f"Build {pkg.get('name')} is uncommitted"
                            )
                            analysis['recommendations'].append(
                                f"Consider committing build {pkg.get('name')} if it's the desired active build"
                            )
            
            elif 'software application_software' in result.command:
                if result.parsed_data.get('success'):
                    for rev in result.parsed_data.get('revisions', []):
                        if rev.get('is_active') and not rev.get('is_committed'):
                            analysis['issues'].append(
                                f"Active build {rev.get('name')} is not committed"
                            )
        
        return analysis
    
    @staticmethod
    def analyze_core1_results(results: List[DebugResult]) -> Dict[str, Any]:
        """Analyze Core-1 debug results and provide diagnosis"""
        analysis = {
            'image_type': 'unknown',
            'is_ms_image': None,
            'management_status': 'unknown',
            'services_status': 'unknown',
            'connectivity_status': 'unknown',
            'issues': [],
            'recommendations': []
        }
        
        for result in results:
            # Analyze version/image type
            if 'show version' in result.command:
                if result.parsed_data.get('success'):
                    analysis['is_ms_image'] = result.parsed_data.get('is_ms_image')
                    analysis['image_type'] = 'MS Image' if analysis['is_ms_image'] else 'Black Build'
                    
                    if not analysis['is_ms_image']:
                        build_by = result.parsed_data.get('build_by', 'unknown')
                        analysis['issues'].append(
                            f"Device is running a black build (built by {build_by})"
                        )
                        analysis['recommendations'].append(
                            "Consider upgrading to an MS (official) image for production use"
                        )
            
            # Analyze router interface
            elif 'router interface' in result.command:
                parsed = result.parsed_data
                if parsed.get('issues'):
                    analysis['issues'].extend(parsed['issues'])
                    analysis['recommendations'].append(
                        "Check physical connectivity and port configuration for down interfaces"
                    )
                
                mgmt_intf = parsed.get('management_interface')
                if mgmt_intf:
                    if mgmt_intf['oper_state_v4'] == 'Up':
                        analysis['management_status'] = 'up'
                    else:
                        analysis['management_status'] = 'down'
                        analysis['issues'].append(
                            f"Management interface {mgmt_intf['name']} is operationally down"
                        )
                        analysis['recommendations'].append(
                            "Check the underlying SAP and service for management interface"
                        )
            
            # Analyze services
            elif 'service-using' in result.command:
                parsed = result.parsed_data
                if parsed.get('issues'):
                    analysis['issues'].extend(parsed['issues'])
                    analysis['services_status'] = 'has_issues'
                elif parsed.get('success'):
                    analysis['services_status'] = 'ok'
            
            # Analyze SAPs
            elif 'sap-using' in result.command:
                parsed = result.parsed_data
                if parsed.get('issues'):
                    analysis['issues'].extend(parsed['issues'])
                    analysis['recommendations'].append(
                        "Check physical port status for SAPs that are operationally down"
                    )
            
            # Analyze routing
            elif 'route-table' in result.command:
                parsed = result.parsed_data
                if parsed.get('success'):
                    if not parsed.get('has_default_route'):
                        analysis['issues'].append("No default route configured")
                        analysis['recommendations'].append(
                            "Configure a default static route having a valid next-hop for management reachability"
                        )
                    else:
                        analysis['connectivity_status'] = 'route_present'
            
            # Analyze ARP
            elif 'arp' in result.command:
                parsed = result.parsed_data
                if parsed.get('success') and len(parsed.get('arp_entries', [])) > 0:
                    analysis['connectivity_status'] = 'arp_ok'
                else:
                    analysis['issues'].append("No ARP entries found - possible L2 connectivity issue")
                    analysis['recommendations'].append(
                        "Check VLAN configuration and physical connectivity to gateway"
                    )
        
        return analysis
    
    @staticmethod
    def generate_fix_suggestions(analysis: Dict[str, Any]) -> List[Dict[str, str]]:
        """Generate actionable fix suggestions based on analysis"""
        suggestions = []
        
        for issue in analysis.get('issues', []):
            suggestion = {'issue': issue, 'fix': '', 'commands': []}
            
            if 'operationally down' in issue.lower():
                if 'interface' in issue.lower():
                    suggestion['fix'] = "Check underlying SAP and physical port status"
                    suggestion['commands'] = [
                        "/show port",
                        "/show service sap-using",
                        "Check physical cable connection"
                    ]
                elif 'sap' in issue.lower():
                    suggestion['fix'] = "Check physical port and VLAN configuration"
                    suggestion['commands'] = [
                        "/show port",
                        "/show lag",
                        "Check VLAN tagging on connected switch"
                    ]
            
            elif 'default route' in issue.lower():
                suggestion['fix'] = "Configure a default static route"
                suggestion['commands'] = [
                    "configure router static-routes route 0.0.0.0/0 next-hop <gateway_ip>",
                    "commit"
                ]
            
            elif 'arp' in issue.lower():
                suggestion['fix'] = "Check L2 connectivity to gateway"
                suggestion['commands'] = [
                    "/show router arp",
                    "ping <gateway_ip>",
                    "Check VLAN configuration on upstream switch"
                ]
            
            elif 'black build' in issue.lower():
                suggestion['fix'] = "Upgrade to MS image"
                suggestion['commands'] = [
                    "Download MS image from official server",
                    "Use IGNITE factory image download feature"
                ]
            
            elif 'uncommitted' in issue.lower():
                suggestion['fix'] = "Commit the build if it should be persistent"
                suggestion['commands'] = [
                    "From Core-0: swim_activate commit",
                    "Or from shelf-ne CLI: software-management download commit"
                ]
            
            suggestions.append(suggestion)
        
        return suggestions
