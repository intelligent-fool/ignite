"""
Software Manager Module for IGNITE

Handles software download, activation, and commit operations using:
1. NETCONF (port 832) - Primary method, open by default
2. CLI Macros (port 940) - Fallback if port is available

Software workflow:
1. Download software from URL
2. Activate software (with optional default-datastore cleanup)
3. Commit software

Author: IGNITE Team
"""

import logging
import socket
import time
import re
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List
from enum import Enum
import paramiko

logger = logging.getLogger(__name__)


# ============================================================================
# NETCONF RPC Templates
# ============================================================================

NETCONF_HELLO = '''<?xml version="1.0" encoding="UTF-8"?>
<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
<capabilities>
<capability>
urn:ietf:params:netconf:base:1.0
</capability>
</capabilities>
</hello>
]]>]]>'''

NETCONF_DOWNLOAD_RPC = '''<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{message_id}">
  <action xmlns="urn:ietf:params:xml:ns:yang:1">
    <hardware-state xmlns="urn:ietf:params:xml:ns:yang:ietf-hardware">
      <component>
        <name>Chassis</name>
        <software xmlns="urn:bbf:yang:bbf-software-image-management-one-dot-one">
          <software>
            <name>application_software</name>
            <download>
              <download-software>
                <url>{url}</url>
                <name>{sw_name}</name>
                <verify-enable xmlns="http://www.nokia.com/Fixed-Networks/BBA/yang/nokia-software-digital-signature-verification">{verify_enable}</verify-enable>
              </download-software>
            </download>
          </software>
        </software>
      </component>
    </hardware-state>
  </action>
</rpc>
]]>]]>'''

NETCONF_ACTIVATE_RPC = '''<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{message_id}">
  <action xmlns="urn:ietf:params:xml:ns:yang:1">
    <hardware-state xmlns="urn:ietf:params:xml:ns:yang:ietf-hardware">
      <component>
        <name>Chassis</name>
        <software xmlns="urn:bbf:yang:bbf-software-image-management-one-dot-one">
          <software>
            <name>application_software</name>
            <revisions>
              <revision>
                <name>{sw_name}</name>
                <activate-revision>
                  <activate>
                    <with-default-datastore xmlns="http://www.nokia.com/Fixed-Networks/BBA/yang/nokia-software-image-management-extension">{default_datastore}</with-default-datastore>
                  </activate>
                </activate-revision>
              </revision>
            </revisions>
          </software>
        </software>
      </component>
    </hardware-state>
  </action>
</rpc>
]]>]]>'''

NETCONF_COMMIT_RPC = '''<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{message_id}">
  <action xmlns="urn:ietf:params:xml:ns:yang:1">
    <hardware-state xmlns="urn:ietf:params:xml:ns:yang:ietf-hardware">
      <component>
        <name>Chassis</name>
        <software xmlns="urn:bbf:yang:bbf-software-image-management-one-dot-one">
          <software>
            <name>application_software</name>
            <revisions>
              <revision>
                <name>{sw_name}</name>
                <commit-revision>
                  <commit/>
                </commit-revision>
              </revision>
            </revisions>
          </software>
        </software>
      </component>
    </hardware-state>
  </action>
</rpc>
]]>]]>'''

# NETCONF RPC to retrieve software details (to check download status)
NETCONF_GET_SOFTWARE_DETAILS_RPC = '''<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{message_id}">
  <get>
    <filter type="subtree">
      <hardware-state xmlns="urn:ietf:params:xml:ns:yang:ietf-hardware">
        <component>
          <name>Chassis</name>
          <software xmlns="urn:bbf:yang:bbf-software-image-management-one-dot-one">
            <software-details xmlns="http://www.nokia.com/Fixed-Networks/BBA/yang/nokia-software-package-data">
              <revision>
                <name>{sw_name}</name>
              </revision>
            </software-details>
          </software>
        </component>
      </hardware-state>
    </filter>
  </get>
</rpc>
]]>]]>'''


# ============================================================================
# CLI Macro Templates (for port 940)
# ============================================================================

CLI_DOWNLOAD_MACRO = '''macro system-software-download component Chassis download-software-name {sw_name} software-name application_software url {url} verify-enable {verify_enable}'''

CLI_ACTIVATE_MACRO = '''macro system-software-activate component Chassis download-software-name {sw_name} software-name application_software default-datastore {default_datastore}'''

CLI_COMMIT_MACRO = '''macro system-software-commit component Chassis download-software-name {sw_name} software-name application_software'''

# Macro to check software download details/status
CLI_GET_SOFTWARE_DETAILS_MACRO = '''macro system-software-details-get component Chassis download-software-name {sw_name}'''


# ============================================================================
# Polling Configuration
# ============================================================================

DOWNLOAD_POLL_INTERVAL = 30       # Seconds between download status checks
DOWNLOAD_POLL_TIMEOUT = 1800      # Max seconds to wait for download (30 min)
REBOOT_POLL_INTERVAL = 15         # Seconds between reachability checks after reboot
REBOOT_POLL_TIMEOUT = 600         # Max seconds to wait for device to come back (10 min)
REBOOT_INITIAL_WAIT = 60          # Initial wait before polling after activate (device needs time to start rebooting)


class SoftwareMethod(Enum):
    """Method used for software operations"""
    NETCONF = "netconf"   # Port 832 - NETCONF RPC
    CLI_MACRO = "cli"     # Port 940 - CLI macros


@dataclass
class SoftwareConfig:
    """Configuration for software operations"""
    device_ip: str = ""
    
    # Software details
    build_url: str = ""              # URL to download from
    sw_name: str = ""                # Software revision name (e.g., L6GQAH62.599)
    default_datastore: bool = True   # Clean up config DB on activation
    verify_enable: bool = False      # Verify software after download
    
    # Connection settings
    netconf_port: int = 832          # NETCONF port (shelf-ne)
    cli_port: int = 940              # CLI/Macros port (shelf-ne CLI)
    
    # NETCONF Credentials (Port 832 - shelf-ne NETCONF)
    netconf_username: str = "admin"
    netconf_password: str = "admin"
    netconf_password2: str = ""      # Optional second password for some devices
    
    # CLI/Macros Credentials (Port 940 - shelf-ne CLI: cli_user=macros, techsupport=CLI)
    cli_username: str = "cli_user"
    cli_password: str = "cli_user"
    cli_password2: str = ""          # Optional second password
    
    # Method preference
    prefer_netconf: bool = True      # Try NETCONF first
    
    # Connection type for NETCONF
    netconf_use_ssh: bool = True     # Use SSH for NETCONF (vs raw TCP)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'device_ip': self.device_ip,
            'build_url': self.build_url,
            'sw_name': self.sw_name,
            'default_datastore': self.default_datastore,
            'verify_enable': self.verify_enable,
            'netconf_port': self.netconf_port,
            'cli_port': self.cli_port,
            'prefer_netconf': self.prefer_netconf
        }


@dataclass
class SoftwareStatus:
    """Status of software operation"""
    success: bool = False
    method_used: SoftwareMethod = SoftwareMethod.NETCONF
    operation: str = ""
    message: str = ""
    raw_response: str = ""
    error: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'success': self.success,
            'method_used': self.method_used.value,
            'operation': self.operation,
            'message': self.message,
            'error': self.error,
            'raw_response': self.raw_response  # Include console output for debugging
        }


class SoftwareManager:
    """
    Manages software download, activation, and commit operations.
    
    Supports two methods:
    1. NETCONF (port 832) - Primary, always available on shelf-ne (SSH + netconf subsystem)
    2. CLI Macros (port 940) - Fallback if port is open (SSH + interactive shell)
    
    Workflow:
    1. Check which ports are available
    2. Establish SSH connection
    3. For NETCONF: invoke netconf subsystem and exchange hello
    4. For CLI: open interactive shell
    5. Download software
    6. Activate software
    7. Commit software
    """
    
    def __init__(self, config: SoftwareConfig):
        self.config = config
        self.netconf_channel: Optional[paramiko.Channel] = None
        self.netconf_ssh: Optional[paramiko.SSHClient] = None
        self.cli_ssh: Optional[paramiko.SSHClient] = None
        self.cli_channel: Optional[paramiko.Channel] = None
        self._method: Optional[SoftwareMethod] = None
        self._message_id = 0
        self._server_capabilities: List[str] = []
        self._connection_verified = False
        
    def _get_next_message_id(self) -> str:
        """Get next NETCONF message ID"""
        self._message_id += 1
        return str(self._message_id)
    
    def _check_port(self, port: int, timeout: int = 5) -> bool:
        """Check if a port is open on the device"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((self.config.device_ip, port))
            sock.close()
            return result == 0
        except Exception as e:
            logger.debug(f"Port check failed for {port}: {e}")
            return False
    
    def determine_method(self) -> Tuple[bool, SoftwareMethod]:
        """
        Determine which method to use for software operations.
        
        Returns:
            Tuple of (success, method)
        """
        netconf_available = self._check_port(self.config.netconf_port)
        cli_available = self._check_port(self.config.cli_port)
        
        logger.info(f"Port availability - NETCONF ({self.config.netconf_port}): {netconf_available}, CLI ({self.config.cli_port}): {cli_available}")
        
        if self.config.prefer_netconf and netconf_available:
            self._method = SoftwareMethod.NETCONF
            return True, SoftwareMethod.NETCONF
        elif cli_available:
            self._method = SoftwareMethod.CLI_MACRO
            return True, SoftwareMethod.CLI_MACRO
        elif netconf_available:
            self._method = SoftwareMethod.NETCONF
            return True, SoftwareMethod.NETCONF
        else:
            return False, SoftwareMethod.NETCONF
    
    # ========================================================================
    # NETCONF Methods (Port 832 - shelf-ne via SSH + netconf subsystem)
    # ========================================================================
    
    def _connect_netconf(self) -> Tuple[bool, str]:
        """
        Connect to NETCONF port via SSH and invoke netconf subsystem.
        
        Returns:
            Tuple of (success, message with details)
        """
        connection_log = []
        
        try:
            # Step 1: Create SSH client
            connection_log.append(f"Connecting to {self.config.device_ip}:{self.config.netconf_port}")
            self.netconf_ssh = paramiko.SSHClient()
            self.netconf_ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Step 2: SSH connect with credentials
            connection_log.append(f"SSH connect as '{self.config.netconf_username}'...")
            self.netconf_ssh.connect(
                hostname=self.config.device_ip,
                port=self.config.netconf_port,
                username=self.config.netconf_username,
                password=self.config.netconf_password,
                timeout=30,
                look_for_keys=False,
                allow_agent=False
            )
            connection_log.append("SSH connection established")
            
            # Step 3: Open transport and invoke netconf subsystem
            transport = self.netconf_ssh.get_transport()
            if not transport or not transport.is_active():
                return False, "SSH transport not active\n" + "\n".join(connection_log)
            
            connection_log.append("Opening NETCONF subsystem channel...")
            self.netconf_channel = transport.open_session()
            self.netconf_channel.invoke_subsystem('netconf')
            self.netconf_channel.settimeout(60)
            connection_log.append("NETCONF subsystem invoked")
            
            logger.info(f"Connected to NETCONF port {self.config.netconf_port}")
            return True, "\n".join(connection_log)
            
        except paramiko.AuthenticationException as e:
            connection_log.append(f"Authentication failed: {e}")
            logger.error(f"NETCONF SSH auth failed: {e}")
            return False, "\n".join(connection_log)
        except paramiko.SSHException as e:
            connection_log.append(f"SSH error: {e}")
            logger.error(f"NETCONF SSH error: {e}")
            return False, "\n".join(connection_log)
        except Exception as e:
            connection_log.append(f"Connection error: {e}")
            logger.error(f"NETCONF connection failed: {e}")
            return False, "\n".join(connection_log)
    
    def _send_netconf_hello(self) -> Tuple[bool, str]:
        """
        Send NETCONF hello and receive server hello.
        Verifies the session is properly established.
        
        Returns:
            Tuple of (success, details including server capabilities)
        """
        if not self.netconf_channel:
            return False, "NETCONF channel not open"
        
        exchange_log = []
        
        try:
            # Step 1: Receive server hello
            exchange_log.append("Waiting for server hello...")
            server_hello = self._receive_netconf_response(timeout=30)
            
            if not server_hello:
                exchange_log.append("ERROR: No response from server (empty)")
                return False, "\n".join(exchange_log)
            
            exchange_log.append(f"Received {len(server_hello)} bytes from server")
            
            # Validate server hello
            if "<hello" not in server_hello.lower():
                exchange_log.append(f"ERROR: Invalid server response (no <hello> tag)")
                exchange_log.append(f"Response preview: {server_hello[:500]}")
                return False, "\n".join(exchange_log)
            
            # Extract capabilities
            capabilities = re.findall(r'<capability>([^<]+)</capability>', server_hello)
            self._server_capabilities = capabilities
            exchange_log.append(f"Server capabilities: {len(capabilities)} found")
            for cap in capabilities[:5]:
                exchange_log.append(f"  - {cap[:60]}...")
            if len(capabilities) > 5:
                exchange_log.append(f"  ... and {len(capabilities) - 5} more")
            
            # Step 2: Send our hello
            exchange_log.append("Sending client hello...")
            self.netconf_channel.sendall(NETCONF_HELLO.encode('utf-8'))
            exchange_log.append("Client hello sent")
            
            # Mark connection as verified
            self._connection_verified = True
            exchange_log.append("NETCONF session VERIFIED and ready")
            
            logger.info("NETCONF hello exchange complete")
            return True, "\n".join(exchange_log)
            
        except Exception as e:
            exchange_log.append(f"Hello exchange error: {e}")
            logger.error(f"NETCONF hello failed: {e}")
            return False, "\n".join(exchange_log)
    
    def _receive_netconf_response(self, timeout: int = 300) -> str:
        """
        Receive NETCONF response until ]]>]]> delimiter.
        
        Args:
            timeout: Timeout in seconds (default 5 min for downloads)
        """
        if not self.netconf_channel:
            return ""
        
        self.netconf_channel.settimeout(timeout)
        response = ""
        delimiter = "]]>]]>"
        
        try:
            while delimiter not in response:
                if self.netconf_channel.recv_ready():
                    chunk = self.netconf_channel.recv(4096)
                    if not chunk:
                        break
                    response += chunk.decode('utf-8', errors='ignore')
                else:
                    # Check if channel is still active
                    if self.netconf_channel.closed:
                        logger.warning("NETCONF channel closed unexpectedly")
                        break
                    time.sleep(0.1)
                
                # Safety check for very large responses
                if len(response) > 1024 * 1024:  # 1MB limit
                    logger.warning("Response too large, truncating")
                    break
                    
        except socket.timeout:
            logger.warning(f"NETCONF response timeout after {timeout}s")
        except Exception as e:
            logger.error(f"NETCONF receive error: {e}")
        
        return response
    
    def _send_netconf_rpc(self, rpc: str, timeout: int = 300) -> Tuple[bool, str]:
        """
        Send NETCONF RPC and receive response.
        
        Note: Connection must be verified before sending RPC!
        """
        if not self.netconf_channel:
            return False, "NETCONF channel not open"
        
        if not self._connection_verified:
            return False, "NETCONF session not verified - hello exchange may have failed"
        
        try:
            logger.debug(f"Sending RPC: {rpc[:200]}...")
            self.netconf_channel.sendall(rpc.encode('utf-8'))
            
            response = self._receive_netconf_response(timeout)
            logger.debug(f"Received response: {response[:500]}...")
            
            # Check for errors in response
            if "<rpc-error" in response or "<error" in response.lower():
                error_match = re.search(r'<error-message[^>]*>([^<]+)</error-message>', response)
                error_msg = error_match.group(1) if error_match else "Unknown RPC error"
                return False, error_msg
            
            if "<ok/>" in response or "<rpc-reply" in response:
                return True, response
            
            return True, response
            
        except Exception as e:
            logger.error(f"NETCONF RPC failed: {e}")
            return False, str(e)
    
    def _download_via_netconf(self) -> SoftwareStatus:
        """Download software via NETCONF RPC"""
        status = SoftwareStatus(operation="download", method_used=SoftwareMethod.NETCONF)
        
        rpc = NETCONF_DOWNLOAD_RPC.format(
            message_id=self._get_next_message_id(),
            url=self.config.build_url,
            sw_name=self.config.sw_name,
            verify_enable=str(self.config.verify_enable).lower()
        )
        
        logger.info(f"Downloading software: {self.config.sw_name} from {self.config.build_url}")
        logger.debug(f"Download RPC:\n{rpc}")
        
        success, response = self._send_netconf_rpc(rpc, timeout=1800)  # 30 min timeout
        
        # Include both sent RPC and response for debugging
        status.raw_response = f"=== REQUEST ===\n{rpc}\n\n=== RESPONSE ===\n{response if response else '(empty response)'}"
        status.success = success
        status.message = "Download initiated" if success else (response if response else "No response from device")
        status.error = "" if success else (response if response else "Connection lost or timeout")
        
        return status
    
    def _activate_via_netconf(self) -> SoftwareStatus:
        """Activate software via NETCONF RPC"""
        status = SoftwareStatus(operation="activate", method_used=SoftwareMethod.NETCONF)
        
        rpc = NETCONF_ACTIVATE_RPC.format(
            message_id=self._get_next_message_id(),
            sw_name=self.config.sw_name,
            default_datastore=str(self.config.default_datastore).lower()
        )
        
        logger.info(f"Activating software: {self.config.sw_name} (default_datastore={self.config.default_datastore})")
        logger.debug(f"Activate RPC:\n{rpc}")
        
        success, response = self._send_netconf_rpc(rpc, timeout=600)  # 10 min timeout
        
        status.raw_response = f"=== REQUEST ===\n{rpc}\n\n=== RESPONSE ===\n{response if response else '(empty response)'}"
        status.success = success
        status.message = "Activation initiated" if success else (response if response else "No response from device")
        status.error = "" if success else (response if response else "Connection lost or timeout")
        
        return status
    
    def _commit_via_netconf(self) -> SoftwareStatus:
        """Commit software via NETCONF RPC"""
        status = SoftwareStatus(operation="commit", method_used=SoftwareMethod.NETCONF)
        
        rpc = NETCONF_COMMIT_RPC.format(
            message_id=self._get_next_message_id(),
            sw_name=self.config.sw_name
        )
        
        logger.info(f"Committing software: {self.config.sw_name}")
        logger.debug(f"Commit RPC:\n{rpc}")
        
        success, response = self._send_netconf_rpc(rpc, timeout=300)  # 5 min timeout
        
        status.raw_response = f"=== REQUEST ===\n{rpc}\n\n=== RESPONSE ===\n{response if response else '(empty response)'}"
        status.success = success
        status.message = "Commit successful" if success else (response if response else "No response from device")
        status.error = "" if success else (response if response else "Connection lost or timeout")
        
        return status
    
    # ========================================================================
    # Software Status Polling Methods
    # ========================================================================
    
    def _get_software_details_netconf(self) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Get software details via NETCONF to check download status.
        
        Returns:
            Tuple of (success, raw_response, parsed_details)
        """
        rpc = NETCONF_GET_SOFTWARE_DETAILS_RPC.format(
            message_id=self._get_next_message_id(),
            sw_name=self.config.sw_name
        )
        
        logger.debug(f"Getting software details for: {self.config.sw_name}")
        
        success, response = self._send_netconf_rpc(rpc, timeout=60)
        
        if not success:
            return False, response, {}
        
        # Parse response to extract download status
        details = self._parse_software_details(response)
        return True, response, details
    
    def _parse_software_details(self, xml_response: str) -> Dict[str, Any]:
        """Parse software details from NETCONF response"""
        details = {
            'download_status': 'unknown',
            'download_progress': 0,
            'is_available': False,
            'error': None
        }
        
        try:
            # Check for common status indicators in the response
            response_lower = xml_response.lower()
            
            # Check if software revision exists and is available
            if '<revision>' in xml_response and '</revision>' in xml_response:
                details['is_available'] = True
                details['download_status'] = 'completed'
                details['download_progress'] = 100
            
            # Check for download-in-progress indicators
            if 'download-status' in response_lower:
                if 'in-progress' in response_lower or 'downloading' in response_lower:
                    details['download_status'] = 'in-progress'
                    details['is_available'] = False
                elif 'completed' in response_lower or 'success' in response_lower:
                    details['download_status'] = 'completed'
                    details['is_available'] = True
                    details['download_progress'] = 100
                elif 'failed' in response_lower or 'error' in response_lower:
                    details['download_status'] = 'failed'
                    details['error'] = 'Download failed'
            
            # Try to extract progress percentage if available
            import re
            progress_match = re.search(r'progress["\s>:]+(\d+)', response_lower)
            if progress_match:
                details['download_progress'] = int(progress_match.group(1))
                
        except Exception as e:
            logger.warning(f"Failed to parse software details: {e}")
            details['error'] = str(e)
        
        return details
    
    def _poll_download_completion(self, progress_callback=None) -> Tuple[bool, str]:
        """
        Poll for software download completion.
        
        Returns:
            Tuple of (success, message)
        """
        start_time = time.time()
        poll_count = 0
        
        logger.info(f"Polling for download completion (timeout: {DOWNLOAD_POLL_TIMEOUT}s, interval: {DOWNLOAD_POLL_INTERVAL}s)")
        
        while (time.time() - start_time) < DOWNLOAD_POLL_TIMEOUT:
            poll_count += 1
            elapsed = int(time.time() - start_time)
            
            if progress_callback:
                # Progress from 20% to 50% during download polling
                progress = min(20 + (elapsed / DOWNLOAD_POLL_TIMEOUT * 30), 50)
                progress_callback(int(progress), f"Waiting for download... ({elapsed}s elapsed, poll #{poll_count})")
            
            # Check download status based on current method
            if self._method == SoftwareMethod.NETCONF:
                success, response, details = self._get_software_details_netconf()
            else:
                success, response, details = self._get_software_details_cli()
            
            if not success:
                logger.warning(f"Poll #{poll_count}: Failed to get software details: {response}")
                # Connection might have dropped, wait and retry
                time.sleep(DOWNLOAD_POLL_INTERVAL)
                continue
            
            logger.info(f"Poll #{poll_count}: Download status = {details.get('download_status', 'unknown')}")
            
            if details.get('download_status') == 'completed' or details.get('is_available'):
                logger.info(f"Download completed after {elapsed}s ({poll_count} polls)")
                return True, f"Download completed after {elapsed}s"
            
            if details.get('download_status') == 'failed':
                error = details.get('error', 'Unknown error')
                logger.error(f"Download failed: {error}")
                return False, f"Download failed: {error}"
            
            # Still in progress, wait before next poll
            time.sleep(DOWNLOAD_POLL_INTERVAL)
        
        # Timeout
        logger.error(f"Download polling timed out after {DOWNLOAD_POLL_TIMEOUT}s")
        return False, f"Download polling timed out after {DOWNLOAD_POLL_TIMEOUT}s"
    
    def _poll_device_reachability(self, progress_callback=None) -> Tuple[bool, str]:
        """
        Poll for device reachability after activation (device reboots).
        
        Returns:
            Tuple of (success, message)
        """
        logger.info(f"Waiting {REBOOT_INITIAL_WAIT}s for device to start rebooting...")
        
        if progress_callback:
            progress_callback(60, f"Activation sent. Waiting {REBOOT_INITIAL_WAIT}s for device to start rebooting...")
        
        # Initial wait - give device time to start the reboot process
        time.sleep(REBOOT_INITIAL_WAIT)
        
        start_time = time.time()
        poll_count = 0
        
        logger.info(f"Polling for device reachability (timeout: {REBOOT_POLL_TIMEOUT}s, interval: {REBOOT_POLL_INTERVAL}s)")
        
        while (time.time() - start_time) < REBOOT_POLL_TIMEOUT:
            poll_count += 1
            elapsed = int(time.time() - start_time)
            
            if progress_callback:
                # Progress from 65% to 85% during reboot polling
                progress = min(65 + (elapsed / REBOOT_POLL_TIMEOUT * 20), 85)
                progress_callback(int(progress), f"Waiting for device to come back... ({elapsed}s elapsed, poll #{poll_count})")
            
            # Check if port is reachable
            port_to_check = self.config.netconf_port if self._method == SoftwareMethod.NETCONF else self.config.cli_port
            
            if self._check_port(port_to_check, timeout=5):
                logger.info(f"Device port {port_to_check} is reachable after {elapsed}s ({poll_count} polls)")
                
                # Brief additional wait for services to stabilize
                time.sleep(10)
                
                return True, f"Device reachable after {REBOOT_INITIAL_WAIT + elapsed}s"
            
            logger.debug(f"Poll #{poll_count}: Device not yet reachable on port {port_to_check}")
            time.sleep(REBOOT_POLL_INTERVAL)
        
        # Timeout
        logger.error(f"Device reachability polling timed out after {REBOOT_POLL_TIMEOUT}s")
        return False, f"Device did not come back after {REBOOT_INITIAL_WAIT + REBOOT_POLL_TIMEOUT}s"
    
    def _reconnect(self) -> Tuple[bool, str]:
        """
        Reconnect to device after reboot.
        
        Returns:
            Tuple of (success, message)
        """
        logger.info("Reconnecting to device after reboot...")
        
        # Close any existing connections
        self.disconnect()
        
        # Re-establish connection based on method
        if self._method == SoftwareMethod.NETCONF:
            success, msg = self._connect_netconf()
            if success:
                return True, "Reconnected via NETCONF"
            else:
                return False, f"Failed to reconnect via NETCONF: {msg}"
        else:
            success, msg = self._connect_cli()
            if success:
                return True, "Reconnected via CLI"
            else:
                return False, f"Failed to reconnect via CLI: {msg}"
    
    # ========================================================================
    # CLI/Macros Methods (Port 940 - shelf-ne CLI via SSH)
    # ========================================================================
    
    def _connect_cli(self, handle_password_change: bool = True) -> Tuple[bool, str]:
        """
        Connect to CLI port via SSH and verify connection.
        
        After a device reboot, the CLI may prompt for password change.
        This method handles that scenario by:
        1. Connecting via SSH
        2. Detecting password change prompts
        3. Completing the password change using cli_password2
        
        Args:
            handle_password_change: Whether to handle password change prompts
        
        Returns:
            Tuple of (success, connection log)
        """
        connection_log = []
        
        try:
            # Step 1: Create SSH client
            connection_log.append(f"Connecting to {self.config.device_ip}:{self.config.cli_port}")
            self.cli_ssh = paramiko.SSHClient()
            self.cli_ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Step 2: SSH connect with credentials
            connection_log.append(f"SSH connect as '{self.config.cli_username}'...")
            self.cli_ssh.connect(
                hostname=self.config.device_ip,
                port=self.config.cli_port,
                username=self.config.cli_username,
                password=self.config.cli_password,
                timeout=30,
                look_for_keys=False,
                allow_agent=False
            )
            connection_log.append("SSH connection established")
            
            # Step 3: Check for password change prompt using interactive shell
            if handle_password_change:
                connection_log.append("Checking for password change prompt...")
                pw_changed, pw_msg = self._handle_password_change_prompt()
                connection_log.append(pw_msg)
                
                if pw_changed:
                    # Password was changed, update config for future connections
                    if self.config.cli_password2:
                        self.config.cli_password = self.config.cli_password2
                        connection_log.append("Updated stored password to cli_password2")
            
            # Step 4: Verify connection by running a simple command
            connection_log.append("Verifying connection...")
            stdin, stdout, stderr = self.cli_ssh.exec_command("echo 'IGNITE_CONNECTION_TEST'", timeout=10)
            test_output = stdout.read().decode('utf-8', errors='ignore')
            
            if 'IGNITE_CONNECTION_TEST' in test_output:
                connection_log.append("Connection VERIFIED - ready to execute macros")
            else:
                connection_log.append(f"Connection test output: {test_output[:100]}")
                connection_log.append("Connection established (test didn't echo but channel is open)")
            
            logger.info(f"Connected to CLI port {self.config.cli_port}")
            return True, "\n".join(connection_log)
            
        except paramiko.AuthenticationException as e:
            connection_log.append(f"Authentication failed: {e}")
            logger.error(f"CLI SSH auth failed: {e}")
            
            # If auth fails, try with cli_password2 if available
            if self.config.cli_password2 and self.config.cli_password != self.config.cli_password2:
                connection_log.append("Retrying with cli_password2...")
                try:
                    self.cli_ssh.connect(
                        hostname=self.config.device_ip,
                        port=self.config.cli_port,
                        username=self.config.cli_username,
                        password=self.config.cli_password2,
                        timeout=30,
                        look_for_keys=False,
                        allow_agent=False
                    )
                    connection_log.append("SSH connection established with cli_password2")
                    self.config.cli_password = self.config.cli_password2
                    logger.info(f"Connected to CLI port {self.config.cli_port} with cli_password2")
                    return True, "\n".join(connection_log)
                except Exception as e2:
                    connection_log.append(f"cli_password2 also failed: {e2}")
                    
            return False, "\n".join(connection_log)
        except paramiko.SSHException as e:
            connection_log.append(f"SSH error: {e}")
            logger.error(f"CLI SSH error: {e}")
            return False, "\n".join(connection_log)
        except Exception as e:
            connection_log.append(f"Connection error: {e}")
            logger.error(f"CLI connection failed: {e}")
            return False, "\n".join(connection_log)
    
    def _handle_password_change_prompt(self) -> Tuple[bool, str]:
        """
        Handle CLI password change prompt after device reboot.
        
        After reboot, device may prompt:
        - "Old password:" or similar
        - "New password:"
        - "Confirm new password:"
        
        Returns:
            Tuple of (password_was_changed, message)
        """
        if not self.cli_ssh:
            return False, "No SSH connection"
        
        try:
            # Open interactive shell
            shell = self.cli_ssh.invoke_shell()
            shell.settimeout(10)
            
            # Wait a moment and read initial output
            import time
            time.sleep(1)
            
            output = ""
            while shell.recv_ready():
                output += shell.recv(4096).decode('utf-8', errors='ignore')
            
            # Check for password change prompts
            lower_output = output.lower()
            password_prompts = ['old password', 'current password', 'enter password', 
                               'change password', 'new password', 'confirm password']
            
            needs_password_change = any(prompt in lower_output for prompt in password_prompts)
            
            if not needs_password_change:
                shell.close()
                return False, "No password change required"
            
            logger.info("Password change prompt detected, handling...")
            
            # If no cli_password2 configured, we can't complete the change
            if not self.config.cli_password2:
                shell.close()
                return False, "Password change required but cli_password2 not configured"
            
            # Handle the password change sequence
            # Step 1: If asked for old/current password, send it
            if 'old password' in lower_output or 'current password' in lower_output:
                shell.send(self.config.cli_password + '\n')
                time.sleep(0.5)
                while shell.recv_ready():
                    output = shell.recv(4096).decode('utf-8', errors='ignore')
                    lower_output = output.lower()
            
            # Step 2: Send new password (twice - for new and confirm)
            for _ in range(2):
                time.sleep(0.5)
                while shell.recv_ready():
                    output = shell.recv(4096).decode('utf-8', errors='ignore')
                
                if 'new password' in output.lower() or 'confirm' in output.lower():
                    shell.send(self.config.cli_password2 + '\n')
            
            # Wait for completion
            time.sleep(1)
            final_output = ""
            while shell.recv_ready():
                final_output += shell.recv(4096).decode('utf-8', errors='ignore')
            
            shell.close()
            
            # Check for success indicators
            if 'success' in final_output.lower() or 'changed' in final_output.lower():
                logger.info("Password changed successfully")
                return True, "Password changed successfully"
            elif 'error' in final_output.lower() or 'failed' in final_output.lower():
                return False, f"Password change may have failed: {final_output[:100]}"
            else:
                # Assume success if we got through without errors
                return True, "Password change sequence completed"
                
        except Exception as e:
            logger.warning(f"Error handling password change: {e}")
            return False, f"Password change handling error: {e}"
    
    def _execute_cli_macro(self, macro: str, timeout: int = 1800) -> Tuple[bool, str]:
        """Execute a CLI macro command"""
        if not self.cli_ssh:
            return False, "CLI SSH not connected"
        
        try:
            logger.debug(f"Executing macro: {macro}")
            stdin, stdout, stderr = self.cli_ssh.exec_command(macro, timeout=timeout)
            
            output = stdout.read().decode('utf-8', errors='ignore')
            error = stderr.read().decode('utf-8', errors='ignore')
            
            if error and "error" in error.lower():
                return False, f"STDOUT:\n{output}\n\nSTDERR:\n{error}"
            
            return True, output if output else "(no output)"
            
        except Exception as e:
            logger.error(f"CLI macro execution failed: {e}")
            return False, str(e)
    
    def _download_via_cli(self) -> SoftwareStatus:
        """Download software via CLI macro"""
        status = SoftwareStatus(operation="download", method_used=SoftwareMethod.CLI_MACRO)
        
        macro = CLI_DOWNLOAD_MACRO.format(
            sw_name=self.config.sw_name,
            url=self.config.build_url,
            verify_enable=str(self.config.verify_enable).lower()
        )
        
        logger.info(f"Downloading software via CLI: {self.config.sw_name}")
        logger.debug(f"CLI macro: {macro}")
        
        success, response = self._execute_cli_macro(macro, timeout=1800)
        
        status.raw_response = f"=== COMMAND ===\n{macro}\n\n=== OUTPUT ===\n{response if response else '(empty output)'}"
        status.success = success
        status.message = "Download initiated" if success else (response if response else "No output")
        status.error = "" if success else (response if response else "Command failed")
        
        return status
    
    def _get_software_details_cli(self) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Get software details via CLI macro to check download status.
        
        Returns:
            Tuple of (success, raw_response, parsed_details)
        """
        macro = CLI_GET_SOFTWARE_DETAILS_MACRO.format(
            sw_name=self.config.sw_name
        )
        
        logger.debug(f"Getting software details via CLI: {self.config.sw_name}")
        
        success, response = self._execute_cli_macro(macro, timeout=60)
        
        if not success:
            return False, response, {}
        
        # Parse response to extract download status
        details = self._parse_software_details_cli(response)
        return True, response, details
    
    def _parse_software_details_cli(self, cli_output: str) -> Dict[str, Any]:
        """Parse software details from CLI macro output"""
        details = {
            'download_status': 'unknown',
            'download_progress': 0,
            'is_available': False,
            'error': None
        }
        
        try:
            output_lower = cli_output.lower()
            
            # Check for success indicators
            if 'success' in output_lower or 'available' in output_lower:
                details['download_status'] = 'completed'
                details['is_available'] = True
                details['download_progress'] = 100
            
            # Check for in-progress indicators
            elif 'progress' in output_lower or 'downloading' in output_lower or 'in-progress' in output_lower:
                details['download_status'] = 'in-progress'
                
                # Try to extract progress percentage
                import re
                progress_match = re.search(r'(\d+)\s*%', output_lower)
                if progress_match:
                    details['download_progress'] = int(progress_match.group(1))
            
            # Check for failure indicators
            elif 'error' in output_lower or 'failed' in output_lower:
                details['download_status'] = 'failed'
                details['error'] = 'Download failed'
            
            # If we got output and no error, check if revision info is present
            elif cli_output.strip() and 'revision' in output_lower:
                details['download_status'] = 'completed'
                details['is_available'] = True
                details['download_progress'] = 100
                
        except Exception as e:
            logger.warning(f"Failed to parse CLI software details: {e}")
            details['error'] = str(e)
        
        return details
    
    def _activate_via_cli(self) -> SoftwareStatus:
        """Activate software via CLI macro"""
        status = SoftwareStatus(operation="activate", method_used=SoftwareMethod.CLI_MACRO)
        
        macro = CLI_ACTIVATE_MACRO.format(
            sw_name=self.config.sw_name,
            default_datastore=str(self.config.default_datastore).lower()
        )
        
        logger.info(f"Activating software via CLI: {self.config.sw_name}")
        logger.debug(f"CLI macro: {macro}")
        
        success, response = self._execute_cli_macro(macro, timeout=600)
        
        status.raw_response = f"=== COMMAND ===\n{macro}\n\n=== OUTPUT ===\n{response if response else '(empty output)'}"
        status.success = success
        status.message = "Activation initiated" if success else (response if response else "No output")
        status.error = "" if success else (response if response else "Command failed")
        
        return status
    
    def _commit_via_cli(self) -> SoftwareStatus:
        """Commit software via CLI macro"""
        status = SoftwareStatus(operation="commit", method_used=SoftwareMethod.CLI_MACRO)
        
        macro = CLI_COMMIT_MACRO.format(
            sw_name=self.config.sw_name
        )
        
        logger.info(f"Committing software via CLI: {self.config.sw_name}")
        logger.debug(f"CLI macro: {macro}")
        
        success, response = self._execute_cli_macro(macro, timeout=300)
        
        status.raw_response = f"=== COMMAND ===\n{macro}\n\n=== OUTPUT ===\n{response if response else '(empty output)'}"
        status.success = success
        status.message = "Commit successful" if success else (response if response else "No output")
        status.error = "" if success else (response if response else "Command failed")
        
        return status
    
    # ========================================================================
    # Public Interface
    # ========================================================================
    
    def disconnect(self):
        """Disconnect from device - close all connections"""
        # Close NETCONF channel
        if self.netconf_channel:
            try:
                self.netconf_channel.close()
            except:
                pass
            self.netconf_channel = None
        
        # Close NETCONF SSH
        if self.netconf_ssh:
            try:
                self.netconf_ssh.close()
            except:
                pass
            self.netconf_ssh = None
        
        # Close CLI channel
        if self.cli_channel:
            try:
                self.cli_channel.close()
            except:
                pass
            self.cli_channel = None
        
        # Close CLI SSH
        if self.cli_ssh:
            try:
                self.cli_ssh.close()
            except:
                pass
            self.cli_ssh = None
        
        self._connection_verified = False
    
    def download_software(self, progress_callback=None) -> SoftwareStatus:
        """
        Download software to device.
        
        Tries NETCONF first (port 832), falls back to CLI (port 940).
        """
        available, method = self.determine_method()
        
        if not available:
            return SoftwareStatus(
                success=False,
                operation="download",
                error=f"No available ports (NETCONF:{self.config.netconf_port}, CLI:{self.config.cli_port})",
                raw_response="Port check failed - neither NETCONF nor CLI ports are accessible"
            )
        
        if progress_callback:
            progress_callback(5, f"Using {method.value} method for download")
        
        if method == SoftwareMethod.NETCONF:
            # Connect and send hello
            success, connect_msg = self._connect_netconf()
            if not success:
                return SoftwareStatus(
                    success=False, 
                    operation="download", 
                    error="NETCONF connection failed",
                    raw_response=f"=== CONNECTION LOG ===\n{connect_msg}",
                    method_used=SoftwareMethod.NETCONF
                )
            
            success, hello_msg = self._send_netconf_hello()
            if not success:
                return SoftwareStatus(
                    success=False, 
                    operation="download", 
                    error="NETCONF hello exchange failed",
                    raw_response=f"=== CONNECTION LOG ===\n{connect_msg}\n\n=== HELLO EXCHANGE ===\n{hello_msg}",
                    method_used=SoftwareMethod.NETCONF
                )
            
            if progress_callback:
                progress_callback(10, "NETCONF session verified, starting download...")
            
            # Store connection info for the result
            status = self._download_via_netconf()
            status.raw_response = f"=== CONNECTION LOG ===\n{connect_msg}\n\n=== HELLO EXCHANGE ===\n{hello_msg}\n\n{status.raw_response}"
            return status
        else:
            success, connect_msg = self._connect_cli()
            if not success:
                return SoftwareStatus(
                    success=False, 
                    operation="download", 
                    error="CLI connection failed",
                    raw_response=f"=== CONNECTION LOG ===\n{connect_msg}",
                    method_used=SoftwareMethod.CLI_MACRO
                )
            
            if progress_callback:
                progress_callback(10, "CLI connected, starting download...")
            
            status = self._download_via_cli()
            status.raw_response = f"=== CONNECTION LOG ===\n{connect_msg}\n\n{status.raw_response}"
            return status
    
    def activate_software(self) -> SoftwareStatus:
        """Activate downloaded software"""
        if not self._method:
            available, method = self.determine_method()
            if not available:
                return SoftwareStatus(success=False, operation="activate", error="No available ports")
        
        if self._method == SoftwareMethod.NETCONF:
            # Always reconnect before each NETCONF operation
            # NETCONF sessions may timeout between operations (especially after long downloads)
            self.disconnect()
            success, msg = self._connect_netconf()
            if not success:
                return SoftwareStatus(success=False, operation="activate", error=f"NETCONF reconnect failed: {msg}")
            success, msg = self._send_netconf_hello()
            if not success:
                return SoftwareStatus(success=False, operation="activate", error=f"NETCONF hello failed: {msg}")
            
            return self._activate_via_netconf()
        else:
            if not self.ssh_client:
                success, msg = self._connect_cli()
                if not success:
                    return SoftwareStatus(success=False, operation="activate", error=msg)
            
            return self._activate_via_cli()
    
    def commit_software(self) -> SoftwareStatus:
        """Commit activated software"""
        if not self._method:
            available, method = self.determine_method()
            if not available:
                return SoftwareStatus(success=False, operation="commit", error="No available ports")
        
        if self._method == SoftwareMethod.NETCONF:
            # Always reconnect before each NETCONF operation
            # NETCONF sessions may timeout between operations
            self.disconnect()
            success, msg = self._connect_netconf()
            if not success:
                return SoftwareStatus(success=False, operation="commit", error=f"NETCONF reconnect failed: {msg}")
            success, msg = self._send_netconf_hello()
            if not success:
                return SoftwareStatus(success=False, operation="commit", error=f"NETCONF hello failed: {msg}")
            
            return self._commit_via_netconf()
        else:
            if not self.ssh_client:
                success, msg = self._connect_cli()
                if not success:
                    return SoftwareStatus(success=False, operation="commit", error=msg)
            
            return self._commit_via_cli()
    
    def run_full_workflow(self, progress_callback=None) -> Dict[str, Any]:
        """
        Run complete software workflow: Download → Poll for completion → Activate → Wait for reboot → Reconnect → Commit.
        
        Workflow:
        1. Initiate download (returns quickly)
        2. Poll for download completion (can take several minutes)
        3. Activate software (triggers device reboot)
        4. Poll for device reachability (device reboots, can take several minutes)
        5. Reconnect to device
        6. Commit software
        
        Returns result dict with all step statuses.
        """
        result = {
            'success': False,
            'method_used': None,
            'steps': [],
            'error': None,
            'config': self.config.to_dict()
        }
        
        def add_step(step_name: str, success: bool, message: str, details: str = ""):
            result['steps'].append({
                'operation': step_name,
                'success': success,
                'message': message,
                'raw_response': details
            })
        
        def add_status_step(status: SoftwareStatus):
            result['steps'].append(status.to_dict())
            result['method_used'] = status.method_used.value
        
        try:
            # ================================================================
            # Step 1: Initiate Download
            # ================================================================
            if progress_callback:
                progress_callback(5, "Starting software download...")
            
            download_status = self.download_software(progress_callback)
            add_status_step(download_status)
            
            if not download_status.success:
                result['error'] = f"Download initiation failed: {download_status.error}"
                return result
            
            logger.info("Download initiated successfully, starting download completion polling...")
            
            # ================================================================
            # Step 2: Poll for Download Completion
            # ================================================================
            if progress_callback:
                progress_callback(15, "Download initiated, polling for completion...")
            
            poll_success, poll_message = self._poll_download_completion(progress_callback)
            add_step("download_poll", poll_success, poll_message)
            
            if not poll_success:
                result['error'] = f"Download completion polling failed: {poll_message}"
                return result
            
            logger.info("Download completed, proceeding to activation...")
            
            # ================================================================
            # Step 3: Activate Software (triggers reboot)
            # ================================================================
            if progress_callback:
                progress_callback(55, "Activating software (this will reboot the device)...")
            
            activate_status = self.activate_software()
            add_status_step(activate_status)
            
            if not activate_status.success:
                result['error'] = f"Activation failed: {activate_status.error}"
                return result
            
            logger.info("Activation initiated, device will reboot...")
            
            # ================================================================
            # Step 4: Poll for Device Reachability (after reboot)
            # ================================================================
            reachable_success, reachable_message = self._poll_device_reachability(progress_callback)
            add_step("reachability_poll", reachable_success, reachable_message)
            
            if not reachable_success:
                result['error'] = f"Device did not come back after reboot: {reachable_message}"
                return result
            
            logger.info("Device is reachable, reconnecting...")
            
            # ================================================================
            # Step 5: Reconnect to Device
            # ================================================================
            if progress_callback:
                progress_callback(88, "Reconnecting to device...")
            
            reconnect_success, reconnect_message = self._reconnect()
            add_step("reconnect", reconnect_success, reconnect_message)
            
            if not reconnect_success:
                result['error'] = f"Failed to reconnect: {reconnect_message}"
                return result
            
            logger.info("Reconnected successfully, committing software...")
            
            # ================================================================
            # Step 6: Commit Software
            # ================================================================
            if progress_callback:
                progress_callback(92, "Committing software...")
            
            commit_status = self.commit_software()
            add_status_step(commit_status)
            
            if not commit_status.success:
                result['error'] = f"Commit failed: {commit_status.error}"
                return result
            
            if progress_callback:
                progress_callback(100, "Software workflow complete!")
            
            result['success'] = True
            logger.info("Software workflow completed successfully!")
            
        except Exception as e:
            logger.exception("Software workflow error")
            result['error'] = str(e)
        
        finally:
            self.disconnect()
        
        return result


# ============================================================================
# Convenience Functions for API
# ============================================================================

def download_software(config_dict: Dict[str, Any], progress_callback=None) -> Dict[str, Any]:
    """
    Download software using config dict.
    
    Expected keys:
    - device_ip: str (required)
    - build_url: str (required)
    - sw_name: str (required)
    - default_datastore: bool (default True)
    - verify_enable: bool (default False)
    - prefer_netconf: bool (default True)
    - netconf_username/password/password2: str (for port 832)
    - cli_username/password/password2: str (for port 940)
    """
    config = SoftwareConfig(
        device_ip=config_dict.get('device_ip', ''),
        build_url=config_dict.get('build_url', ''),
        sw_name=config_dict.get('sw_name', ''),
        default_datastore=config_dict.get('default_datastore', True),
        verify_enable=config_dict.get('verify_enable', False),
        netconf_port=config_dict.get('netconf_port', 832),
        cli_port=config_dict.get('cli_port', 940),
        # NETCONF credentials (Port 832 - shelf-ne NETCONF)
        netconf_username=config_dict.get('netconf_username', 'admin'),
        netconf_password=config_dict.get('netconf_password', 'admin'),
        netconf_password2=config_dict.get('netconf_password2', ''),
        # CLI/Macros credentials (Port 940 - shelf-ne CLI: cli_user=macros, techsupport=CLI)
        cli_username=config_dict.get('cli_username', 'cli_user'),
        cli_password=config_dict.get('cli_password', 'cli_user'),
        cli_password2=config_dict.get('cli_password2', ''),
        prefer_netconf=config_dict.get('prefer_netconf', True)
    )
    
    manager = SoftwareManager(config)
    return manager.run_full_workflow(progress_callback)


def check_software_ports(device_ip: str) -> Dict[str, Any]:
    """Check which ports are available for software operations"""
    config = SoftwareConfig(device_ip=device_ip)
    manager = SoftwareManager(config)
    
    netconf_available = manager._check_port(832)
    cli_available = manager._check_port(940)
    
    return {
        'success': True,
        'device_ip': device_ip,
        'ports': {
            'netconf_832': netconf_available,
            'cli_940': cli_available
        },
        'recommended_method': 'netconf' if netconf_available else ('cli' if cli_available else 'none')
    }


# ============================================================================
# ESAM FTP Software Package Downloader
# ============================================================================

# ESAM FTP server base URL
ESAM_FTP_BASE = "https://fn-antwerp.int.net.nokia.com/ftp/ESAM/"

# Known release versions (in chronological order)
KNOWN_RELEASES = [
    "22.12", "23.03", "23.06", "23.09", "23.12",
    "24.3", "24.6", "24.9", "24.12",
    "25.3", "25.6", "25.9", "25.12",
    "26.3", "26.6", "26.9", "26.12"
]

# Device family to package prefix mapping
FAMILY_PACKAGE_PREFIX = {
    "fx": "FX",    # Lightspan-FX-<device>_<version>.tar
    "mf": "MF",    # Lightspan-MF-<device>_<version>.tar
    "sf": "SF",    # Lightspan-SF-<device>_<version>.tar
    "df": "DF"     # Lightspan-DF-<device>_<version>.tar
}

# Device type to package device name mapping (some have special names)
DEVICE_PACKAGE_MAPPING = {
    # FX Family
    "FANT-F": "FANT-F",
    "FANT-G": "FANT-G", 
    "FANT-H": "FANT-H",
    "FANT-M": "FANT-M",
    # MF Family
    "LANT-A": "LANT-A",
    "LBNT-A": "LBNT-A",
    "LMNT-A": "LMNT-A",
    "LMNT-B": "LMNT-B",
    "LMNT-C": "LMNT-C",
    "LMNT-D": "LMNT-D",
    # SF Family
    "SFMB-A": "SFMB-A",
    "SFMB-B": "SFMB-B",
    # DF Family - uses CFXR-F
    "DFMB-C": "CFXR-F"
}


@dataclass
class ESAMPackageInfo:
    """Information about a software package from ESAM"""
    url: str
    filename: str
    device_type: str
    family: str
    version: str
    build_number: str
    is_daily: bool = False
    size_bytes: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'url': self.url,
            'filename': self.filename,
            'device_type': self.device_type,
            'family': self.family,
            'version': self.version,
            'build_number': self.build_number,
            'is_daily': self.is_daily,
            'size_bytes': self.size_bytes
        }


class ESAMPackageDownloader:
    """
    Discovers and downloads software packages from Nokia ESAM FTP server.
    
    Package URL patterns:
    - DAILY builds: /ESAM/DAILY/packageme_<buildnum>/target-board-packages/
    - Release builds: /ESAM/<RELEASE>/...recursively find target-board-packages/
    
    Package naming: Lightspan-<family>-<device_type>_<rel-build>.tar
    Example: Lightspan-DF-CFXR-F_26.6-204.tar
    """
    
    def __init__(self, timeout: int = 30):
        """
        Initialize ESAM package downloader.
        
        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.session = None
        self._init_session()
    
    def _init_session(self):
        """Initialize requests session with retry logic"""
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        
        self.session = requests.Session()
        
        # Configure retries
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Disable SSL verification for internal Nokia servers
        self.session.verify = False
        
        # Suppress SSL warnings
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    def _parse_directory_listing(self, html_content: str) -> List[str]:
        """
        Parse HTML directory listing and extract links.
        
        Args:
            html_content: HTML content from directory listing
            
        Returns:
            List of directory/file names
        """
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_content, 'html.parser')
        links = []
        
        for a in soup.find_all('a', href=True):
            href = a['href']
            # Skip parent directory and sorting links
            if href in ('..', '../', '?C=', '?C=N', '?C=M', '?C=S', '?C=D'):
                continue
            if href.startswith('?'):
                continue
            # Clean up href - remove trailing /
            name = href.rstrip('/')
            links.append(name)
        
        return links
    
    def _list_directory(self, url: str) -> List[str]:
        """
        List contents of a directory on ESAM FTP.
        
        Args:
            url: URL to directory
            
        Returns:
            List of directory/file names
        """
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            return self._parse_directory_listing(response.text)
        except Exception as e:
            logger.debug(f"Failed to list {url}: {e}")
            return []
    
    def _find_target_board_packages_fast(self, version: str) -> List[str]:
        """
        Find target-board-packages using known ESAM folder patterns.
        
        ESAM has three main patterns:
        
        Pattern A (DR builds):
            /{version}/DR{N}/packageme_{vvmm}.{build}/target-board-packages/
            Example: /25.12/DR4/packageme_2512.636/target-board-packages/
        
        Pattern B (ls builds - direct):
            /{version}/ls{ver}/pack_{vvmm}.{build}/packageme_{vvmm}.{build}/target-board-packages/
            Example: /24.03/ls24.3.5.1/pack_2403.130/packageme_2403.130/target-board-packages/
        
        Pattern B2 (ls builds - with Customer subfolder):
            /{version}/ls{ver}/Customer/pack_{vvmm}.{build}/packageme_{vvmm}.{build}/target-board-packages/
            Example: /25.12/ls25.12.0.1/Customer/pack_2512.638/packageme_2512.638/target-board-packages/
        
        Pattern C (direct packageme):
            /{version}/packageme_{vvmm}.{build}/target-board-packages/
            Example: /26.03/packageme_2603.081/target-board-packages/
        
        Args:
            version: User version (e.g., "24.3", "25.12")
            
        Returns:
            List of target-board-packages URLs
        """
        results = []
        
        # Convert version format (24.3 -> 24.03 for URL path)
        esam_version = self._format_release_version(version)
        release_url = f"{ESAM_FTP_BASE}{esam_version}/"
        
        logger.info(f"Searching ESAM release {version} at {release_url}")
        
        # Step 1: List the version folder
        items = self._list_directory(release_url)
        if not items:
            logger.warning(f"No items found in release {version} at {release_url}")
            return results
        
        logger.debug(f"Items in {esam_version}: {items[:10]}...")  # Log first 10 items
        
        # Step 2: Find matching directories by pattern
        dr_dirs = [d for d in items if d.upper().startswith('DR')]
        ls_dirs = [d for d in items if d.lower().startswith('ls')]
        packageme_dirs = [d for d in items if d.lower().startswith('packageme_')]
        
        logger.info(f"Found: {len(dr_dirs)} DR dirs, {len(ls_dirs)} ls dirs, {len(packageme_dirs)} packageme dirs")
        
        # Pattern C: Direct packageme_* at version level
        for pkg_dir in packageme_dirs[:5]:  # Limit to 5
            target_url = f"{release_url}{pkg_dir}/target-board-packages/"
            items_check = self._list_directory(target_url)
            if items_check:
                results.append(target_url)
                logger.info(f"Found Pattern C (direct): {target_url}")
        
        # Pattern A: DR builds - /{version}/DR{N}/packageme_*/target-board-packages/
        for dr_dir in sorted(dr_dirs, reverse=True)[:5]:  # Latest DR versions first
            dr_url = f"{release_url}{dr_dir}/"
            dr_items = self._list_directory(dr_url)
            
            for item in dr_items:
                if item.lower().startswith('packageme_'):
                    target_url = f"{dr_url}{item}/target-board-packages/"
                    items_check = self._list_directory(target_url)
                    if items_check:
                        results.append(target_url)
                        logger.info(f"Found Pattern A (DR): {target_url}")
        
        # Pattern B: ls builds - need to search deeper
        # Structure can be: ls*/pack_*/packageme_*/... OR ls*/Customer/pack_*/packageme_*/...
        for ls_dir in ls_dirs[:5]:  # Process up to 5 ls folders
            ls_url = f"{release_url}{ls_dir}/"
            ls_items = self._list_directory(ls_url)
            
            if not ls_items:
                continue
            
            logger.debug(f"Items in {ls_dir}: {ls_items[:5]}...")
            
            # Look for pack_* directories at this level
            pack_dirs = [d for d in ls_items if d.lower().startswith('pack_')]
            
            # Also look for intermediate directories that might contain pack_*
            # Common ones: Customer, Release, Packages, etc.
            intermediate_dirs = [d for d in ls_items 
                                if d.lower() in ('customer', 'release', 'packages', 'builds', 'main')
                                or (not d.startswith('.') and not '.' in d and d not in pack_dirs)]
            
            # Search pack_* directories at this level
            for pack_dir in pack_dirs[:5]:
                self._search_pack_for_target(f"{ls_url}{pack_dir}/", results)
            
            # Search inside intermediate directories for pack_*
            for intermediate in intermediate_dirs[:3]:
                inter_url = f"{ls_url}{intermediate}/"
                inter_items = self._list_directory(inter_url)
                
                inner_pack_dirs = [d for d in inter_items if d.lower().startswith('pack_')]
                for pack_dir in inner_pack_dirs[:5]:
                    self._search_pack_for_target(f"{inter_url}{pack_dir}/", results)
        
        logger.info(f"Found {len(results)} target-board-packages directories for release {version}")
        return results
    
    def _search_pack_for_target(self, pack_url: str, results: List[str]) -> None:
        """Search inside a pack_* directory for packageme_*/target-board-packages/"""
        pack_items = self._list_directory(pack_url)
        
        for item in pack_items:
            if item.lower().startswith('packageme_'):
                target_url = f"{pack_url}{item}/target-board-packages/"
                items_check = self._list_directory(target_url)
                if items_check:
                    results.append(target_url)
                    logger.info(f"Found Pattern B (ls): {target_url}")
    
    def _find_target_board_packages(self, base_url: str, max_depth: int = 5) -> Optional[str]:
        """
        Find first target-board-packages directory (legacy method).
        
        Args:
            base_url: Starting URL
            max_depth: Maximum recursion depth
            
        Returns:
            URL to target-board-packages or None
        """
        # Extract version from URL for fast path
        # URL format: https://.../ESAM/{version}/
        import re
        match = re.search(r'/ESAM/(\d+\.\d+)/', base_url)
        if match:
            version = match.group(1)
            # Convert back to user format (24.03 -> 24.3)
            parts = version.split('.')
            if len(parts) == 2 and parts[1].startswith('0'):
                version = f"{parts[0]}.{parts[1].lstrip('0') or '0'}"
            results = self._find_target_board_packages_fast(version)
            return results[0] if results else None
        
        # Fallback: simple check at base_url
        items = self._list_directory(base_url)
        if 'target-board-packages' in items:
            return f"{base_url}target-board-packages/"
        return None
    
    def find_daily_packages(self, device_type: str, family: str, 
                            build_number: Optional[str] = None) -> List[ESAMPackageInfo]:
        """
        Find packages from DAILY builds.
        
        Args:
            device_type: Device type (e.g., "DFMB-C", "FANT-F")
            family: Device family (e.g., "df", "fx")
            build_number: Optional specific build number
            
        Returns:
            List of matching packages
        """
        packages = []
        daily_url = f"{ESAM_FTP_BASE}DAILY/"
        
        # Get list of packageme_* directories
        dirs = self._list_directory(daily_url)
        packageme_dirs = [d for d in dirs if d.startswith('packageme_')]
        
        if not packageme_dirs:
            logger.warning("No packageme_* directories found in DAILY")
            return packages
        
        # Sort by build number (descending) to get latest first
        def extract_build_num(dirname: str) -> int:
            try:
                return int(dirname.replace('packageme_', ''))
            except ValueError:
                return 0
        
        packageme_dirs.sort(key=extract_build_num, reverse=True)
        
        # If specific build number requested, filter
        if build_number:
            packageme_dirs = [d for d in packageme_dirs if build_number in d]
        
        # Search in top 5 directories (or specific one)
        for pkg_dir in packageme_dirs[:5 if not build_number else len(packageme_dirs)]:
            pkg_url = f"{daily_url}{pkg_dir}/target-board-packages/"
            
            files = self._list_directory(pkg_url)
            
            # Look for matching package
            package_device = DEVICE_PACKAGE_MAPPING.get(device_type, device_type)
            family_prefix = FAMILY_PACKAGE_PREFIX.get(family.lower(), family.upper())
            
            for f in files:
                # Pattern: Lightspan-<family>-<device>_<version>-<build>.tar
                # Version can be: 26.6, 25.3.1, 25.3.1.1, etc.
                if f.startswith(f'Lightspan-{family_prefix}-{package_device}_') and f.endswith('.tar'):
                    # Extract version and build from filename
                    # Examples: Lightspan-DF-CFXR-F_26.6-204.tar, Lightspan-DF-CFXR-F_25.3.1.1-111.tar
                    match = re.match(
                        rf'Lightspan-{family_prefix}-{package_device}_(\d+\.\d+(?:\.\d+)*)-(\d+)\.tar',
                        f
                    )
                    if match:
                        version = match.group(1)
                        build_num = match.group(2)
                        
                        packages.append(ESAMPackageInfo(
                            url=f"{pkg_url}{f}",
                            filename=f,
                            device_type=device_type,
                            family=family,
                            version=version,
                            build_number=build_num,
                            is_daily=True
                        ))
        
        return packages
    
    def _format_release_version(self, version: str) -> str:
        """
        Convert user version format to ESAM folder format.
        e.g., "26.3" -> "26.03", "26.6" -> "26.06", "24.12" -> "24.12"
        """
        parts = version.split('.')
        if len(parts) == 2:
            major, minor = parts
            # Pad minor version with leading zero if single digit
            if len(minor) == 1:
                return f"{major}.0{minor}"
        return version
    
    def find_release_packages(self, device_type: str, family: str,
                              target_version: Optional[str] = None) -> List[ESAMPackageInfo]:
        """
        Find packages from release builds using pattern-based fast search.
        
        Handles known ESAM folder patterns:
        - Pattern A: /ESAM/{ver}/packageme_{vvmm}.{build}/target-board-packages/
        - Pattern B: /ESAM/{ver}/DR{N}/packageme_{vvmm}.{build}/target-board-packages/
        - Pattern C: /ESAM/{ver}/ls{ver}/pack_{vvmm}.{build}/packageme_{vvmm}.{build}/target-board-packages/
        
        Args:
            device_type: Device type (e.g., "DFMB-C", "FANT-F")
            family: Device family (e.g., "df", "fx")
            target_version: Optional target version (e.g., "26.3" or "26.6")
            
        Returns:
            List of matching packages
        """
        packages = []
        
        # Determine which releases to check
        if target_version:
            releases = [target_version]
        else:
            # Check recent releases (last 4)
            releases = KNOWN_RELEASES[-4:]
        
        # Look for matching package device name
        package_device = DEVICE_PACKAGE_MAPPING.get(device_type, device_type)
        family_prefix = FAMILY_PACKAGE_PREFIX.get(family.lower(), family.upper())
        
        for release in releases:
            # Use fast pattern-based search
            target_dirs = self._find_target_board_packages_fast(release)
            
            if not target_dirs:
                logger.debug(f"No target-board-packages found in release {release}")
                continue
            
            # Search each target-board-packages directory for matching packages
            for pkg_url in target_dirs:
                files = self._list_directory(pkg_url)
                
                for f in files:
                    # Version can be: 26.6, 25.3.1, 25.3.1.1, etc.
                    if f.startswith(f'Lightspan-{family_prefix}-{package_device}_') and f.endswith('.tar'):
                        match = re.match(
                            rf'Lightspan-{family_prefix}-{package_device}_(\d+\.\d+(?:\.\d+)*)-(\d+)\.tar',
                            f
                        )
                        if match:
                            version = match.group(1)
                            build_num = match.group(2)
                            
                            # Avoid duplicates (same filename from different paths)
                            if not any(p.filename == f for p in packages):
                                packages.append(ESAMPackageInfo(
                                    url=f"{pkg_url}{f}",
                                    filename=f,
                                    device_type=device_type,
                                    family=family,
                                    version=version,
                                    build_number=build_num,
                                    is_daily=False
                                ))
        
        return packages
    
    def find_packages(self, device_type: str, family: str,
                      target_version: Optional[str] = None,
                      min_version: Optional[str] = None,
                      include_daily: bool = True) -> List[ESAMPackageInfo]:
        """
        Find all available packages for a device.
        
        Args:
            device_type: Device type (e.g., "DFMB-C", "FANT-F")
            family: Device family (e.g., "df", "fx")
            target_version: Optional target version filter
            min_version: Minimum version required (for Altiplano compatibility)
            include_daily: Whether to include DAILY builds
            
        Returns:
            List of matching packages, sorted by version (newest first)
        """
        packages = []
        
        # Try release builds first
        packages.extend(self.find_release_packages(device_type, family, target_version))
        
        # Try daily builds if enabled
        if include_daily:
            packages.extend(self.find_daily_packages(device_type, family))
        
        # Filter by minimum version if specified
        if min_version:
            min_parts = [int(p) for p in min_version.split('.')]
            filtered = []
            for pkg in packages:
                pkg_parts = [int(p) for p in pkg.version.split('.')]
                if pkg_parts >= min_parts:
                    filtered.append(pkg)
            packages = filtered
        
        # Sort by version (descending) then build number (descending)
        def sort_key(pkg: ESAMPackageInfo):
            v_parts = [int(p) for p in pkg.version.split('.')]
            b_num = int(pkg.build_number) if pkg.build_number.isdigit() else 0
            return (v_parts, b_num)
        
        packages.sort(key=sort_key, reverse=True)
        
        return packages
    
    def download_package(self, package: ESAMPackageInfo, 
                         output_dir: str,
                         progress_callback=None) -> Dict[str, Any]:
        """
        Download a software package.
        
        Args:
            package: Package to download
            output_dir: Directory to save package
            progress_callback: Optional callback(percent, message)
            
        Returns:
            Dict with download result
        """
        import os
        
        result = {
            'success': False,
            'local_path': None,
            'size_bytes': 0,
            'package': package.to_dict(),
            'error': None
        }
        
        try:
            # Ensure output directory exists
            os.makedirs(output_dir, exist_ok=True)
            
            local_path = os.path.join(output_dir, package.filename)
            
            if progress_callback:
                progress_callback(0, f"Starting download: {package.filename}")
            
            logger.info(f"Downloading {package.url} to {local_path}")
            
            # Stream download for large files
            # Use longer timeout: (connect_timeout, read_timeout)
            # read_timeout=None means no timeout for reading chunks
            response = self.session.get(
                package.url, 
                stream=True, 
                timeout=(30, None)  # 30s connect, no read timeout
            )
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=65536):  # 64KB chunks
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        if progress_callback and total_size > 0:
                            percent = int((downloaded / total_size) * 100)
                            progress_callback(percent, f"Downloaded {downloaded // (1024*1024)} MB")
            
            result['success'] = True
            result['local_path'] = local_path
            result['size_bytes'] = downloaded
            
            if progress_callback:
                progress_callback(100, f"Download complete: {local_path}")
            
            logger.info(f"Downloaded {package.filename} ({downloaded // (1024*1024)} MB)")
            
        except Exception as e:
            logger.error(f"Download failed: {e}")
            result['error'] = str(e)
        
        return result


def find_esam_packages(device_type: str, family: str,
                       target_version: Optional[str] = None,
                       min_version: Optional[str] = None,
                       include_daily: bool = True) -> Dict[str, Any]:
    """
    Find ESAM software packages.
    
    Args:
        device_type: Device type (e.g., "DFMB-C", "FANT-F")  
        family: Device family (e.g., "df", "fx")
        target_version: Optional target version
        min_version: Minimum version (e.g., Altiplano version)
        include_daily: Whether to include DAILY builds (default True)
        
    Returns:
        Dict with packages list
    """
    downloader = ESAMPackageDownloader()
    packages = downloader.find_packages(
        device_type=device_type,
        family=family,
        target_version=target_version,
        min_version=min_version,
        include_daily=include_daily
    )
    
    return {
        'success': True,
        'device_type': device_type,
        'family': family,
        'packages': [p.to_dict() for p in packages],
        'count': len(packages)
    }


def download_esam_package(package_url: str, output_dir: str,
                          device_type: str = "", family: str = "",
                          progress_callback=None) -> Dict[str, Any]:
    """
    Download an ESAM package by URL.
    
    Args:
        package_url: Full URL to package
        output_dir: Directory to save package
        device_type: Device type
        family: Device family
        progress_callback: Optional progress callback
        
    Returns:
        Dict with download result
    """
    downloader = ESAMPackageDownloader()
    
    # Parse package info from URL
    filename = package_url.split('/')[-1]
    # Match versions like 26.6, 25.3.1, or 25.3.1.1
    match = re.match(r'Lightspan-(\w+)-(\w+)-(\w+)_(\d+\.\d+(?:\.\d+)*)-(\d+)\.tar', filename)
    
    if match:
        pkg_family = match.group(1).lower()
        version = match.group(4)
        build = match.group(5)
    else:
        pkg_family = family
        version = ""
        build = ""
    
    package = ESAMPackageInfo(
        url=package_url,
        filename=filename,
        device_type=device_type,
        family=pkg_family,
        version=version,
        build_number=build
    )
    
    return downloader.download_package(package, output_dir, progress_callback)
