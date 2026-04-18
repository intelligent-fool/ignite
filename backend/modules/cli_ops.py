"""
IGNITE - CLI Operations Module
Handles CLI-based operations: Factory image download, CTO configurations
"""

import os
import logging
import json
import time
import subprocess
from typing import Dict, Any, Optional
import paramiko

logger = logging.getLogger('IGNITE.CLIOps')


class CLIOperationsManager:
    """Manager for CLI-based device operations"""
    
    def __init__(self):
        self.templates_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'config', 'topology_templates'
        )
        self.ssh_timeout = 30
        self.command_timeout = 300  # 5 minutes for long operations
    
    def _get_ssh_client(self, device_ip: str, username: str, 
                        password: str, port: int = 22) -> paramiko.SSHClient:
        """Create and return an SSH client"""
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        client.connect(
            hostname=device_ip,
            port=port,
            username=username,
            password=password,
            timeout=self.ssh_timeout,
            look_for_keys=False,
            allow_agent=False
        )
        
        return client
    
    def _get_interactive_shell(self, client: paramiko.SSHClient) -> paramiko.Channel:
        """Get an interactive shell channel for MD-CLI sessions"""
        shell = client.invoke_shell(term='vt100', width=200, height=50)
        shell.settimeout(self.ssh_timeout)
        # Wait for initial prompt
        time.sleep(2)
        # Clear initial output
        if shell.recv_ready():
            shell.recv(65535)
        return shell
    
    def _send_shell_command(self, shell: paramiko.Channel, command: str, 
                            wait_time: float = 1.0, expect_prompt: bool = True) -> str:
        """Send a command to an interactive shell and return output"""
        # Send the command
        shell.send(command + '\n')
        
        # Wait for command to be processed
        time.sleep(wait_time)
        
        # Collect output
        output = ''
        max_wait = 30  # Maximum seconds to wait for output
        waited = 0
        
        while waited < max_wait:
            if shell.recv_ready():
                chunk = shell.recv(65535).decode('utf-8', errors='ignore')
                output += chunk
                # Check if we got a prompt back (indicates command completed)
                if expect_prompt and ('#' in chunk or '>' in chunk or '?' in chunk):
                    break
            else:
                time.sleep(0.5)
                waited += 0.5
                # If no more data coming and we have some output, assume done
                if output and waited > 2:
                    break
        
        return output
    
    def _execute_command(self, client: paramiko.SSHClient, command: str,
                         timeout: int = None) -> Dict[str, Any]:
        """Execute a command on the device"""
        timeout = timeout or self.command_timeout
        
        try:
            stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
            
            output = stdout.read().decode('utf-8', errors='ignore')
            error = stderr.read().decode('utf-8', errors='ignore')
            exit_status = stdout.channel.recv_exit_status()
            
            return {
                'success': exit_status == 0,
                'output': output,
                'error': error,
                'exit_status': exit_status
            }
        except Exception as e:
            return {
                'success': False,
                'output': '',
                'error': str(e),
                'exit_status': -1
            }
    
    def download_factory_image(self, device_ip: str, username: str,
                               password: str, image_url: str,
                               destination_path: str = '/cf3/',
                               port: int = 22) -> Dict[str, Any]:
        """
        Download factory (source) image onto the device
        
        The factory image is the software package preloaded on a board
        before shipping to the customer.
        
        Args:
            device_ip: Device IP address
            username: SSH username
            password: SSH password
            image_url: URL/path to download the image from (FTP/SFTP/HTTP)
            destination_path: Destination path on device
            port: SSH port
            
        Returns:
            Dictionary with operation result
        """
        result = {
            'success': False,
            'device_ip': device_ip,
            'operation': 'download_factory_image',
            'details': {}
        }
        
        client = None
        
        try:
            logger.info(f"Connecting to {device_ip} for factory image download")
            client = self._get_ssh_client(device_ip, username, password, port)
            
            # Check available disk space first
            logger.info("Checking available disk space")
            space_check = self._execute_command(client, f'file dir {destination_path}')
            result['details']['disk_check'] = space_check['output']
            
            # Determine protocol from URL
            protocol = self._get_protocol(image_url)
            
            # Build the download command based on protocol
            if protocol == 'ftp':
                download_cmd = f'file copy {image_url} {destination_path}'
            elif protocol == 'sftp':
                download_cmd = f'file copy {image_url} {destination_path}'
            elif protocol == 'http' or protocol == 'https':
                download_cmd = f'file copy {image_url} {destination_path}'
            else:
                # Local copy or default
                download_cmd = f'file copy {image_url} {destination_path}'
            
            logger.info(f"Executing download command: {download_cmd}")
            download_result = self._execute_command(
                client, 
                download_cmd, 
                timeout=self.command_timeout
            )
            
            result['details']['download_output'] = download_result['output']
            result['details']['download_command'] = download_cmd
            
            if download_result['success'] or 'completed' in download_result['output'].lower():
                # Verify the download
                filename = os.path.basename(image_url.split('?')[0])
                verify_cmd = f'file dir {destination_path}{filename}'
                verify_result = self._execute_command(client, verify_cmd)
                
                result['details']['verification'] = verify_result['output']
                result['success'] = True
                result['message'] = f'Factory image downloaded successfully to {destination_path}'
            else:
                result['message'] = 'Factory image download may have failed'
                result['details']['error'] = download_result.get('error', 'Unknown error')
            
        except paramiko.AuthenticationException:
            result['message'] = 'Authentication failed'
            result['details']['error'] = 'Invalid username or password'
        except Exception as e:
            logger.exception(f"Error downloading factory image to {device_ip}")
            result['message'] = f'Error during download: {str(e)}'
            result['details']['error'] = str(e)
        finally:
            if client:
                try:
                    client.close()
                except Exception:
                    pass
        
        return result
    
    def _get_protocol(self, url: str) -> str:
        """Extract protocol from URL"""
        if '://' in url:
            return url.split('://')[0].lower()
        return 'local'
    
    def apply_cto_configuration(self, device_ip: str, username: str,
                                password: str, topology_type: str,
                                custom_config: Optional[Dict] = None,
                                port: int = 922,
                                edited_commands: Optional[list] = None) -> Dict[str, Any]:
        """
        Apply CTO (Config To Order) configuration based on deployment topology
        Uses safe commit workflow: commit confirmed 60 -> reachability check -> accept/rollback
        
        Uses interactive shell session to maintain MD-CLI state between commands.
        
        Args:
            device_ip: Device IP address
            username: SSH username
            password: SSH password
            topology_type: Type of deployment topology
            custom_config: Optional custom configuration parameters
            port: SSH port (default: 922 for ihub-ne)
            edited_commands: Optional list of user-edited commands to use instead of template
            
        Returns:
            Dictionary with operation result
        """
        result = {
            'success': False,
            'device_ip': device_ip,
            'operation': 'apply_cto',
            'topology_type': topology_type,
            'details': {}
        }
        
        client = None
        shell = None
        commit_pending = False
        use_edited_commands = edited_commands is not None and len(edited_commands) > 0
        
        try:
            # Load topology template
            template = self._load_topology_template(topology_type)
            
            if not template:
                result['message'] = f'Unknown topology type: {topology_type}'
                return result
            
            # Merge with custom config if provided
            if custom_config:
                template = self._merge_config(template, custom_config)
            
            logger.info(f"Connecting to {device_ip}:{port} for CTO configuration")
            client = self._get_ssh_client(device_ip, username, password, port)
            
            # Get interactive shell for MD-CLI session
            logger.info("Opening interactive shell session...")
            shell = self._get_interactive_shell(client)
            
            result['details']['commands_executed'] = []
            result['details']['command_outputs'] = []
            
            # Step 1: Enter configuration mode
            logger.info("Entering edit-config global mode...")
            config_output = self._send_shell_command(shell, 'edit-config global', wait_time=2)
            result['details']['config_mode'] = config_output
            result['details']['command_outputs'].append({
                'command': 'edit-config global',
                'output': config_output,
                'phase': 'setup'
            })
            
            # Step 2: Delete current configuration
            logger.info("Deleting current configuration...")
            delete_output = self._send_shell_command(shell, 'delete configure', wait_time=3)
            result['details']['cleanup_delete'] = delete_output
            result['details']['command_outputs'].append({
                'command': 'delete configure',
                'output': delete_output,
                'phase': 'cleanup'
            })
            
            # Step 3: Load default configuration
            logger.info("Loading default.cfg...")
            default_output = self._send_shell_command(shell, 'exec mnt/cf/ihub/config/default.cfg', wait_time=5)
            result['details']['cleanup_default_cfg'] = default_output
            result['details']['command_outputs'].append({
                'command': 'exec mnt/cf/ihub/config/default.cfg',
                'output': default_output,
                'phase': 'cleanup'
            })
            
            # Step 4: Execute config commands
            if use_edited_commands:
                logger.info(f"Using {len(edited_commands)} user-edited commands")
                result['details']['using_edited_commands'] = True
                for cmd in edited_commands:
                    cmd = cmd.strip()
                    if not cmd or cmd.startswith('#'):
                        continue
                    
                    logger.info(f"Executing (edited): {cmd}")
                    cmd_output = self._send_shell_command(shell, cmd, wait_time=1.5)
                    result['details']['commands_executed'].append(cmd)
                    result['details']['command_outputs'].append({
                        'command': cmd,
                        'output': cmd_output,
                        'phase': 'config'
                    })
            else:
                config_commands = template.get('config_commands', template.get('commands', []))
                if config_commands:
                    logger.info(f"Executing {len(config_commands)} configuration commands")
                    config = template.get('default_values', {}).copy()
                    if custom_config:
                        config.update(custom_config)
                    
                    for cmd_template in config_commands:
                        try:
                            cmd = cmd_template.format(**config)
                        except KeyError as e:
                            logger.warning(f"Missing value for command: {e}")
                            continue  # Skip commands with missing params
                        
                        logger.info(f"Executing: {cmd}")
                        cmd_output = self._send_shell_command(shell, cmd, wait_time=1.5)
                        result['details']['commands_executed'].append(cmd)
                        result['details']['command_outputs'].append({
                            'command': cmd,
                            'output': cmd_output,
                            'phase': 'config'
                        })
            
            result['details']['total_commands'] = len(result['details']['commands_executed'])
            
            # Step 5: Validate configuration
            logger.info("Validating configuration...")
            validate_output = self._send_shell_command(shell, 'validate', wait_time=5)
            result['details']['validate'] = validate_output
            
            # Check for validation errors
            if 'error' in validate_output.lower() or 'failed' in validate_output.lower():
                logger.error(f"Validation failed: {validate_output}")
                result['message'] = f'Validation failed: {validate_output}'
                # Discard changes
                discard_output = self._send_shell_command(shell, 'discard /', wait_time=2)
                result['details']['discard'] = discard_output
                return result
            
            # Step 6: Safe commit with confirmation timeout
            logger.info("Executing: commit confirmed 60")
            commit_output = self._send_shell_command(shell, 'commit confirmed 60', wait_time=5)
            result['details']['commit_confirmed'] = commit_output
            commit_pending = True
            
            # Check if commit had errors
            if 'error' in commit_output.lower() or 'failed' in commit_output.lower():
                logger.error(f"Commit failed: {commit_output}")
                result['message'] = f'Commit failed: {commit_output}'
                commit_pending = False
                discard_output = self._send_shell_command(shell, 'discard /', wait_time=2)
                result['details']['discard'] = discard_output
                return result
            
            # Step 7: Reachability check
            logger.info("Waiting for configuration to take effect...")
            time.sleep(3)
            
            logger.info("Verifying device reachability...")
            result['details']['reachability_checks'] = []
            
            MAX_CHECKS = 4
            CHECK_INTERVAL = 5
            device_reachable = False
            
            for attempt in range(1, MAX_CHECKS + 1):
                ping_success = False
                try:
                    ping_cmd = ['ping', '-n', '3', '-w', '2000', device_ip]
                    ping_result = subprocess.run(ping_cmd, capture_output=True, text=True, timeout=15)
                    ping_success = ping_result.returncode == 0
                    logger.info(f"Ping attempt {attempt}: {'SUCCESS' if ping_success else 'FAILED'}")
                except Exception as e:
                    logger.warning(f"Ping error: {e}")
                
                result['details']['reachability_checks'].append({
                    'attempt': attempt,
                    'ping_success': ping_success,
                    'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
                })
                
                if ping_success:
                    device_reachable = True
                    break
                elif attempt < MAX_CHECKS:
                    time.sleep(CHECK_INTERVAL)
            
            if device_reachable:
                # Step 8a: Confirm the commit
                logger.info("Device reachable - confirming commit...")
                accept_output = self._send_shell_command(shell, 'commit confirmed accept', wait_time=3)
                result['details']['commit_confirmed_accept'] = accept_output
                commit_pending = False
                
                # Step 9: OAM Save - backup working config
                logger.info("Executing OAM save commands...")
                result['details']['oam_save'] = {}
                
                # Get mgmt interface name from config
                mgmt_interface_name = 'inband-mgmt-itf'  # Default
                if custom_config and custom_config.get('mgmt_interface_name'):
                    mgmt_interface_name = custom_config['mgmt_interface_name']
                elif template and template.get('default_values', {}).get('mgmt_interface_name'):
                    mgmt_interface_name = template['default_values']['mgmt_interface_name']
                
                # Configure oamsave on mgmt interface
                oamsave_cmd = f'configure service ies 2 interface {mgmt_interface_name} oamsave true'
                oamsave_output = self._send_shell_command(shell, oamsave_cmd, wait_time=2)
                result['details']['oam_save']['interface_oamsave'] = oamsave_output
                
                # Commit the oamsave config
                oam_commit_output = self._send_shell_command(shell, 'commit', wait_time=3)
                result['details']['oam_save']['commit'] = oam_commit_output
                
                # Trigger OAM save action
                oam_action_output = self._send_shell_command(shell, 'action-rpc ihub-database oamsave true', wait_time=5)
                result['details']['oam_save']['action_rpc'] = oam_action_output
                
                logger.info("OAM save completed")
                
                result['success'] = True
                result['message'] = f'CTO configuration applied successfully for {topology_type} topology (OAM saved)'
            else:
                # Step 8b: Device not reachable - rely on auto-rollback
                logger.error("Device NOT reachable - commit will auto-rollback")
                result['message'] = 'Device not reachable after config apply - commit will auto-rollback in 60 seconds'
                
                try:
                    discard_output = self._send_shell_command(shell, 'discard /', wait_time=2)
                    result['details']['discard'] = discard_output
                    commit_pending = False
                except Exception:
                    logger.warning("Could not send discard - relying on auto-rollback")
            
            # Exit config mode
            try:
                self._send_shell_command(shell, 'exit all', wait_time=1)
            except Exception:
                pass
            
        except paramiko.AuthenticationException:
            result['message'] = 'Authentication failed'
            result['details']['error'] = 'Invalid username or password'
        except Exception as e:
            logger.exception(f"Error applying CTO configuration to {device_ip}")
            result['message'] = f'Error applying configuration: {str(e)}'
            result['details']['error'] = str(e)
        finally:
            if shell:
                try:
                    shell.close()
                except Exception:
                    pass
            if client:
                try:
                    client.close()
                except Exception:
                    pass
        
        return result
    
    def _load_topology_template(self, topology_type: str) -> Optional[Dict]:
        """Load a topology template from file"""
        template_file = os.path.join(self.templates_dir, f'{topology_type}.json')
        
        logger.info(f"Loading topology template from: {template_file}")
        
        try:
            with open(template_file, 'r') as f:
                template = json.load(f)
                logger.info(f"Successfully loaded template: {topology_type}")
                return template
        except FileNotFoundError:
            logger.warning(f"Template file not found: {template_file}, trying defaults")
            # Return a default template based on topology type
            return self._get_default_template(topology_type)
        except Exception as e:
            logger.exception(f"Error loading topology template: {topology_type}")
            return None
    
    def _get_default_template(self, topology_type: str) -> Optional[Dict]:
        """Get a default template for known topology types"""
        # Define cleanup commands common to all topologies
        common_cleanup = [
            "configure delete lag 1",
            "configure delete lag 2",
            "configure delete service vpls 4093",
            'configure delete service ies "2" interface "mgmt_ztp"',
            "configure system delete dhcpv4-client",
            "configure system delete dhcpv6-client",
            "configure system delete call-home",
            "configure system delete node-ip"
        ]
        
        templates = {
            'oob_mgmt': {
                'name': 'OOB Management',
                'description': 'Out-of-Band management - device managed directly via OOB port (1/2/1)',
                'topology_type': 'oob_mgmt',
                'management_mode': 'outband',
                'default_values': {
                    'mgmt_interface_name': 'outband-mgmt-itf',
                    'prefix_length': '24'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    "configure port 1/2/1 admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap 1/2/1:{mgmt_vlan_id} admin-state enable',
                    'configure system security management allow-ssh true'
                ]
            },
            'inband_uplink_port': {
                'name': 'Inband Uplink Port',
                'description': 'Inband management via single uplink port',
                'topology_type': 'inband_uplink_port',
                'management_mode': 'inband',
                'default_values': {
                    'mgmt_interface_name': 'inband-mgmt-itf',
                    'prefix_length': '24',
                    'connector_breakout': 'c4-10g'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    "configure port {interconnection_connector_port_1} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_1} admin-state enable",
                    "configure port {interconnection_port_1} admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_1}:{mgmt_vlan_id} admin-state enable',
                    'configure system security management allow-ssh true'
                ]
            },
            'inband_uplink_lag': {
                'name': 'Inband Uplink LAG',
                'description': 'Inband management via LAG bundle',
                'topology_type': 'inband_uplink_lag',
                'management_mode': 'inband',
                'default_values': {
                    'mgmt_interface_name': 'inband-mgmt-itf',
                    'prefix_length': '24',
                    'connector_breakout': 'c4-10g',
                    'lag_id': '10'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    "configure port {interconnection_connector_port_1} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_1} admin-state enable",
                    "configure port {interconnection_port_1} admin-state enable",
                    "configure port {interconnection_connector_port_2} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_2} admin-state enable",
                    "configure port {interconnection_port_2} admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    "configure lag {lag_id} admin-state enable",
                    "configure lag {lag_id} lacp mode active",
                    "configure lag {lag_id} lacp administrative-key 32768",
                    "configure lag {lag_id} port {interconnection_port_1} priority 32768",
                    "configure lag {lag_id} port {interconnection_port_2} priority 32768",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap lag-{lag_id}:{mgmt_vlan_id} admin-state enable',
                    'configure system security management allow-ssh true'
                ]
            },
            'inband_rstp': {
                'name': 'Inband RSTP',
                'description': 'Inband management with RSTP for mesh topology',
                'topology_type': 'inband_rstp',
                'management_mode': 'inband',
                'default_values': {
                    'mgmt_interface_name': 'inband-mgmt-itf',
                    'prefix_length': '24',
                    'connector_breakout': 'c4-10g',
                    'control_vpls_service_name': 'mvpls',
                    'control_vpls_service_id': '300'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    "configure port {interconnection_connector_port_1} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_1} admin-state enable",
                    "configure port {interconnection_port_1} admin-state enable",
                    "configure port {interconnection_connector_port_2} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_2} admin-state enable",
                    "configure port {interconnection_port_2} admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} service-id {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_1}:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_2}:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" m-vpls true service-id {control_vpls_service_id} customer "1" admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" stp mode rstp admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_1}:no-tag admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_2}:no-tag admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_1}:no-tag stp admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_2}:no-tag stp admin-state enable',
                    'configure system security management allow-ssh true'
                ]
            },
            'inband_mstp': {
                'name': 'Inband MSTP',
                'description': 'Inband management with MSTP for mesh topology',
                'topology_type': 'inband_mstp',
                'management_mode': 'inband',
                'default_values': {
                    'mgmt_interface_name': 'inband-mgmt-itf',
                    'prefix_length': '24',
                    'connector_breakout': 'c4-10g',
                    'control_vpls_service_name': 'mvpls',
                    'control_vpls_service_id': '300',
                    'mst_instance': '1',
                    'mst_path_cost': '10',
                    'mst_port_priority': '128'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    "configure port {interconnection_connector_port_1} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_1} admin-state enable",
                    "configure port {interconnection_port_1} admin-state enable",
                    "configure port {interconnection_connector_port_2} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_2} admin-state enable",
                    "configure port {interconnection_port_2} admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} service-id {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_1}:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_2}:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" m-vpls true service-id "{control_vpls_service_id}" customer "1" admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" stp mode mstp admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" stp mode mstp mst-instance {mst_instance} vlan-range "{mgmt_vlan_id}"',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_1}:no-tag admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_2}:no-tag admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_1}:no-tag stp admin-state enable mst-instance {mst_instance} mst-path-cost {mst_path_cost} mst-port-priority {mst_port_priority}',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_2}:no-tag stp admin-state enable mst-instance {mst_instance} mst-path-cost {mst_path_cost} mst-port-priority {mst_port_priority}',
                    'configure system security management allow-ssh true'
                ]
            },
            'inband_erps': {
                'name': 'Inband ERPS',
                'description': 'Inband management with ERPS for ring topology',
                'topology_type': 'inband_erps',
                'management_mode': 'inband',
                'default_values': {
                    'mgmt_interface_name': 'inband-mgmt-itf',
                    'prefix_length': '24',
                    'connector_breakout': 'c4-10g',
                    'eth_ring_id': '10',
                    'rpl_node': 'none',
                    'ccm_interval': '100ms',
                    'mep_id_path_a': '100',
                    'mep_id_path_b': '200',
                    'remote_mep_path_a': '300',
                    'remote_mep_path_b': '400'
                },
                'cleanup_commands': common_cleanup,
                'config_commands': [
                    'configure eth-cfm domain "1" level 7 format none association "1" string "path1" ccm-interval {ccm_interval} remote-mep {remote_mep_path_a}',
                    'configure eth-cfm domain "1" level 7 format none association "2" string "path2" ccm-interval {ccm_interval} remote-mep {remote_mep_path_b}',
                    "configure eth-ring {eth_ring_id} rpl-node {rpl_node} admin-state enable",
                    'configure eth-ring {eth_ring_id} path "a" port-and-raps-tag {interconnection_port_1}:{raps_vlan_id} eth-cfm mep "1" ma-admin-name "1" mep-id {mep_id_path_a} ccm true control-mep true admin-state enable',
                    'configure eth-ring {eth_ring_id} path "b" port-and-raps-tag {interconnection_port_2}:{raps_vlan_id} eth-cfm mep "1" ma-admin-name "2" mep-id {mep_id_path_b} ccm true control-mep true admin-state enable',
                    "configure port {interconnection_connector_port_1} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_1} admin-state enable",
                    "configure port {interconnection_port_1} admin-state enable",
                    "configure port {interconnection_connector_port_2} connector breakout {connector_breakout}",
                    "configure port {interconnection_connector_port_2} admin-state enable",
                    "configure port {interconnection_port_2} admin-state enable",
                    "configure port 1/5/1 admin-state enable",
                    'configure router "Base" static-routes route {static_route} route-type unicast next-hop "{interface_gateway_ip}" admin-state enable',
                    'configure service ies "2" customer 1',
                    'configure service ies "2" interface {mgmt_interface_name} admin-state enable ipv4 primary address {mgmt_interface_ip} prefix-length {prefix_length}',
                    'configure service ies "2" interface {mgmt_interface_name} sap 1/5/1:{mgmt_vlan_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" v-vpls true vlan {mgmt_vlan_id} service-id {mgmt_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_1}:{mgmt_vlan_id} eth-ring {eth_ring_id} admin-state enable',
                    'configure service vpls "{mgmt_service_name}" sap {interconnection_port_2}:{mgmt_vlan_id} eth-ring {eth_ring_id} admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" v-vpls true vlan {raps_vlan_id} service-id {raps_vlan_id} customer "1" admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_1}:{raps_vlan_id} eth-ring {eth_ring_id} admin-state enable',
                    'configure service vpls "{control_vpls_service_name}" sap {interconnection_port_2}:{raps_vlan_id} eth-ring {eth_ring_id} admin-state enable',
                    'configure system security management allow-ssh true'
                ]
            },
            'standalone': {
                'name': 'Standalone',
                'description': 'Single device standalone configuration',
                'base_config': {
                    'system_name': 'IHUB-STANDALONE',
                    'management_interface': 'mgmt',
                    'routing_protocol': 'static'
                },
                'commands': [
                    'system name "{system_name}"',
                    'router interface "{management_interface}" address {mgmt_ip}/24',
                ]
            },
            'ring': {
                'name': 'Ring Topology',
                'description': 'Ring topology with protection',
                'base_config': {
                    'system_name': 'IHUB-RING',
                    'ring_id': 1,
                    'ring_ports': ['1/1/1', '1/1/2']
                },
                'commands': [
                    'system name "{system_name}"',
                    'eth-ring {ring_id}',
                    'eth-ring {ring_id} port0 {ring_ports[0]}',
                    'eth-ring {ring_id} port1 {ring_ports[1]}',
                ]
            },
            'mesh': {
                'name': 'Mesh Topology',
                'description': 'Full mesh connectivity',
                'base_config': {
                    'system_name': 'IHUB-MESH'
                },
                'commands': [
                    'system name "{system_name}"'
                ]
            },
            'dual_homing': {
                'name': 'Dual Homing',
                'description': 'Dual-homed configuration with redundancy',
                'base_config': {
                    'system_name': 'IHUB-DH',
                    'primary_uplink': '1/1/1',
                    'secondary_uplink': '1/1/2'
                },
                'commands': [
                    'system name "{system_name}"',
                    'router ospf area 0.0.0.0',
                ]
            },
            'lag_hierarchy': {
                'name': 'LAG Hierarchy',
                'description': 'Hierarchical LAG configuration',
                'base_config': {
                    'system_name': 'IHUB-LAG',
                    'lag_id': 1
                },
                'commands': [
                    'system name "{system_name}"',
                    'lag {lag_id}',
                ]
            }
        }
        
        return templates.get(topology_type)
    
    def _merge_config(self, template: Dict, custom_config: Dict) -> Dict:
        """Merge custom configuration with template"""
        merged = template.copy()
        
        if 'base_config' in merged and custom_config:
            merged['base_config'].update(custom_config)
        
        # Also merge default values with custom config for command generation
        if 'default_values' in merged and custom_config:
            for key, value in merged['default_values'].items():
                if key not in custom_config:
                    custom_config[key] = value
        
        return merged
    
    def _generate_cto_commands(self, template: Dict, 
                               custom_config: Optional[Dict] = None) -> list:
        """Generate CLI commands from template"""
        commands = []
        
        # Get command templates - support both 'commands' and 'config_commands'
        cmd_templates = template.get('config_commands', template.get('commands', []))
        cleanup_cmds = template.get('cleanup_commands', [])
        
        if not cmd_templates:
            return commands
        
        # Build config from defaults and custom values
        config = template.get('default_values', {}).copy()
        if template.get('base_config'):
            config.update(template['base_config'])
        if custom_config:
            config.update(custom_config)
        
        # Add cleanup commands first
        for cmd_template in cleanup_cmds:
            try:
                cmd = cmd_template.format(**config)
                commands.append(cmd)
            except KeyError as e:
                logger.warning(f"Missing config value for cleanup command: {e}")
                commands.append(cmd_template)  # Add as-is if no substitution needed
        
        # Add config commands
        for cmd_template in cmd_templates:
            try:
                cmd = cmd_template.format(**config)
                commands.append(cmd)
            except KeyError as e:
                logger.warning(f"Missing config value for command: {e}")
                commands.append(f"# SKIPPED (missing value): {cmd_template}")
        
        return commands
    
    def preview_cto_commands(self, topology_type: str, 
                             custom_config: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Preview CTO commands without executing them
        
        Args:
            topology_type: Type of deployment topology
            custom_config: Custom configuration parameters
            
        Returns:
            Dictionary with preview result
        """
        result = {
            'success': False,
            'topology_type': topology_type,
            'commands': [],
            'message': ''
        }
        
        try:
            # Load topology template
            template = self._load_topology_template(topology_type)
            
            if not template:
                result['message'] = f'Unknown topology type: {topology_type}'
                return result
            
            # Merge with custom config if provided
            if custom_config:
                template = self._merge_config(template, custom_config)
            
            # Generate commands
            commands = self._generate_cto_commands(template, custom_config)
            
            result['success'] = True
            result['commands'] = commands
            result['template_info'] = {
                'name': template.get('name', topology_type),
                'description': template.get('description', '')
            }
            result['message'] = f'Generated {len(commands)} commands for {topology_type}'
            
        except Exception as e:
            logger.exception(f"Error previewing CTO commands: {e}")
            result['message'] = str(e)
        
        return result
    
    def get_available_topologies(self) -> Dict[str, Any]:
        """Get list of available deployment topologies"""
        topologies = [
            {
                'id': 'oob_mgmt',
                'name': 'OOB Management',
                'description': 'Out-of-Band management - device managed directly via OOB port (1/2/1)',
                'management_mode': 'outband',
                'required_params': ['static_route', 'interface_gateway_ip', 'mgmt_interface_name', 
                                   'mgmt_interface_ip', 'prefix_length', 'mgmt_vlan_id', 'mgmt_service_name']
            },
            {
                'id': 'inband_uplink_port',
                'name': 'Inband Uplink Port',
                'description': 'Inband management via single uplink port to Secondary DUT',
                'management_mode': 'inband',
                'required_params': ['interconnection_connector_port_1', 'interconnection_port_1', 
                                   'connector_breakout', 'static_route', 'interface_gateway_ip',
                                   'mgmt_interface_name', 'mgmt_interface_ip', 'prefix_length',
                                   'mgmt_vlan_id', 'mgmt_service_name']
            },
            {
                'id': 'inband_uplink_lag',
                'name': 'Inband Uplink LAG',
                'description': 'Inband management via LAG bundle to Secondary DUT',
                'management_mode': 'inband',
                'required_params': ['interconnection_connector_port_1', 'interconnection_connector_port_2',
                                   'interconnection_port_1', 'interconnection_port_2', 'connector_breakout',
                                   'lag_id', 'static_route', 'interface_gateway_ip', 'mgmt_interface_name',
                                   'mgmt_interface_ip', 'prefix_length', 'mgmt_vlan_id', 'mgmt_service_name']
            },
            {
                'id': 'inband_rstp',
                'name': 'Inband RSTP',
                'description': 'Inband management with RSTP for mesh topology loop prevention',
                'management_mode': 'inband',
                'required_params': ['interconnection_connector_port_1', 'interconnection_connector_port_2',
                                   'interconnection_port_1', 'interconnection_port_2', 'connector_breakout',
                                   'static_route', 'interface_gateway_ip', 'mgmt_interface_name',
                                   'mgmt_interface_ip', 'prefix_length', 'mgmt_vlan_id', 'mgmt_service_name',
                                   'control_vpls_service_name', 'control_vpls_service_id']
            },
            {
                'id': 'inband_mstp',
                'name': 'Inband MSTP',
                'description': 'Inband management with MSTP for per-VLAN spanning trees',
                'management_mode': 'inband',
                'required_params': ['interconnection_connector_port_1', 'interconnection_connector_port_2',
                                   'interconnection_port_1', 'interconnection_port_2', 'connector_breakout',
                                   'static_route', 'interface_gateway_ip', 'mgmt_interface_name',
                                   'mgmt_interface_ip', 'prefix_length', 'mgmt_vlan_id', 'mgmt_service_name',
                                   'control_vpls_service_name', 'control_vpls_service_id']
            },
            {
                'id': 'inband_erps',
                'name': 'Inband ERPS',
                'description': 'Inband management with ERPS for ring topology protection',
                'management_mode': 'inband',
                'required_params': ['interconnection_connector_port_1', 'interconnection_connector_port_2',
                                   'interconnection_port_1', 'interconnection_port_2', 'connector_breakout',
                                   'static_route', 'interface_gateway_ip', 'mgmt_interface_name',
                                   'mgmt_interface_ip', 'prefix_length', 'mgmt_vlan_id', 'mgmt_service_name',
                                   'control_vpls_service_name', 'raps_vlan_id', 'eth_ring_id']
            }
        ]
        
        return {
            'success': True,
            'topologies': topologies
        }
    
    def get_device_info(self, device_ip: str, username: str,
                        password: str, port: int = 22) -> Dict[str, Any]:
        """Get device information"""
        result = {
            'success': False,
            'device_ip': device_ip,
            'operation': 'get_device_info',
            'details': {}
        }
        
        client = None
        
        try:
            client = self._get_ssh_client(device_ip, username, password, port)
            
            # Get system information
            sys_info = self._execute_command(client, 'show system information')
            result['details']['system_info'] = sys_info['output']
            
            # Get version information
            version_info = self._execute_command(client, 'show version')
            result['details']['version'] = version_info['output']
            
            # Get card information
            card_info = self._execute_command(client, 'show card')
            result['details']['cards'] = card_info['output']
            
            result['success'] = True
            result['message'] = 'Device information retrieved successfully'
            
        except Exception as e:
            result['message'] = f'Error getting device info: {str(e)}'
            result['details']['error'] = str(e)
        finally:
            if client:
                try:
                    client.close()
                except Exception:
                    pass
        
        return result
