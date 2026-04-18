"""
IGNITE - GICI (Debug Console) Module
Handles console access for device debugging when direct connectivity fails

GICI Types:
- NT-A Core0: Linux shell (check builds, active build)
- NT-A Core1: IHUB MD-CLI (check management config)
- NT-B Core0: Linux shell (check builds, active build)
- NT-B Core1: IHUB MD-CLI (check management config)

Console Types:
- Telnet: Terminal server based
- RPI: Raspberry Pi based serial console
"""

import time
import socket
import telnetlib
import logging
import re
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

try:
    import paramiko
except ImportError:
    paramiko = None

logger = logging.getLogger('IGNITE.GICI')


class GICIType(Enum):
    """GICI console types"""
    NT_A_CORE0 = "nt-a-core0"  # Linux shell
    NT_A_CORE1 = "nt-a-core1"  # IHUB MD-CLI
    NT_B_CORE0 = "nt-b-core0"  # Linux shell
    NT_B_CORE1 = "nt-b-core1"  # IHUB MD-CLI


class ConsoleType(Enum):
    """Console connection types"""
    TELNET = "telnet"
    RPI = "rpi"


@dataclass
class GICIConfig:
    """GICI configuration"""
    console_type: str  # telnet or rpi
    gici_type: str  # nt-a-core0, nt-a-core1, nt-b-core0, nt-b-core1
    terminal_server_ip: str
    terminal_server_port: int = 23  # For telnet, the telnet port; for RPI, the console port number
    terminal_server_username: str = "admin"
    terminal_server_password: str = "FNBBNchenn@!"
    line_number: int = 0  # For telnet: connect line X
    device_username: str = "root"  # For core0: root; For core1: admin
    device_password: str = "2x2=4"  # For core0: 2x2=4; For core1: admin
    rpi_username: str = "pi"
    rpi_password: str = "FNBBNchenn@!"
    timeout: int = 30


class GICIManager:
    """Manager for GICI console operations"""
    
    # Default credentials
    DEFAULT_TERMINAL_PASSWORD = "FNBBNchenn@!"
    DEFAULT_CORE0_CREDS = ("root", "2x2=4")
    DEFAULT_CORE1_CREDS = ("admin", "admin")
    DEFAULT_RPI_CREDS = ("pi", "FNBBNchenn@!")
    
    def __init__(self):
        self.timeout = 30
        self.read_timeout = 5
    
    def connect_gici(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Connect to GICI console based on configuration
        
        Args:
            config: GICI configuration object
            
        Returns:
            Dictionary with connection result and device info
        """
        result = {
            'success': False,
            'gici_type': config.gici_type,
            'console_type': config.console_type,
            'terminal_server': f"{config.terminal_server_ip}:{config.terminal_server_port}",
            'details': {}
        }
        
        try:
            if config.console_type == ConsoleType.TELNET.value:
                return self._connect_telnet_gici(config)
            elif config.console_type == ConsoleType.RPI.value:
                return self._connect_rpi_gici(config)
            else:
                result['message'] = f"Unsupported console type: {config.console_type}"
                return result
        except Exception as e:
            logger.exception(f"GICI connection error: {e}")
            result['message'] = f"GICI connection error: {str(e)}"
            result['details']['error'] = str(e)
            return result
    
    def _connect_telnet_gici(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Connect to GICI via telnet-based terminal server
        
        Flow:
        1. Telnet to terminal server
        2. Login if username prompted (or just password)
        3. 'enable' command
        4. 'connect line X' command
        5. Login to device (core0: root/2x2=4, core1: admin/admin)
        """
        result = {
            'success': False,
            'gici_type': config.gici_type,
            'console_type': 'telnet',
            'terminal_server': f"{config.terminal_server_ip}:{config.terminal_server_port}",
            'details': {}
        }
        
        tn = None
        try:
            logger.info(f"Connecting to telnet terminal server {config.terminal_server_ip}:{config.terminal_server_port}")
            
            tn = telnetlib.Telnet(config.terminal_server_ip, config.terminal_server_port, timeout=config.timeout)
            
            # Wait for initial prompt (might be username, password, or direct prompt)
            initial_output = self._telnet_read_until_prompts(
                tn, 
                [b"Username:", b"username:", b"Password:", b"password:", b"Password :", b">", b"#"],
                timeout=10
            )
            logger.debug(f"Initial output: {initial_output}")
            
            # Handle login sequence
            if b"Username:" in initial_output or b"username:" in initial_output:
                tn.write(config.terminal_server_username.encode() + b"\n")
                initial_output = self._telnet_read_until_prompts(
                    tn, [b"Password:", b"password:", b"Password :"], timeout=5
                )
            
            if b"Password" in initial_output:
                tn.write(config.terminal_server_password.encode() + b"\n")
                initial_output = self._telnet_read_until_prompts(
                    tn, [b">", b"#"], timeout=5
                )
            
            # Send 'enable' command
            logger.info("Sending 'enable' command")
            tn.write(b"enable\n")
            enable_output = self._telnet_read_until_prompts(tn, [b"(enable)#", b"#"], timeout=5)
            
            # Connect to the appropriate line
            line_cmd = f"connect line {config.line_number}\n"
            logger.info(f"Sending '{line_cmd.strip()}'")
            tn.write(line_cmd.encode())
            
            # Wait for connection and device login prompt
            time.sleep(2)
            tn.write(b"\n")  # Send enter to wake up console
            time.sleep(1)
            
            device_output = self._telnet_read_until_prompts(
                tn, 
                [b"login:", b"Login:", b"#", b"$", b">"],
                timeout=10
            )
            
            # Determine device credentials based on GICI type
            if "core0" in config.gici_type:
                dev_user, dev_pass = config.device_username or "root", config.device_password or "2x2=4"
            else:  # core1
                dev_user, dev_pass = config.device_username or "admin", config.device_password or "admin"
            
            # Login to device if login prompt is shown
            if b"login:" in device_output.lower() or b"Login:" in device_output:
                tn.write(dev_user.encode() + b"\n")
                pwd_output = self._telnet_read_until_prompts(tn, [b"Password:", b"password:"], timeout=5)
                
                if b"Password" in pwd_output or b"password" in pwd_output:
                    tn.write(dev_pass.encode() + b"\n")
                    final_output = self._telnet_read_until_prompts(
                        tn, [b"#", b"$", b">", b"]"],
                        timeout=10
                    )
            else:
                final_output = device_output
            
            # Gather device info
            device_info = self._gather_device_info(tn, config.gici_type)
            
            result['success'] = True
            result['message'] = f"Successfully connected to GICI ({config.gici_type})"
            result['details'] = {
                'line_number': config.line_number,
                'device_info': device_info
            }
            
        except socket.timeout:
            result['message'] = "Connection timeout to terminal server"
            result['details']['error'] = "Telnet connection timed out"
        except ConnectionRefusedError:
            result['message'] = "Connection refused by terminal server"
            result['details']['error'] = "Terminal server refused connection"
        except Exception as e:
            logger.exception(f"Telnet GICI error: {e}")
            result['message'] = f"Telnet GICI error: {str(e)}"
            result['details']['error'] = str(e)
        finally:
            if tn:
                try:
                    tn.close()
                except:
                    pass
        
        return result
    
    def _connect_rpi_gici(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Connect to GICI via RPI-based serial console
        
        Flow:
        1. SSH to RPI (pi/FNBBNchenn@!)
        2. 'console connect <port>.<core>' command
        3. Login to device (core0: root/2x2=4, core1: admin/admin)
        """
        result = {
            'success': False,
            'gici_type': config.gici_type,
            'console_type': 'rpi',
            'terminal_server': config.terminal_server_ip,
            'details': {}
        }
        
        if not paramiko:
            result['message'] = "Paramiko library not available for SSH"
            return result
        
        client = None
        shell = None
        
        try:
            logger.info(f"Connecting to RPI {config.terminal_server_ip}")
            
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Connect to RPI
            rpi_user = config.rpi_username or "pi"
            rpi_pass = config.rpi_password or self.DEFAULT_RPI_CREDS[1]
            
            client.connect(
                hostname=config.terminal_server_ip,
                port=22,
                username=rpi_user,
                password=rpi_pass,
                timeout=config.timeout,
                look_for_keys=False,
                allow_agent=False
            )
            
            # Get interactive shell
            shell = client.invoke_shell()
            time.sleep(1)
            
            # Clear initial output
            if shell.recv_ready():
                shell.recv(4096)
            
            # Determine console connect command based on GICI type
            # Format: console connect <port>.<core>
            # core0 = .0, core1 = .1
            core_suffix = ".0" if "core0" in config.gici_type else ".1"
            console_cmd = f"console connect {config.terminal_server_port}{core_suffix}\n"
            
            logger.info(f"Sending '{console_cmd.strip()}'")
            shell.send(console_cmd)
            time.sleep(3)  # Wait for picocom to start
            
            # Send enter to wake up console
            shell.send("\n")
            time.sleep(1)
            
            # Read output
            output = ""
            if shell.recv_ready():
                output = shell.recv(8192).decode('utf-8', errors='ignore')
            
            # Determine device credentials based on GICI type
            if "core0" in config.gici_type:
                dev_user, dev_pass = config.device_username or "root", config.device_password or "2x2=4"
            else:  # core1
                dev_user, dev_pass = config.device_username or "admin", config.device_password or "admin"
            
            # Login to device if login prompt is shown
            if "login:" in output.lower():
                shell.send(dev_user + "\n")
                time.sleep(1)
                if shell.recv_ready():
                    output = shell.recv(4096).decode('utf-8', errors='ignore')
                
                if "password" in output.lower():
                    shell.send(dev_pass + "\n")
                    time.sleep(2)
                    if shell.recv_ready():
                        output = shell.recv(4096).decode('utf-8', errors='ignore')
            
            # Gather device info
            device_info = self._gather_device_info_ssh(shell, config.gici_type)
            
            # Exit picocom with Ctrl+A, Ctrl+X
            shell.send("\x01\x18")  # Ctrl+A, Ctrl+X
            time.sleep(1)
            
            result['success'] = True
            result['message'] = f"Successfully connected to GICI via RPI ({config.gici_type})"
            result['details'] = {
                'port': config.terminal_server_port,
                'core': core_suffix,
                'device_info': device_info
            }
            
        except paramiko.AuthenticationException:
            result['message'] = "RPI authentication failed"
            result['details']['error'] = "Invalid RPI username or password"
        except Exception as e:
            logger.exception(f"RPI GICI error: {e}")
            result['message'] = f"RPI GICI error: {str(e)}"
            result['details']['error'] = str(e)
        finally:
            if shell:
                try:
                    shell.close()
                except:
                    pass
            if client:
                try:
                    client.close()
                except:
                    pass
        
        return result
    
    def _telnet_read_until_prompts(self, tn: telnetlib.Telnet, prompts: list, timeout: int = 5) -> bytes:
        """Read telnet output until one of the prompts is found or timeout"""
        output = b""
        start_time = time.time()
        last_output_time = start_time
        
        while time.time() - start_time < timeout:
            try:
                chunk = tn.read_very_eager()
                if chunk:
                    output += chunk
                    last_output_time = time.time()
                    
                    # Check for prompts at end of output (after stripping whitespace)
                    output_stripped = output.rstrip()
                    for prompt in prompts:
                        # Check if prompt is at the end of output
                        if output_stripped.endswith(prompt):
                            return output
                        # Also check for IHUB-style prompts: A:hostname#, *A:hostname#
                        if prompt == b"#" and (b":" in output_stripped[-50:] and output_stripped.endswith(b"#")):
                            return output
                
                # If no new data for 3 seconds and we have output, likely done
                if output and (time.time() - last_output_time > 3):
                    return output
                    
                time.sleep(0.1)
            except EOFError:
                break
        
        return output
    
    def _read_shell_output(self, shell, timeout: int = 15) -> str:
        """Read SSH shell output with timeout and prompt detection"""
        output = ""
        start_time = time.time()
        last_output_time = start_time
        
        while time.time() - start_time < timeout:
            if shell.recv_ready():
                chunk = shell.recv(8192).decode('utf-8', errors='ignore')
                if chunk:
                    output += chunk
                    last_output_time = time.time()
                    
                    # Check for prompts at end
                    stripped = output.rstrip()
                    if stripped.endswith('#') or stripped.endswith('$') or stripped.endswith('>'):
                        # Wait a tiny bit more to ensure we got everything
                        time.sleep(0.3)
                        if shell.recv_ready():
                            output += shell.recv(4096).decode('utf-8', errors='ignore')
                        return output
                    
                    # Handle pagination
                    if '---More---' in output or '--More--' in output:
                        shell.send(' ')
                        continue
            
            # If no new data for 3 seconds and we have output, likely done
            if output and (time.time() - last_output_time > 3):
                return output
            
            time.sleep(0.1)
        
        return output
    
    def _gather_device_info(self, tn: telnetlib.Telnet, gici_type: str) -> Dict[str, Any]:
        """Gather device information via telnet based on GICI type"""
        info = {}
        
        try:
            if "core0" in gici_type:
                # Linux shell - check builds
                commands = [
                    ("hostname", "hostname"),
                    ("uname -a", "kernel"),
                    ("cat /etc/os-release 2>/dev/null | head -5", "os_info"),
                    ("ls -la /opt/nokia/", "builds"),
                    ("cat /etc/active_build 2>/dev/null || echo 'N/A'", "active_build")
                ]
            else:
                # IHUB MD-CLI - check management config
                commands = [
                    ("show system information", "system_info"),
                    ("show router interface", "interfaces"),
                    ("show port", "ports")
                ]
            
            for cmd, key in commands:
                try:
                    tn.write(cmd.encode() + b"\n")
                    time.sleep(1)
                    output = self._telnet_read_until_prompts(tn, [b"#", b"$", b">"], timeout=5)
                    info[key] = output.decode('utf-8', errors='ignore')[:500]
                except:
                    info[key] = "Error executing command"
                    
        except Exception as e:
            info['error'] = str(e)
        
        return info
    
    def _gather_device_info_ssh(self, shell, gici_type: str) -> Dict[str, Any]:
        """Gather device information via SSH shell based on GICI type"""
        info = {}
        
        try:
            if "core0" in gici_type:
                # Linux shell - check builds
                commands = [
                    ("hostname", "hostname"),
                    ("uname -a", "kernel"),
                    ("ls -la /opt/nokia/ 2>/dev/null || echo 'N/A'", "builds"),
                ]
            else:
                # IHUB MD-CLI - check management config
                commands = [
                    ("show system information", "system_info"),
                    ("show router interface", "interfaces"),
                ]
            
            for cmd, key in commands:
                try:
                    shell.send(cmd + "\n")
                    time.sleep(2)
                    output = ""
                    if shell.recv_ready():
                        output = shell.recv(4096).decode('utf-8', errors='ignore')
                    info[key] = output[:500]
                except:
                    info[key] = "Error executing command"
                    
        except Exception as e:
            info['error'] = str(e)
        
        return info
    
    def check_builds(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Check builds present on device via core0 console
        
        Returns info about:
        - Available builds in /opt/nokia/
        - Currently active build
        """
        if "core1" in config.gici_type:
            return {
                'success': False,
                'message': "Build checking requires core0 (Linux) console, not core1"
            }
        
        # Force core0 type
        config.gici_type = config.gici_type.replace("core1", "core0")
        
        result = self.connect_gici(config)
        if result['success']:
            result['check_type'] = 'builds'
        return result
    
    def check_management_config(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Check management configuration via core1 console
        
        Returns info about:
        - System information
        - Router interfaces
        - Management IP configuration
        """
        if "core0" in config.gici_type:
            return {
                'success': False,
                'message': "Management config checking requires core1 (IHUB CLI) console, not core0"
            }
        
        # Force core1 type
        config.gici_type = config.gici_type.replace("core0", "core1")
        
        result = self.connect_gici(config)
        if result['success']:
            result['check_type'] = 'management_config'
        return result
    
    def debug_reachability(self, config: GICIConfig) -> Dict[str, Any]:
        """
        Debug device reachability issues using GICI consoles
        
        This is the main entry point when device is not reachable.
        It will:
        1. Connect to core1 to check management configuration
        2. Optionally connect to core0 to check build status
        """
        results = {
            'success': False,
            'console_type': config.console_type,
            'terminal_server': config.terminal_server_ip,
            'checks': {}
        }
        
        # First try core1 to check management config
        core1_config = GICIConfig(
            console_type=config.console_type,
            gici_type=config.gici_type.replace("core0", "core1"),
            terminal_server_ip=config.terminal_server_ip,
            terminal_server_port=config.terminal_server_port,
            terminal_server_username=config.terminal_server_username,
            terminal_server_password=config.terminal_server_password,
            line_number=config.line_number,
            device_username="admin",
            device_password="admin",
            rpi_username=config.rpi_username,
            rpi_password=config.rpi_password,
            timeout=config.timeout
        )
        
        mgmt_result = self.connect_gici(core1_config)
        results['checks']['management_config'] = mgmt_result
        
        # Then try core0 to check builds
        core0_config = GICIConfig(
            console_type=config.console_type,
            gici_type=config.gici_type.replace("core1", "core0"),
            terminal_server_ip=config.terminal_server_ip,
            terminal_server_port=config.terminal_server_port,
            terminal_server_username=config.terminal_server_username,
            terminal_server_password=config.terminal_server_password,
            line_number=config.line_number,
            device_username="root",
            device_password="2x2=4",
            rpi_username=config.rpi_username,
            rpi_password=config.rpi_password,
            timeout=config.timeout
        )
        
        build_result = self.connect_gici(core0_config)
        results['checks']['build_status'] = build_result
        
        # Overall success if at least one check succeeded
        results['success'] = mgmt_result.get('success', False) or build_result.get('success', False)
        
        if results['success']:
            results['message'] = "GICI debugging completed successfully"
        else:
            results['message'] = "GICI debugging failed - check console connectivity"
        
        return results
    
    def run_comprehensive_debug(self, config: GICIConfig, device_ip: str = None) -> Dict[str, Any]:
        """
        Run comprehensive debug session with all relevant commands
        
        This method:
        1. Connects to GICI console
        2. Runs appropriate debug commands based on GICI type
        3. Parses and analyzes outputs
        4. Stores results for user review
        5. Provides diagnosis and recommendations
        """
        from modules.gici_debug import (
            Core0DebugCommands, Core1DebugCommands,
            DebugOutputStorage, DebugOutputParser, DiagnosticAnalyzer,
            DebugResult
        )
        from datetime import datetime
        
        results = {
            'success': False,
            'gici_type': config.gici_type,
            'device_ip': device_ip or 'unknown',
            'timestamp': datetime.now().isoformat(),
            'debug_results': [],
            'analysis': {},
            'recommendations': [],
            'output_file': None
        }
        
        debug_results = []
        storage = DebugOutputStorage()
        
        try:
            if "core0" in config.gici_type:
                debug_results = self._run_core0_debug(config)
                results['analysis'] = DiagnosticAnalyzer.analyze_core0_results(debug_results)
            else:
                debug_results = self._run_core1_debug(config)
                results['analysis'] = DiagnosticAnalyzer.analyze_core1_results(debug_results)
            
            # Generate fix suggestions
            fix_suggestions = DiagnosticAnalyzer.generate_fix_suggestions(results['analysis'])
            results['recommendations'] = fix_suggestions
            
            # Store debug session
            results['output_file'] = storage.save_debug_session(
                device_ip=device_ip or 'unknown',
                gici_type=config.gici_type,
                results=debug_results
            )
            
            # Convert DebugResult objects to dicts for JSON serialization
            results['debug_results'] = [
                {
                    'command': r.command,
                    'output': r.output[:2000],  # Truncate long outputs
                    'success': r.success,
                    'parsed_data': r.parsed_data,
                    'diagnosis': r.diagnosis
                }
                for r in debug_results
            ]
            
            results['success'] = any(r.success for r in debug_results)
            results['message'] = f"Debug session completed - {len(debug_results)} commands executed"
            
        except Exception as e:
            logger.exception(f"Comprehensive debug error: {e}")
            results['message'] = f"Debug session failed: {str(e)}"
            results['error'] = str(e)
        
        return results
    
    def _run_core0_debug(self, config: GICIConfig) -> list:
        """Run Core-0 specific debug commands"""
        from modules.gici_debug import (
            Core0DebugCommands, DebugOutputParser, DebugResult
        )
        from datetime import datetime
        
        debug_results = []
        
        # Define commands to run
        commands = [
            (Core0DebugCommands.SWIM_DUMP, 'swim_dump', DebugOutputParser.parse_swim_dump),
            (Core0DebugCommands.HOSTNAME, 'hostname', None),
            (Core0DebugCommands.UNAME, 'uname', None),
            (Core0DebugCommands.CHECK_SW_PATH, 'sw_path', None),
            (Core0DebugCommands.CHECK_IHUB_PATH, 'ihub_path', None),
        ]
        
        # Connect and run commands
        if config.console_type == 'telnet':
            debug_results = self._execute_telnet_commands(config, commands)
        else:
            debug_results = self._execute_rpi_commands(config, commands)
        
        # Also try confd_cli for software info
        confd_result = self._run_confd_cli_command(config)
        if confd_result:
            debug_results.append(confd_result)
        
        return debug_results
    
    def _run_core1_debug(self, config: GICIConfig) -> list:
        """Run Core-1 specific debug commands"""
        from modules.gici_debug import (
            Core1DebugCommands, DebugOutputParser, DebugResult
        )
        
        # Define commands to run
        commands = [
            (Core1DebugCommands.SHOW_VERSION, 'version', DebugOutputParser.parse_show_version),
            (Core1DebugCommands.SHOW_ROUTER_INTERFACE, 'router_interface', DebugOutputParser.parse_router_interface),
            (Core1DebugCommands.SHOW_SERVICE_USING, 'service_using', DebugOutputParser.parse_service_using),
            (Core1DebugCommands.SHOW_SAP_USING, 'sap_using', DebugOutputParser.parse_sap_using),
            (Core1DebugCommands.SHOW_PORT, 'port', None),
            (Core1DebugCommands.SHOW_ROUTE_TABLE, 'route_table', DebugOutputParser.parse_route_table),
            (Core1DebugCommands.SHOW_STATIC_ROUTE, 'static_route', None),
            (Core1DebugCommands.SHOW_ARP, 'arp', DebugOutputParser.parse_arp_table),
        ]
        
        # Connect and run commands
        if config.console_type == 'telnet':
            debug_results = self._execute_telnet_commands(config, commands)
        else:
            debug_results = self._execute_rpi_commands(config, commands)
        
        return debug_results
    
    def _execute_telnet_commands(self, config: GICIConfig, commands: list) -> list:
        """Execute a list of commands via telnet GICI"""
        from modules.gici_debug import DebugResult
        from datetime import datetime
        
        debug_results = []
        tn = None
        
        try:
            logger.info(f"Connecting to telnet terminal server {config.terminal_server_ip}")
            tn = telnetlib.Telnet(config.terminal_server_ip, config.terminal_server_port, timeout=config.timeout)
            
            # Login sequence
            initial_output = self._telnet_read_until_prompts(
                tn, [b"Username:", b"username:", b"Password:", b"password:", b"Password :", b">", b"#"],
                timeout=10
            )
            
            if b"Username:" in initial_output or b"username:" in initial_output:
                tn.write(config.terminal_server_username.encode() + b"\n")
                initial_output = self._telnet_read_until_prompts(tn, [b"Password:", b"password:", b"Password :"], timeout=5)
            
            if b"Password" in initial_output:
                tn.write(config.terminal_server_password.encode() + b"\n")
                self._telnet_read_until_prompts(tn, [b">", b"#"], timeout=5)
            
            # Enable and connect to line
            tn.write(b"enable\n")
            self._telnet_read_until_prompts(tn, [b"(enable)#", b"#"], timeout=5)
            
            line_cmd = f"connect line {config.line_number}\n"
            tn.write(line_cmd.encode())
            time.sleep(2)
            tn.write(b"\n")
            time.sleep(1)
            
            device_output = self._telnet_read_until_prompts(
                tn, [b"login:", b"Login:", b"#", b"$", b">"], timeout=10
            )
            
            # Login to device
            if "core0" in config.gici_type:
                dev_user, dev_pass = config.device_username or "root", config.device_password or "2x2=4"
            else:
                dev_user, dev_pass = config.device_username or "admin", config.device_password or "admin"
            
            if b"login:" in device_output.lower() or b"Login:" in device_output:
                tn.write(dev_user.encode() + b"\n")
                pwd_output = self._telnet_read_until_prompts(tn, [b"Password:", b"password:"], timeout=5)
                if b"Password" in pwd_output or b"password" in pwd_output:
                    tn.write(dev_pass.encode() + b"\n")
                    self._telnet_read_until_prompts(tn, [b"#", b"$", b">", b"]"], timeout=10)
            
            # Execute commands
            for cmd, name, parser in commands:
                try:
                    timestamp = datetime.now().isoformat()
                    
                    # Clear any pending output first
                    try:
                        tn.read_very_eager()
                    except:
                        pass
                    
                    # Send command
                    logger.info(f"Executing command: {cmd}")
                    tn.write(cmd.encode() + b"\n")
                    
                    # Wait for command to start executing
                    time.sleep(1)
                    
                    # Read output with longer timeout for show commands
                    cmd_timeout = 30 if cmd.startswith("show") else 15
                    output = self._telnet_read_until_prompts(
                        tn, 
                        [b"#", b"$", b">", b"]", b"---More---"],
                        timeout=cmd_timeout
                    )
                    
                    # Handle pagination (---More---)
                    while b"---More---" in output or b"--More--" in output:
                        tn.write(b" ")  # Space to continue
                        time.sleep(0.5)
                        more_output = self._telnet_read_until_prompts(
                            tn, [b"#", b"$", b">", b"]", b"---More---"],
                            timeout=10
                        )
                        output += more_output
                        if b"---More---" not in more_output and b"--More--" not in more_output:
                            break
                    
                    output_str = output.decode('utf-8', errors='ignore')
                    
                    # Check if we got meaningful output
                    if not output_str.strip() or output_str.strip() == cmd:
                        output_str = f"[Command executed but no output captured. Raw bytes: {len(output)}]"
                    
                    logger.info(f"Command {cmd} output length: {len(output_str)}")
                    
                    parsed_data = {}
                    if parser and output_str:
                        try:
                            parsed_data = parser(output_str)
                        except Exception as pe:
                            logger.warning(f"Parser error for {cmd}: {pe}")
                    
                    debug_results.append(DebugResult(
                        command=cmd,
                        output=output_str,
                        timestamp=timestamp,
                        success=True,
                        parsed_data=parsed_data
                    ))
                except Exception as e:
                    logger.exception(f"Command {cmd} failed: {e}")
                    debug_results.append(DebugResult(
                        command=cmd,
                        output=str(e),
                        timestamp=datetime.now().isoformat(),
                        success=False,
                        diagnosis=f"Command failed: {e}"
                    ))
                    
        except Exception as e:
            logger.exception(f"Telnet debug error: {e}")
        finally:
            if tn:
                try:
                    tn.close()
                except:
                    pass
        
        return debug_results
    
    def _execute_rpi_commands(self, config: GICIConfig, commands: list) -> list:
        """Execute a list of commands via RPI GICI"""
        from modules.gici_debug import DebugResult
        from datetime import datetime
        
        debug_results = []
        client = None
        shell = None
        
        try:
            logger.info(f"Connecting to RPI {config.terminal_server_ip}")
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            rpi_user = config.rpi_username or "pi"
            rpi_pass = config.rpi_password or self.DEFAULT_RPI_CREDS[1]
            
            client.connect(
                hostname=config.terminal_server_ip,
                port=22,
                username=rpi_user,
                password=rpi_pass,
                timeout=config.timeout,
                look_for_keys=False,
                allow_agent=False
            )
            
            shell = client.invoke_shell()
            time.sleep(1)
            if shell.recv_ready():
                shell.recv(4096)
            
            # Connect to console
            core_suffix = ".0" if "core0" in config.gici_type else ".1"
            console_cmd = f"console connect {config.terminal_server_port}{core_suffix}\n"
            shell.send(console_cmd)
            time.sleep(3)
            shell.send("\n")
            time.sleep(1)
            
            output = ""
            if shell.recv_ready():
                output = shell.recv(8192).decode('utf-8', errors='ignore')
            
            # Login to device
            if "core0" in config.gici_type:
                dev_user, dev_pass = config.device_username or "root", config.device_password or "2x2=4"
            else:
                dev_user, dev_pass = config.device_username or "admin", config.device_password or "admin"
            
            if "login:" in output.lower():
                shell.send(dev_user + "\n")
                time.sleep(1)
                if shell.recv_ready():
                    output = shell.recv(4096).decode('utf-8', errors='ignore')
                if "password" in output.lower():
                    shell.send(dev_pass + "\n")
                    time.sleep(2)
                    if shell.recv_ready():
                        shell.recv(4096)
            
            # Execute commands
            for cmd, name, parser in commands:
                try:
                    timestamp = datetime.now().isoformat()
                    
                    # Clear any pending output
                    if shell.recv_ready():
                        shell.recv(4096)
                    
                    logger.info(f"RPI executing command: {cmd}")
                    shell.send(cmd + "\n")
                    
                    # Wait and collect output with timeout
                    cmd_timeout = 30 if cmd.startswith("show") else 15
                    output_str = self._read_shell_output(shell, timeout=cmd_timeout)
                    
                    # Check for meaningful output
                    if not output_str.strip() or output_str.strip() == cmd:
                        output_str = f"[Command executed but no output captured]"
                    
                    logger.info(f"RPI command {cmd} output length: {len(output_str)}")
                    
                    parsed_data = {}
                    if parser and output_str:
                        try:
                            parsed_data = parser(output_str)
                        except Exception as pe:
                            logger.warning(f"Parser error for {cmd}: {pe}")
                    
                    debug_results.append(DebugResult(
                        command=cmd,
                        output=output_str,
                        timestamp=timestamp,
                        success=True,
                        parsed_data=parsed_data
                    ))
                except Exception as e:
                    logger.exception(f"RPI command {cmd} failed: {e}")
                    debug_results.append(DebugResult(
                        command=cmd,
                        output=str(e),
                        timestamp=datetime.now().isoformat(),
                        success=False,
                        diagnosis=f"Command failed: {e}"
                    ))
            
            # Exit picocom
            shell.send("\x01\x18")
            time.sleep(1)
            
        except Exception as e:
            logger.exception(f"RPI debug error: {e}")
        finally:
            if shell:
                try:
                    shell.close()
                except:
                    pass
            if client:
                try:
                    client.close()
                except:
                    pass
        
        return debug_results
    
    def _run_confd_cli_command(self, config: GICIConfig):
        """Run confd_cli command to check software revisions (Core-0 only)"""
        from modules.gici_debug import (
            Core0DebugCommands, DebugOutputParser, DebugResult
        )
        from datetime import datetime
        
        # This would require entering confd_cli, running command, then exiting
        # For now, return None - full implementation would need interactive session management
        return None


# Convenience functions for API use
def create_gici_config(data: dict) -> GICIConfig:
    """Create GICIConfig from request data"""
    return GICIConfig(
        console_type=data.get('console_type', 'telnet'),
        gici_type=data.get('gici_type', 'nt-a-core0'),
        terminal_server_ip=data.get('terminal_server_ip', ''),
        terminal_server_port=int(data.get('terminal_server_port', 23)),
        terminal_server_username=data.get('terminal_server_username', 'admin'),
        terminal_server_password=data.get('terminal_server_password', 'FNBBNchenn@!'),
        line_number=int(data.get('line_number', 0)),
        device_username=data.get('device_username', ''),
        device_password=data.get('device_password', ''),
        rpi_username=data.get('rpi_username', 'pi'),
        rpi_password=data.get('rpi_password', 'FNBBNchenn@!'),
        timeout=int(data.get('timeout', 30))
    )

