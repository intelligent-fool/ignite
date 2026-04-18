"""
IGNITE - Prechecks Module
Handles device reachability and accessibility checks
"""

import subprocess
import socket
import logging
import platform
from typing import Dict, Any
import paramiko

logger = logging.getLogger('IGNITE.Prechecks')


class PrecheckManager:
    """Manager for device prechecks"""
    
    def __init__(self):
        self.default_timeout = 5
        self.default_ping_count = 3
    
    def check_reachability(self, device_ip: str, timeout: int = None, 
                           count: int = None) -> Dict[str, Any]:
        """
        Check device reachability via ICMP ping
        
        Args:
            device_ip: IP address of the device
            timeout: Ping timeout in seconds
            count: Number of ping attempts
            
        Returns:
            Dictionary with reachability status and details
        """
        timeout = timeout or self.default_timeout
        count = count or self.default_ping_count
        
        result = {
            'success': False,
            'device_ip': device_ip,
            'check_type': 'reachability',
            'details': {}
        }
        
        try:
            # Use platform-specific ping command
            system = platform.system().lower()
            
            if system == 'windows':
                # Windows: -n count, -w timeout (in milliseconds)
                ping_cmd = ['ping', '-n', str(count), '-w', str(timeout * 1000), device_ip]
            else:
                # Linux/Mac: -c count, -W timeout (in seconds)
                ping_cmd = ['ping', '-c', str(count), '-W', str(timeout), device_ip]
            
            process = subprocess.run(
                ping_cmd,
                capture_output=True,
                text=True,
                timeout=timeout * count + 5
            )
            
            if process.returncode == 0:
                result['success'] = True
                result['message'] = f'Device {device_ip} is reachable'
                result['details'] = {
                    'ping_output': process.stdout,
                    'packets_sent': count,
                    'response_time': self._parse_ping_time(process.stdout)
                }
            else:
                result['message'] = f'Device {device_ip} is not reachable'
                result['details'] = {
                    'error': process.stderr or 'No response received'
                }
                
        except subprocess.TimeoutExpired:
            result['message'] = f'Ping timeout for device {device_ip}'
            result['details'] = {'error': 'Command timed out'}
        except Exception as e:
            logger.exception(f"Error checking reachability for {device_ip}")
            result['message'] = f'Error checking reachability: {str(e)}'
            result['details'] = {'error': str(e)}
        
        return result
    
    def _parse_ping_time(self, ping_output: str) -> str:
        """Parse average ping time from output"""
        try:
            for line in ping_output.split('\n'):
                if 'avg' in line.lower() or 'average' in line.lower():
                    # Parse: rtt min/avg/max/mdev = 0.123/0.456/0.789/0.012 ms
                    parts = line.split('=')
                    if len(parts) >= 2:
                        times = parts[1].strip().split('/')
                        if len(times) >= 2:
                            return f"{times[1]} ms"
        except Exception:
            pass
        return "N/A"
    
    def check_accessibility(self, device_ip: str, username: str, 
                           password: str, port: int = 22,
                           timeout: int = None) -> Dict[str, Any]:
        """
        Check device accessibility via SSH
        
        Args:
            device_ip: IP address of the device
            username: SSH username
            password: SSH password
            port: SSH port (default: 22)
            timeout: Connection timeout in seconds
            
        Returns:
            Dictionary with accessibility status and details
        """
        timeout = timeout or self.default_timeout
        
        result = {
            'success': False,
            'device_ip': device_ip,
            'check_type': 'accessibility',
            'details': {}
        }
        
        client = None
        
        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            logger.info(f"Attempting SSH connection to {device_ip}:{port}")
            
            client.connect(
                hostname=device_ip,
                port=port,
                username=username,
                password=password,
                timeout=timeout,
                look_for_keys=False,
                allow_agent=False
            )
            
            # Get SSH version info - connection successful at this point
            transport = client.get_transport()
            ssh_version = str(transport.remote_version) if transport else 'N/A'
            
            # Authentication succeeded - device is accessible
            # Try to get device info, but don't fail if command execution isn't supported
            output = ''
            command_note = ''
            try:
                stdin, stdout, stderr = client.exec_command('show system information', timeout=30)
                output = stdout.read().decode('utf-8', errors='ignore')
            except (EOFError, paramiko.SSHException) as cmd_err:
                # Device doesn't support exec_command (e.g., IHUB, NETCONF), try interactive shell
                logger.info(f"Device {device_ip} doesn't support exec_command ({cmd_err}), trying invoke_shell")
                try:
                    import time
                    shell = client.invoke_shell()
                    time.sleep(1)
                    shell.send('show system information\n')
                    time.sleep(2)
                    if shell.recv_ready():
                        output = shell.recv(4096).decode('utf-8', errors='ignore')
                    shell.close()
                except Exception as shell_err:
                    logger.warning(f"invoke_shell also failed: {shell_err}")
                    # Check if this is a NETCONF/subsystem-only server
                    if 'Erlang' in ssh_version or 'netconf' in ssh_version.lower():
                        command_note = ' (NETCONF subsystem - no shell access)'
                    else:
                        command_note = ' (shell test skipped)'
                    output = f'SSH authentication successful{command_note}'
            
            result['success'] = True
            result['message'] = f'Device {device_ip} is accessible via SSH'
            result['details'] = {
                'username': username,
                'port': port,
                'ssh_version': ssh_version,
                'device_info': output[:500] if output else 'SSH connection successful'
            }
            
        except paramiko.AuthenticationException:
            result['message'] = 'Authentication failed'
            result['details'] = {
                'error': 'Invalid username or password',
                'username': username,
                'port': port
            }
        except paramiko.SSHException as e:
            result['message'] = f'SSH error: {str(e)}'
            result['details'] = {
                'error': str(e),
                'port': port
            }
        except socket.timeout:
            result['message'] = f'Connection timeout to {device_ip}'
            result['details'] = {
                'error': 'Connection timed out',
                'timeout': timeout
            }
        except socket.error as e:
            result['message'] = f'Socket error: {str(e)}'
            result['details'] = {
                'error': str(e),
                'port': port
            }
        except Exception as e:
            logger.exception(f"Error checking accessibility for {device_ip}")
            result['message'] = f'Error checking accessibility: {str(e)}'
            result['details'] = {'error': str(e)}
        finally:
            if client:
                try:
                    client.close()
                except Exception:
                    pass
        
        return result
    
    def check_port_open(self, device_ip: str, port: int, 
                        timeout: int = None) -> Dict[str, Any]:
        """
        Check if a specific port is open on the device
        
        Args:
            device_ip: IP address of the device
            port: Port number to check
            timeout: Connection timeout in seconds
            
        Returns:
            Dictionary with port status
        """
        timeout = timeout or self.default_timeout
        
        result = {
            'success': False,
            'device_ip': device_ip,
            'port': port,
            'check_type': 'port_check'
        }
        
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            
            connection_result = sock.connect_ex((device_ip, port))
            sock.close()
            
            if connection_result == 0:
                result['success'] = True
                result['message'] = f'Port {port} is open on {device_ip}'
            else:
                result['message'] = f'Port {port} is closed on {device_ip}'
                result['details'] = {'error_code': connection_result}
                
        except socket.timeout:
            result['message'] = f'Timeout checking port {port} on {device_ip}'
        except Exception as e:
            result['message'] = f'Error checking port: {str(e)}'
        
        return result
    
    def run_full_prechecks(self, device_ip: str, username: str, 
                           password: str, port: int = 22) -> Dict[str, Any]:
        """
        Run full prechecks (reachability + accessibility)
        
        Args:
            device_ip: IP address of the device
            username: SSH username
            password: SSH password
            port: SSH port
            
        Returns:
            Dictionary with all precheck results
        """
        results = {
            'success': True,
            'device_ip': device_ip,
            'checks': {}
        }
        
        # Check reachability
        logger.info(f"Running reachability check for {device_ip}")
        reachability = self.check_reachability(device_ip)
        results['checks']['reachability'] = reachability
        
        if not reachability['success']:
            results['success'] = False
            results['message'] = 'Device is not reachable'
            return results
        
        # Check port
        logger.info(f"Checking SSH port {port} on {device_ip}")
        port_check = self.check_port_open(device_ip, port)
        results['checks']['port_open'] = port_check
        
        if not port_check['success']:
            results['success'] = False
            results['message'] = f'SSH port {port} is not accessible'
            return results
        
        # Check SSH accessibility
        logger.info(f"Running accessibility check for {device_ip}")
        accessibility = self.check_accessibility(device_ip, username, password, port)
        results['checks']['accessibility'] = accessibility
        
        if not accessibility['success']:
            results['success'] = False
            results['message'] = 'Device is not accessible via SSH'
            return results
        
        results['message'] = 'All prechecks passed successfully'
        return results
    
    def run_full_prechecks_with_gici_fallback(self, device_ip: str, username: str,
                                               password: str, port: int = 22,
                                               gici_config: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Run full prechecks with GICI fallback for debugging when device is not reachable
        
        Args:
            device_ip: IP address of the device
            username: SSH username
            password: SSH password
            port: SSH port
            gici_config: Optional GICI configuration for fallback debugging
                {
                    'enabled': True/False,
                    'console_type': 'telnet' or 'rpi',
                    'gici_type': 'nt-a-core0', 'nt-a-core1', 'nt-b-core0', or 'nt-b-core1',
                    'terminal_server_ip': 'IP address',
                    'terminal_server_port': port number,
                    'line_number': line number (for telnet),
                    ... other GICI config options
                }
            
        Returns:
            Dictionary with all precheck results including GICI debugging info
        """
        # First run standard prechecks
        results = self.run_full_prechecks(device_ip, username, password, port)
        
        # If prechecks passed or GICI is not configured, return standard results
        if results['success'] or not gici_config or not gici_config.get('enabled', False):
            return results
        
        # Device not reachable/accessible - try GICI fallback
        logger.info(f"Device {device_ip} prechecks failed, attempting GICI fallback debugging")
        
        try:
            from modules.gici import GICIManager, create_gici_config
            
            gici_mgr = GICIManager()
            gici_cfg = create_gici_config(gici_config)
            
            # Determine which check to run based on failure type
            if not results['checks'].get('reachability', {}).get('success', False):
                # Device not reachable - use GICI to debug
                logger.info("Device not reachable, using GICI to debug connectivity")
                gici_result = gici_mgr.debug_reachability(gici_cfg)
            else:
                # Device reachable but SSH failed - check management config
                logger.info("SSH failed, using GICI to check management configuration")
                # Use core1 to check management config
                gici_cfg.gici_type = gici_cfg.gici_type.replace("core0", "core1")
                gici_result = gici_mgr.connect_gici(gici_cfg)
            
            results['gici_fallback'] = {
                'enabled': True,
                'executed': True,
                'result': gici_result
            }
            
            if gici_result.get('success', False):
                results['message'] += ' (GICI debugging completed - see gici_fallback for details)'
            else:
                results['message'] += ' (GICI debugging also failed)'
                
        except ImportError as e:
            logger.error(f"GICI module not available: {e}")
            results['gici_fallback'] = {
                'enabled': True,
                'executed': False,
                'error': 'GICI module not available'
            }
        except Exception as e:
            logger.exception(f"GICI fallback error: {e}")
            results['gici_fallback'] = {
                'enabled': True,
                'executed': False,
                'error': str(e)
            }
        
        return results
