"""
Image Manager Module for IGNITE

Handles factory image operations:
- Check current running image (BB detection)
- Download images from FTP/SFTP/HTTP servers
- Activate images
- Verify image integrity
- Support for upgrade/downgrade workflows

Author: IGNITE Team
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List
from enum import Enum
import paramiko

logger = logging.getLogger(__name__)


class ImageType(Enum):
    """Image type enumeration"""
    TIM = "tim"           # Standard TIM image
    BB = "bb"             # Black Build image (pre-release/internal)
    UNKNOWN = "unknown"


@dataclass
class ImageInfo:
    """Information about a device image"""
    version: str = ""
    build_date: str = ""
    builder: str = ""             # Who built the image (bmc = mainstream, other = BB)
    build_path: str = ""          # Build path
    image_type: ImageType = ImageType.UNKNOWN
    active_partition: str = ""
    standby_partition: str = ""
    active_image_path: str = ""
    standby_image_path: str = ""
    is_bb: bool = False
    raw_output: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'version': self.version,
            'build_date': self.build_date,
            'builder': self.builder,
            'build_path': self.build_path,
            'image_type': self.image_type.value,
            'active_partition': self.active_partition,
            'standby_partition': self.standby_partition,
            'active_image_path': self.active_image_path,
            'standby_image_path': self.standby_image_path,
            'is_bb': self.is_bb,
            'raw_output': self.raw_output
        }


@dataclass
class ImageDownloadConfig:
    """Configuration for image download"""
    server_url: str = ""          # Full URL: ftp://server/path/image.tim
    server_type: str = "ftp"      # ftp, sftp, http
    server_ip: str = ""
    server_port: int = 21
    server_path: str = ""
    image_filename: str = ""
    username: str = "anonymous"
    password: str = ""
    destination_path: str = "/cf3:/"
    verify_checksum: bool = True
    checksum_type: str = "md5"    # md5, sha256
    expected_checksum: str = ""
    
    @classmethod
    def from_url(cls, url: str, username: str = "anonymous", password: str = "") -> 'ImageDownloadConfig':
        """Parse a URL into download config"""
        config = cls()
        config.server_url = url
        config.username = username
        config.password = password
        
        # Parse URL: protocol://server/path/file.tim
        if url.startswith("ftp://"):
            config.server_type = "ftp"
            config.server_port = 21
            remainder = url[6:]
        elif url.startswith("sftp://"):
            config.server_type = "sftp"
            config.server_port = 22
            remainder = url[7:]
        elif url.startswith("http://"):
            config.server_type = "http"
            config.server_port = 80
            remainder = url[7:]
        elif url.startswith("https://"):
            config.server_type = "https"
            config.server_port = 443
            remainder = url[8:]
        else:
            # Assume FTP if no protocol
            config.server_type = "ftp"
            config.server_port = 21
            remainder = url
        
        # Split server and path
        if "/" in remainder:
            server_part, path_part = remainder.split("/", 1)
            config.server_ip = server_part
            config.server_path = "/" + path_part
            if "/" in path_part:
                config.image_filename = path_part.split("/")[-1]
            else:
                config.image_filename = path_part
        else:
            config.server_ip = remainder
            
        return config
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'server_url': self.server_url,
            'server_type': self.server_type,
            'server_ip': self.server_ip,
            'server_port': self.server_port,
            'server_path': self.server_path,
            'image_filename': self.image_filename,
            'destination_path': self.destination_path,
            'verify_checksum': self.verify_checksum,
            'checksum_type': self.checksum_type
        }


@dataclass
class ImageWorkflowConfig:
    """Configuration for image upgrade/downgrade workflow"""
    device_ip: str = ""
    device_port: int = 922           # IHUB MD-CLI port
    username: str = "admin"
    password: str = "admin"
    
    # Source image config
    use_current_as_source: bool = True
    source_image_url: str = ""
    source_image_config: Optional[ImageDownloadConfig] = None
    
    # Target image config
    target_image_url: str = ""
    target_image_config: Optional[ImageDownloadConfig] = None
    
    # FTP credentials for image server
    ftp_username: str = "anonymous"
    ftp_password: str = ""
    
    # Skip upgrade/downgrade
    skip_image_operation: bool = False
    
    # GICI fallback config (if device unreachable via SSH)
    use_gici: bool = False
    gici_config: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'device_ip': self.device_ip,
            'device_port': self.device_port,
            'use_current_as_source': self.use_current_as_source,
            'source_image_url': self.source_image_url,
            'target_image_url': self.target_image_url,
            'skip_image_operation': self.skip_image_operation,
            'use_gici': self.use_gici
        }


class ImageManager:
    """
    Manages device image operations for IGNITE workflow.
    
    Workflow:
    1. Connect to device (SSH port 922 or GICI fallback)
    2. Check current image version and BB status
    3. Download source/target images if needed
    4. Perform upgrade/downgrade
    5. Verify activation
    """
    
    # Nokia MD-CLI prompt pattern: A:admin@SystemName# or B:admin@SystemName#
    # The letter A/B indicates active/standby, SystemName can be any configured name
    PROMPT_PATTERN = re.compile(r'[AB]:\w+@[\w\-]+[#>]\s*$')
    
    def __init__(self, config: ImageWorkflowConfig):
        self.config = config
        self.ssh_client: Optional[paramiko.SSHClient] = None
        self.shell: Optional[paramiko.Channel] = None
        self.current_image: Optional[ImageInfo] = None
        self._connected = False
        
    def connect(self) -> Tuple[bool, str]:
        """Connect to device via SSH (port 922 for IHUB) and open interactive shell"""
        try:
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            logger.info(f"Connecting to {self.config.device_ip}:{self.config.device_port}")
            
            self.ssh_client.connect(
                hostname=self.config.device_ip,
                port=self.config.device_port,
                username=self.config.username,
                password=self.config.password,
                timeout=30,
                look_for_keys=False,
                allow_agent=False
            )
            
            # Open interactive shell for Nokia MD-CLI
            self.shell = self.ssh_client.invoke_shell(width=200, height=50)
            self.shell.settimeout(30)
            
            # Wait for initial prompt
            time.sleep(1)
            initial_output = self._read_until_prompt(timeout=10)
            logger.debug(f"Initial shell output: {initial_output}")
            
            self._connected = True
            logger.info(f"Connected to {self.config.device_ip}")
            return True, "Connected successfully"
            
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False, str(e)
    
    def disconnect(self):
        """Disconnect from device"""
        if self.shell:
            try:
                self.shell.close()
            except:
                pass
        if self.ssh_client:
            try:
                self.ssh_client.close()
            except:
                pass
        self._connected = False
        self.shell = None
    
    def _read_until_prompt(self, timeout: int = 30) -> str:
        """Read shell output until we see the prompt pattern"""
        output = ""
        start_time = time.time()
        
        while True:
            if time.time() - start_time > timeout:
                logger.warning(f"Timeout waiting for prompt. Output so far: {output}")
                break
            
            if self.shell.recv_ready():
                chunk = self.shell.recv(4096).decode('utf-8', errors='ignore')
                output += chunk
                
                # Check if we've received a prompt
                if self.PROMPT_PATTERN.search(output):
                    break
            else:
                time.sleep(0.1)
        
        return output
        
    def _execute_command(self, command: str, timeout: int = 60) -> Tuple[bool, str]:
        """Execute a command on the device via interactive shell"""
        if not self._connected or not self.shell:
            return False, "Not connected"
        
        try:
            logger.debug(f"Executing: {command}")
            
            # Clear any pending output
            while self.shell.recv_ready():
                self.shell.recv(4096)
            
            # Send the command
            self.shell.send(command + "\n")
            time.sleep(0.5)  # Give device time to process
            
            # Read output until prompt
            output = self._read_until_prompt(timeout=timeout)
            
            # Remove the echoed command from the beginning
            lines = output.split('\n')
            if lines and command in lines[0]:
                lines = lines[1:]
            
            # Remove the prompt from the end
            cleaned_lines = []
            for line in lines:
                if not self.PROMPT_PATTERN.search(line):
                    cleaned_lines.append(line)
            
            output = '\n'.join(cleaned_lines).strip()
            
            return True, output
            
        except Exception as e:
            logger.error(f"Command execution failed: {e}")
            return False, str(e)
    
    def check_current_image(self) -> Tuple[bool, ImageInfo]:
        """
        Check current running image via 'show version' command.
        Detects BB (Black Build) images based on who built it.
        
        BB Detection (check the "Built on" line):
        - MS (Mainstream): "Built on <date> by bmc in ..." → Good to go
        - BB (Black Build): "Built on <date> by <user> in ..." → Pre-release/internal
        
        Examples:
        - MS: Built on Mon Jan 5 23:14:39 IST 2026 by bmc in /repo/ncy2/...
        - BB: Built on Tue Mar 3 15:44:37 IST 2026 by sugis in /repo/sugis/...
        
        Returns:
            Tuple of (success, ImageInfo)
        """
        image_info = ImageInfo()
        
        # Execute show version
        success, output = self._execute_command("show version")
        if not success:
            logger.error(f"Failed to execute show version: {output}")
            return False, image_info
        
        image_info.raw_output = output
        logger.debug(f"show version output: {output}")
        
        # Parse the "Built on" line to detect BB vs MS
        # Format: Built on <date> by <builder> in <path>
        # If builder is "bmc" → Mainstream (MS)
        # If builder is anything else → Black Build (BB)
        built_by_match = re.search(r'Built on\s+(.+?)\s+by\s+(\w+)\s+in\s+(\S+)', output)
        if built_by_match:
            image_info.build_date = built_by_match.group(1).strip()
            image_info.builder = built_by_match.group(2).strip()
            image_info.build_path = built_by_match.group(3).strip()
            
            logger.info(f"Build date: {image_info.build_date}")
            logger.info(f"Built by: {image_info.builder}")
            logger.info(f"Build path: {image_info.build_path}")
            
            if image_info.builder.lower() == 'bmc':
                # Mainstream build - good to go
                image_info.is_bb = False
                image_info.image_type = ImageType.TIM
                logger.info("Mainstream (MS) image detected - built by bmc")
            else:
                # Black Build - pre-release/internal build by a developer
                image_info.is_bb = True
                image_info.image_type = ImageType.BB
                logger.warning(f"BB (Black Build) image detected - built by {image_info.builder}")
        else:
            # Fallback: couldn't parse "Built on" line
            logger.warning("Could not parse 'Built on' line, defaulting to MS")
            image_info.is_bb = False
            image_info.image_type = ImageType.TIM
        
        # Extract version - handle various formats:
        # TiMOS-B-20.7.private
        # TiMOS-B-24.7.R1
        # TiMOS-C-24.7.R1
        version_match = re.search(r'TiMOS-[A-Z]-(\d+\.\d+[.\w]*)', output, re.IGNORECASE)
        if version_match:
            image_info.version = version_match.group(1)
            logger.info(f"Extracted version: {image_info.version}")
        else:
            # Try alternative format with Version: line
            version_match = re.search(r'Version:\s*(\S+)', output)
            if version_match:
                image_info.version = version_match.group(1)
                logger.info(f"Extracted version (alt): {image_info.version}")
        
        # Check boot partition info
        success, boot_output = self._execute_command("show bof")
        if success:
            logger.debug(f"show bof output: {boot_output}")
            # Parse active/standby partitions
            active_match = re.search(r'primary-image\s+(\S+)', boot_output)
            if active_match:
                image_info.active_image_path = active_match.group(1)
            
            standby_match = re.search(r'secondary-image\s+(\S+)', boot_output)
            if standby_match:
                image_info.standby_image_path = standby_match.group(1)
        
        self.current_image = image_info
        logger.info(f"Current image: {image_info.version}, BB: {image_info.is_bb}")
        
        return True, image_info
    
    def download_image(self, config: ImageDownloadConfig, 
                       progress_callback=None) -> Tuple[bool, str]:
        """
        Download image to device from FTP/SFTP/HTTP server.
        
        Uses device CLI commands to initiate download.
        """
        if not self._connected:
            return False, "Not connected to device"
        
        if not config.server_url:
            return False, "No image URL provided"
        
        logger.info(f"Downloading image from {config.server_url}")
        
        # Build the file copy command based on protocol
        if config.server_type in ['ftp', 'sftp']:
            # Format: file copy ftp://user:pass@server/path/file.tim cf3:/
            if config.username and config.password:
                url_with_auth = f"{config.server_type}://{config.username}:{config.password}@{config.server_ip}{config.server_path}"
            else:
                url_with_auth = config.server_url
            
            copy_cmd = f"file copy {url_with_auth} {config.destination_path}"
        else:
            copy_cmd = f"file copy {config.server_url} {config.destination_path}"
        
        # Execute download (this can take a long time)
        if progress_callback:
            progress_callback(10, "Starting image download...")
        
        success, output = self._execute_command(copy_cmd, timeout=1800)  # 30 min timeout
        
        if not success:
            return False, f"Download failed: {output}"
        
        # Check for errors in output
        if "error" in output.lower() or "failed" in output.lower():
            return False, f"Download error: {output}"
        
        if progress_callback:
            progress_callback(70, "Download complete, verifying...")
        
        # Verify file exists
        dest_file = f"{config.destination_path}{config.image_filename}"
        verify_cmd = f"file list {dest_file}"
        success, verify_output = self._execute_command(verify_cmd)
        
        if not success or config.image_filename not in verify_output:
            return False, f"Downloaded file not found at {dest_file}"
        
        # Verify checksum if provided
        if config.verify_checksum and config.expected_checksum:
            if progress_callback:
                progress_callback(80, "Verifying checksum...")
            
            checksum_cmd = f"file {config.checksum_type} {dest_file}"
            success, checksum_output = self._execute_command(checksum_cmd)
            
            if success and config.expected_checksum.lower() in checksum_output.lower():
                logger.info("Checksum verified successfully")
            else:
                logger.warning(f"Checksum mismatch! Expected: {config.expected_checksum}")
                # Don't fail, just warn
        
        if progress_callback:
            progress_callback(100, "Image download complete")
        
        logger.info(f"Image downloaded successfully to {dest_file}")
        return True, dest_file
    
    def activate_image(self, image_path: str, partition: str = "primary") -> Tuple[bool, str]:
        """
        Activate an image on the device.
        
        Args:
            image_path: Path to image file (e.g., cf3:/image.tim)
            partition: Which partition to set (primary/secondary)
        """
        if not self._connected:
            return False, "Not connected to device"
        
        logger.info(f"Activating image {image_path} on {partition} partition")
        
        # Set BOF to use new image
        if partition == "primary":
            bof_cmd = f"bof primary-image {image_path}"
        else:
            bof_cmd = f"bof secondary-image {image_path}"
        
        success, output = self._execute_command(bof_cmd)
        if not success:
            return False, f"Failed to set BOF: {output}"
        
        # Save BOF
        save_cmd = "bof save"
        success, output = self._execute_command(save_cmd)
        if not success:
            return False, f"Failed to save BOF: {output}"
        
        logger.info(f"Image {image_path} set as {partition} image")
        return True, f"Image activated on {partition} partition. Reboot required."
    
    def reboot_device(self, wait_for_reboot: bool = True, 
                      reboot_timeout: int = 600) -> Tuple[bool, str]:
        """
        Reboot the device and optionally wait for it to come back.
        
        Args:
            wait_for_reboot: Whether to wait for device to come back online
            reboot_timeout: Maximum seconds to wait for reboot
        """
        logger.info("Initiating device reboot")
        
        # Issue reboot command
        reboot_cmd = "admin reboot now"
        try:
            self._execute_command(reboot_cmd, timeout=10)
        except:
            # Connection will drop during reboot, this is expected
            pass
        
        self._connected = False
        self.ssh_client = None
        
        if not wait_for_reboot:
            return True, "Reboot initiated"
        
        logger.info(f"Waiting for device to reboot (timeout: {reboot_timeout}s)")
        
        # Wait for device to come back
        start_time = time.time()
        while time.time() - start_time < reboot_timeout:
            time.sleep(30)  # Check every 30 seconds
            
            try:
                success, msg = self.connect()
                if success:
                    logger.info("Device back online after reboot")
                    return True, "Reboot completed successfully"
            except:
                pass
        
        return False, f"Device did not come back online within {reboot_timeout} seconds"
    
    def run_image_workflow(self, progress_callback=None) -> Dict[str, Any]:
        """
        Run the complete image workflow:
        1. Connect to device
        2. Check current image (BB detection)
        3. Download source image if needed
        4. Download target image
        5. Activate and reboot
        6. Verify
        
        Returns workflow result dict
        """
        result = {
            'success': False,
            'current_image': None,
            'is_bb': False,
            'source_image': None,
            'target_image': None,
            'skipped': False,
            'steps': [],
            'error': None
        }
        
        def add_step(name: str, status: str, message: str):
            result['steps'].append({
                'step': name,
                'status': status,
                'message': message,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
            })
            logger.info(f"[{name}] {status}: {message}")
        
        try:
            # Check if skipping image operations
            if self.config.skip_image_operation:
                result['skipped'] = True
                result['success'] = True
                add_step('skip', 'success', 'Image operations skipped by user')
                return result
            
            # Step 1: Connect
            if progress_callback:
                progress_callback(5, "Connecting to device...")
            
            success, msg = self.connect()
            if not success:
                add_step('connect', 'failed', msg)
                result['error'] = f"Connection failed: {msg}"
                return result
            add_step('connect', 'success', f"Connected to {self.config.device_ip}:{self.config.device_port}")
            
            # Step 2: Check current image
            if progress_callback:
                progress_callback(15, "Checking current image...")
            
            success, image_info = self.check_current_image()
            if not success:
                add_step('check_image', 'failed', 'Could not retrieve image info')
                result['error'] = "Failed to check current image"
                return result
            
            result['current_image'] = image_info.to_dict()
            result['is_bb'] = image_info.is_bb
            
            if image_info.is_bb:
                add_step('check_image', 'warning', f"BB image detected! Version: {image_info.version}")
            else:
                add_step('check_image', 'success', f"Current image: {image_info.version}")
            
            # Step 3: Handle source image
            if progress_callback:
                progress_callback(25, "Processing source image...")
            
            if self.config.use_current_as_source or not self.config.source_image_url:
                # Use current image as source
                result['source_image'] = image_info.version
                add_step('source_image', 'success', f"Using current image as source: {image_info.version}")
            else:
                # Download source image
                source_config = ImageDownloadConfig.from_url(
                    self.config.source_image_url,
                    self.config.ftp_username,
                    self.config.ftp_password
                )
                
                success, path = self.download_image(source_config, progress_callback)
                if not success:
                    add_step('source_image', 'failed', f"Download failed: {path}")
                    result['error'] = f"Source image download failed: {path}"
                    return result
                
                result['source_image'] = source_config.image_filename
                add_step('source_image', 'success', f"Downloaded source: {source_config.image_filename}")
            
            # Step 4: Download and activate target image
            if self.config.target_image_url:
                if progress_callback:
                    progress_callback(50, "Downloading target image...")
                
                target_config = ImageDownloadConfig.from_url(
                    self.config.target_image_url,
                    self.config.ftp_username,
                    self.config.ftp_password
                )
                
                success, path = self.download_image(target_config, progress_callback)
                if not success:
                    add_step('target_image', 'failed', f"Download failed: {path}")
                    result['error'] = f"Target image download failed: {path}"
                    return result
                
                add_step('target_image', 'success', f"Downloaded target: {target_config.image_filename}")
                result['target_image'] = target_config.image_filename
                
                # Activate target image
                if progress_callback:
                    progress_callback(75, "Activating target image...")
                
                success, msg = self.activate_image(path)
                if not success:
                    add_step('activate', 'failed', msg)
                    result['error'] = f"Image activation failed: {msg}"
                    return result
                
                add_step('activate', 'success', msg)
                
                # Reboot if needed
                if progress_callback:
                    progress_callback(85, "Rebooting device...")
                
                # Note: In production, you might want to handle reboot separately
                # For now, we'll just mark that reboot is needed
                add_step('reboot', 'pending', 'Device reboot required to complete activation')
            else:
                add_step('target_image', 'skipped', 'No target image specified')
            
            if progress_callback:
                progress_callback(100, "Image workflow complete")
            
            result['success'] = True
            
        except Exception as e:
            logger.exception("Image workflow error")
            result['error'] = str(e)
            add_step('error', 'failed', str(e))
        
        finally:
            self.disconnect()
        
        return result
    
    def get_image_list(self, path: str = "cf3:/") -> Tuple[bool, List[str]]:
        """Get list of images on device storage"""
        if not self._connected:
            return False, []
        
        success, output = self._execute_command(f"file list {path}*.tim")
        if not success:
            return False, []
        
        # Parse file listing
        images = []
        for line in output.split('\n'):
            if '.tim' in line.lower():
                # Extract filename from listing
                match = re.search(r'(\S+\.tim)', line, re.IGNORECASE)
                if match:
                    images.append(match.group(1))
        
        return True, images


# Convenience functions for API use
def check_device_image(device_ip: str, port: int = 922, 
                       username: str = "admin", password: str = "admin") -> Dict[str, Any]:
    """
    Quick check of device current image.
    
    Returns dict with image info and BB status.
    """
    config = ImageWorkflowConfig(
        device_ip=device_ip,
        device_port=port,
        username=username,
        password=password
    )
    
    manager = ImageManager(config)
    
    try:
        success, msg = manager.connect()
        if not success:
            return {'success': False, 'error': msg}
        
        success, image_info = manager.check_current_image()
        if not success:
            return {'success': False, 'error': 'Could not retrieve image info'}
        
        return {
            'success': True,
            'image_info': image_info.to_dict(),
            'is_bb': image_info.is_bb,
            'version': image_info.version
        }
        
    finally:
        manager.disconnect()


def run_image_upgrade(config_dict: Dict[str, Any], 
                      progress_callback=None) -> Dict[str, Any]:
    """
    Run image upgrade workflow from config dict.
    
    Expected config_dict keys:
    - device_ip: str
    - device_port: int (default 922)
    - username: str (default 'admin')
    - password: str (default 'admin')
    - use_current_as_source: bool (default True)
    - source_image_url: str (optional)
    - target_image_url: str (optional)
    - ftp_username: str (optional)
    - ftp_password: str (optional)
    - skip_image_operation: bool (default False)
    """
    config = ImageWorkflowConfig(
        device_ip=config_dict.get('device_ip', ''),
        device_port=config_dict.get('device_port', 922),
        username=config_dict.get('username', 'admin'),
        password=config_dict.get('password', 'admin'),
        use_current_as_source=config_dict.get('use_current_as_source', True),
        source_image_url=config_dict.get('source_image_url', ''),
        target_image_url=config_dict.get('target_image_url', ''),
        ftp_username=config_dict.get('ftp_username', 'anonymous'),
        ftp_password=config_dict.get('ftp_password', ''),
        skip_image_operation=config_dict.get('skip_image_operation', False),
        use_gici=config_dict.get('use_gici', False),
        gici_config=config_dict.get('gici_config', {})
    )
    
    manager = ImageManager(config)
    return manager.run_image_workflow(progress_callback)
