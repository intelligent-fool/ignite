"""
Artifact Downloader Module for Nokia Altiplano

Downloads device extensions and blueprints from Nokia Artifactory based on:
- Device Type (e.g., FANT-F, FANT-G, LANT-A, SFMB-A)
- Shelf Type (e.g., FX-4, FX-8, MF-14, SF-8)
- SW Version (e.g., 24.9, 25.3, 26.3)

Base URL: http://artifactory-espoo-fnms.int.net.nokia.com:8082/ui/native/libs_cr_local/com/nokia/anv/plug/
"""

import os
import re
import logging
import requests
import subprocess
import shutil
import zipfile
import glob
import stat
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from urllib.parse import urljoin
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ArtifactType(Enum):
    """Types of artifacts that can be downloaded"""
    SHELF_NE = "shelf-ne"           # Shelf Network Element device extension
    IHUB_NE = "ihub-ne"             # IHUB Network Element device extension
    BLUEPRINT = "blueprint"          # Blueprint downloader package


class ShelfFamily(Enum):
    """Shelf families supported"""
    FX = "fx"
    MF = "mf"
    SF = "sf"
    DF = "df"


@dataclass
class ArtifactInfo:
    """Information about an artifact to download"""
    artifact_type: ArtifactType
    url: str
    device_type: str
    shelf_type: str
    sw_version: str
    filename: Optional[str] = None


@dataclass
class DownloadResult:
    """Result of a download operation"""
    success: bool
    artifact_type: ArtifactType
    url: str
    local_path: Optional[str] = None
    error: Optional[str] = None
    file_size: int = 0


# Base URL for Nokia Artifactory
ARTIFACTORY_BASE_URL = "http://artifactory-espoo-fnms.int.net.nokia.com:8082/ui/native/libs_cr_local/com/nokia/anv/plug/"

# Alternative API URL for programmatic access
ARTIFACTORY_API_URL = "http://artifactory-espoo-fnms.int.net.nokia.com:8082/artifactory/libs_cr_local/com/nokia/anv/plug/"


# Device type to path mapping
# Format: (device_type, shelf_type) -> (shelf_ne_path_component, ihub_ne_path_component)
# For MF family, some combinations have special naming conventions

DEVICE_PATH_MAPPINGS: Dict[Tuple[str, str], Dict[str, str]] = {
    # FX Family - FANT-F
    ("FANT-F", "FX-4"): {
        "shelf_ne": "ls-fx-fant-f-fx4",
        "ihub_ne": "ls-fx-ihub-fant-f-fx4",
        "family": "fx"
    },
    ("FANT-F", "FX-8"): {
        "shelf_ne": "ls-fx-fant-f-fx8",
        "ihub_ne": "ls-fx-ihub-fant-f-fx8",
        "family": "fx"
    },
    ("FANT-F", "FX-16"): {
        "shelf_ne": "ls-fx-fant-f-fx16",
        "ihub_ne": "ls-fx-ihub-fant-f-fx16",
        "family": "fx"
    },
    
    # FX Family - FANT-G
    ("FANT-G", "FX-4"): {
        "shelf_ne": "ls-fx-fant-g-fx4",
        "ihub_ne": "ls-fx-ihub-fant-g-fx4",
        "family": "fx"
    },
    ("FANT-G", "FX-8"): {
        "shelf_ne": "ls-fx-fant-g-fx8",
        "ihub_ne": "ls-fx-ihub-fant-g-fx8",
        "family": "fx"
    },
    ("FANT-G", "FX-16"): {
        "shelf_ne": "ls-fx-fant-g-fx16",
        "ihub_ne": "ls-fx-ihub-fant-g-fx16",
        "family": "fx"
    },
    
    # FX Family - FANT-H
    ("FANT-H", "FX-4"): {
        "shelf_ne": "ls-fx-fant-h-fx4",
        "ihub_ne": "ls-fx-ihub-fant-h-fx4",
        "family": "fx"
    },
    ("FANT-H", "FX-8"): {
        "shelf_ne": "ls-fx-fant-h-fx8",
        "ihub_ne": "ls-fx-ihub-fant-h-fx8",
        "family": "fx"
    },
    ("FANT-H", "FX-16"): {
        "shelf_ne": "ls-fx-fant-h-fx16",
        "ihub_ne": "ls-fx-ihub-fant-h-fx16",
        "family": "fx"
    },
    
    # FX Family - FANT-M
    ("FANT-M", "FX-4"): {
        "shelf_ne": "ls-fx-fant-m-fx4",
        "ihub_ne": "ls-fx-ihub-fant-m-fx4",
        "family": "fx"
    },
    ("FANT-M", "FX-8"): {
        "shelf_ne": "ls-fx-fant-m-fx8",
        "ihub_ne": "ls-fx-ihub-fant-m-fx8",
        "family": "fx"
    },
    ("FANT-M", "FX-16"): {
        "shelf_ne": "ls-fx-fant-m-fx16",
        "ihub_ne": "ls-fx-ihub-fant-m-fx16",
        "family": "fx"
    },
    
    # MF Family - LANT-A
    ("LANT-A", "MF-14"): {
        "shelf_ne": "ls-mf-lant-a",
        "ihub_ne": "ls-mf-ihub-lant-a",
        "family": "mf"
    },
    
    # MF Family - LBNT-A (special naming with shelf suffix)
    ("LBNT-A", "MF-8"): {
        "shelf_ne": "ls-mf-lbnt-a-mf8-lmfs-f",
        "ihub_ne": "ls-mf-ihub-lbnt-a-mf8-lmfs-f",
        "family": "mf"
    },
    ("LBNT-A", "MF-14"): {
        "shelf_ne": "ls-mf-lbnt-a-mf14-lmfs-a",
        "ihub_ne": "ls-mf-ihub-lbnt-a-mf14-lmfs-a",
        "family": "mf"
    },
    
    # MF Family - LMNT-A
    ("LMNT-A", "MF-2"): {
        "shelf_ne": "ls-mf-lmnt-a",
        "ihub_ne": "ls-mf-ihub-lmnt-a",
        "family": "mf"
    },
    
    # MF Family - LMNT-B
    ("LMNT-B", "MF-2"): {
        "shelf_ne": "ls-mf-lmnt-b",
        "ihub_ne": "ls-mf-ihub-lmnt-b",
        "family": "mf"
    },
    
    # MF Family - LMNT-C (with shelf variant LMXR-A)
    ("LMNT-C", "MF-2"): {
        "shelf_ne": "ls-mf-lmnt-c-mf2-lmxr-a",
        "ihub_ne": "ls-mf-ihub-lmnt-c-mf2-lmxr-a",
        "family": "mf",
        "shelf_variant": "LMXR-A"
    },
    
    # MF Family - LMNT-D (with shelf variant LMXR-B)
    ("LMNT-D", "MF-2"): {
        "shelf_ne": "ls-mf-lmnt-d-mf2-lmxr-b",
        "ihub_ne": "ls-mf-ihub-lmnt-d-mf2-lmxr-b",
        "family": "mf",
        "shelf_variant": "LMXR-B"
    },
    
    # SF Family - SFMB-A
    ("SFMB-A", "SF-8"): {
        "shelf_ne": "ls-sf-sfmb-a",
        "ihub_ne": "ls-sf-ihub-sfmb-a",
        "family": "sf"
    },
    
    # SF Family - SFMB-B
    ("SFMB-B", "SF-8"): {
        "shelf_ne": "ls-sf-sfmb-b",
        "ihub_ne": "ls-sf-ihub-sfmb-b",
        "family": "sf"
    },
    
    # DF Family - DFMB-C (special naming - uses CFXR-F)
    # Blueprint also uses special path matching shelf_ne extension
    ("DFMB-C", "DF-32"): {
        "shelf_ne": "ls-df-cfxr-f",
        "ihub_ne": "ls-df-ihub-cfxr-f",
        "family": "df",
        "blueprint_path": "ls-df-cfxr-f",  # Special: uses shelf_ne path instead of ls-{family}
        "blueprint_suffix": "-1"  # Similar to fx family
    },
}


class ArtifactDownloader:
    """
    Downloads artifacts from Nokia Artifactory based on device configuration.
    
    Supports:
    - Shelf-NE device extensions
    - IHUB-NE device extensions
    - Blueprint downloader packages
    """
    
    def __init__(self, 
                 base_url: str = ARTIFACTORY_BASE_URL,
                 api_url: str = ARTIFACTORY_API_URL,
                 download_dir: str = "./artifacts",
                 username: Optional[str] = None,
                 password: Optional[str] = None):
        """
        Initialize the artifact downloader.
        
        Args:
            base_url: Base URL for Artifactory UI
            api_url: API URL for programmatic access
            download_dir: Directory to save downloaded artifacts
            username: Artifactory username (optional)
            password: Artifactory password (optional)
        """
        self.base_url = base_url.rstrip('/')
        self.api_url = api_url.rstrip('/')
        self.download_dir = download_dir
        self.username = username
        self.password = password
        self.session = requests.Session()
        
        # Set up authentication if credentials provided
        if username and password:
            self.session.auth = (username, password)
        
        # Create download directory
        os.makedirs(download_dir, exist_ok=True)
        
        logger.info(f"ArtifactDownloader initialized with base URL: {base_url}")
    
    def _parse_version(self, sw_version: str) -> Tuple[str, str]:
        """
        Parse SW version string into major and minor components.
        
        Args:
            sw_version: Version string like "24.9", "25.3", "26.3"
            
        Returns:
            Tuple of (major, minor) e.g., ("24", "9")
        """
        # Handle versions like "24.9", "25.12", "26.3"
        match = re.match(r'(\d+)\.(\d+)', sw_version)
        if match:
            return match.group(1), match.group(2)
        raise ValueError(f"Invalid SW version format: {sw_version}. Expected format: XX.Y (e.g., 24.9)")
    
    def _get_device_mapping(self, device_type: str, shelf_type: str) -> Dict[str, str]:
        """
        Get the path mapping for a device type and shelf type combination.
        
        Args:
            device_type: Device type (e.g., "FANT-F", "LANT-A")
            shelf_type: Shelf type (e.g., "FX-4", "MF-14")
            
        Returns:
            Dictionary with path components and family info
        """
        key = (device_type.upper(), shelf_type.upper())
        
        if key in DEVICE_PATH_MAPPINGS:
            return DEVICE_PATH_MAPPINGS[key]
        
        # Try to generate path dynamically for FX family
        if self._is_fx_family(device_type, shelf_type):
            return self._generate_fx_mapping(device_type, shelf_type)
        
        raise ValueError(
            f"Unknown device type / shelf type combination: {device_type} / {shelf_type}. "
            f"Supported combinations: {list(DEVICE_PATH_MAPPINGS.keys())}"
        )
    
    def _is_fx_family(self, device_type: str, shelf_type: str) -> bool:
        """Check if device belongs to FX family"""
        return (
            device_type.upper().startswith("FANT-") and 
            shelf_type.upper().startswith("FX-")
        )
    
    def _generate_fx_mapping(self, device_type: str, shelf_type: str) -> Dict[str, str]:
        """Generate path mapping for FX family devices dynamically"""
        device_lower = device_type.lower().replace("-", "-")  # e.g., "fant-f"
        shelf_num = shelf_type.lower().replace("-", "")       # e.g., "fx4"
        
        return {
            "shelf_ne": f"ls-fx-{device_lower}-{shelf_num}",
            "ihub_ne": f"ls-fx-ihub-{device_lower}-{shelf_num}",
            "family": "fx"
        }
    
    def get_artifact_url(self, 
                         device_type: str, 
                         shelf_type: str, 
                         sw_version: str,
                         artifact_type: ArtifactType) -> str:
        """
        Generate the artifact URL based on device configuration.
        
        Args:
            device_type: Device type (e.g., "FANT-F")
            shelf_type: Shelf type (e.g., "FX-4")
            sw_version: Software version (e.g., "24.9")
            artifact_type: Type of artifact to download
            
        Returns:
            Full URL to the artifact directory
        """
        mapping = self._get_device_mapping(device_type, shelf_type)
        major, minor = self._parse_version(sw_version)
        family = mapping["family"]
        
        if artifact_type == ArtifactType.SHELF_NE:
            path_component = mapping["shelf_ne"]
            url = f"{self.base_url}/{path_component}/{major}/{minor}/"
            
        elif artifact_type == ArtifactType.IHUB_NE:
            path_component = mapping["ihub_ne"]
            url = f"{self.base_url}/{path_component}/{major}/{minor}/"
            
        elif artifact_type == ArtifactType.BLUEPRINT:
            # Blueprint path - check for device-specific path (e.g., DFMB-C uses shelf_ne path)
            # Pattern: {blueprint_path}/{major}/{minor}/blueprint-downloaders/blueprint-downloader-{blueprint_path}-{version}[-1]/
            blueprint_path = mapping.get("blueprint_path", f"ls-{family}")
            blueprint_suffix = mapping.get("blueprint_suffix", "-1" if family == "fx" else "")
            url = (f"{self.base_url}/{blueprint_path}/{major}/{minor}/blueprint-downloaders/"
                   f"blueprint-downloader-{blueprint_path}-{sw_version}{blueprint_suffix}/")
        else:
            raise ValueError(f"Unknown artifact type: {artifact_type}")
        
        logger.info(f"Generated URL for {artifact_type.value}: {url}")
        return url
    
    def get_api_url(self, 
                    device_type: str, 
                    shelf_type: str, 
                    sw_version: str,
                    artifact_type: ArtifactType) -> str:
        """
        Generate the API URL for programmatic download.
        
        Args:
            device_type: Device type
            shelf_type: Shelf type
            sw_version: Software version
            artifact_type: Type of artifact
            
        Returns:
            API URL for downloading artifacts
        """
        mapping = self._get_device_mapping(device_type, shelf_type)
        major, minor = self._parse_version(sw_version)
        family = mapping["family"]
        
        if artifact_type == ArtifactType.SHELF_NE:
            path_component = mapping["shelf_ne"]
            url = f"{self.api_url}/{path_component}/{major}/{minor}/"
            
        elif artifact_type == ArtifactType.IHUB_NE:
            path_component = mapping["ihub_ne"]
            url = f"{self.api_url}/{path_component}/{major}/{minor}/"
            
        elif artifact_type == ArtifactType.BLUEPRINT:
            # Blueprint path - check for device-specific path (e.g., DFMB-C uses shelf_ne path)
            blueprint_path = mapping.get("blueprint_path", f"ls-{family}")
            blueprint_suffix = mapping.get("blueprint_suffix", "-1" if family == "fx" else "")
            url = (f"{self.api_url}/{blueprint_path}/{major}/{minor}/blueprint-downloaders/"
                   f"blueprint-downloader-{blueprint_path}-{sw_version}{blueprint_suffix}/")
        else:
            raise ValueError(f"Unknown artifact type: {artifact_type}")
        
        return url
    
    def list_artifacts(self, 
                       device_type: str, 
                       shelf_type: str, 
                       sw_version: str,
                       artifact_type: ArtifactType) -> List[str]:
        """
        List available artifacts in a directory.
        
        Args:
            device_type: Device type
            shelf_type: Shelf type
            sw_version: Software version
            artifact_type: Type of artifact
            
        Returns:
            List of artifact filenames
        """
        api_url = self.get_api_url(device_type, shelf_type, sw_version, artifact_type)
        
        try:
            response = self.session.get(api_url, timeout=30)
            response.raise_for_status()
            
            # Parse HTML to extract file links
            soup = BeautifulSoup(response.text, 'html.parser')
            files = []
            
            for link in soup.find_all('a'):
                href = link.get('href', '')
                # Filter for artifact files (typically .zip, .tar.gz, etc.)
                if href and not href.startswith('..') and not href.endswith('/'):
                    if href.endswith(('.zip', '.tar.gz', '.tgz', '.jar')):
                        files.append(href)
            
            logger.info(f"Found {len(files)} artifacts at {api_url}")
            return files
            
        except requests.RequestException as e:
            logger.error(f"Failed to list artifacts: {e}")
            return []
    
    def download_artifact(self,
                          device_type: str,
                          shelf_type: str,
                          sw_version: str,
                          artifact_type: ArtifactType,
                          filename: Optional[str] = None,
                          progress_callback: Optional[callable] = None) -> DownloadResult:
        """
        Download a specific artifact.
        
        Args:
            device_type: Device type
            shelf_type: Shelf type
            sw_version: Software version
            artifact_type: Type of artifact
            filename: Specific filename to download (optional, downloads latest if not specified)
            progress_callback: Optional callback for progress updates
            
        Returns:
            DownloadResult with status and details
        """
        try:
            api_url = self.get_api_url(device_type, shelf_type, sw_version, artifact_type)
            
            # If no filename specified, get the latest one
            if not filename:
                artifacts = self.list_artifacts(device_type, shelf_type, sw_version, artifact_type)
                if not artifacts:
                    return DownloadResult(
                        success=False,
                        artifact_type=artifact_type,
                        url=api_url,
                        error="No artifacts found at the specified path"
                    )
                # Get the latest (typically last in sorted order)
                filename = sorted(artifacts)[-1]
            
            download_url = urljoin(api_url, filename)
            local_path = os.path.join(
                self.download_dir,
                f"{device_type}_{shelf_type}_{sw_version}",
                artifact_type.value,
                filename
            )
            
            # Create directory structure
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            
            logger.info(f"Downloading {artifact_type.value}: {download_url}")
            
            # Stream download
            response = self.session.get(download_url, stream=True, timeout=300)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        if progress_callback and total_size > 0:
                            progress = (downloaded / total_size) * 100
                            progress_callback(progress, downloaded, total_size)
            
            logger.info(f"Downloaded {filename} to {local_path}")
            
            return DownloadResult(
                success=True,
                artifact_type=artifact_type,
                url=download_url,
                local_path=local_path,
                file_size=downloaded
            )
            
        except requests.RequestException as e:
            logger.error(f"Download failed: {e}")
            return DownloadResult(
                success=False,
                artifact_type=artifact_type,
                url=api_url if 'api_url' in locals() else "",
                error=str(e)
            )
        except Exception as e:
            logger.error(f"Unexpected error during download: {e}")
            return DownloadResult(
                success=False,
                artifact_type=artifact_type,
                url="",
                error=str(e)
            )
    
    def download_all_artifacts(self,
                               device_type: str,
                               shelf_type: str,
                               sw_version: str,
                               artifact_types: Optional[List[ArtifactType]] = None,
                               progress_callback: Optional[callable] = None) -> Dict[ArtifactType, DownloadResult]:
        """
        Download all artifact types for a device configuration.
        
        Args:
            device_type: Device type
            shelf_type: Shelf type
            sw_version: Software version
            artifact_types: List of artifact types to download (defaults to all)
            progress_callback: Optional callback for progress updates
            
        Returns:
            Dictionary mapping artifact types to download results
        """
        if artifact_types is None:
            artifact_types = [ArtifactType.SHELF_NE, ArtifactType.IHUB_NE, ArtifactType.BLUEPRINT]
        
        results = {}
        total = len(artifact_types)
        
        for i, artifact_type in enumerate(artifact_types, 1):
            logger.info(f"Downloading {artifact_type.value} ({i}/{total})")
            
            if progress_callback:
                progress_callback(f"Downloading {artifact_type.value}", i, total)
            
            result = self.download_artifact(
                device_type=device_type,
                shelf_type=shelf_type,
                sw_version=sw_version,
                artifact_type=artifact_type
            )
            results[artifact_type] = result
        
        return results
    
    def get_all_artifact_urls(self,
                              device_type: str,
                              shelf_type: str,
                              sw_version: str) -> Dict[str, str]:
        """
        Get all artifact URLs for a device configuration without downloading.
        
        Args:
            device_type: Device type
            shelf_type: Shelf type
            sw_version: Software version
            
        Returns:
            Dictionary with artifact types as keys and URLs as values
        """
        urls = {}
        
        for artifact_type in ArtifactType:
            try:
                url = self.get_artifact_url(device_type, shelf_type, sw_version, artifact_type)
                urls[artifact_type.value] = url
            except ValueError as e:
                urls[artifact_type.value] = f"Error: {e}"
        
        return urls
    
    @staticmethod
    def get_supported_devices() -> List[Dict[str, str]]:
        """
        Get list of supported device type and shelf type combinations.
        
        Returns:
            List of dictionaries with device_type, shelf_type, and family
        """
        devices = []
        for (device_type, shelf_type), mapping in DEVICE_PATH_MAPPINGS.items():
            devices.append({
                "device_type": device_type,
                "shelf_type": shelf_type,
                "family": mapping["family"],
                "shelf_variant": mapping.get("shelf_variant")
            })
        return devices
    
    @staticmethod
    def validate_device_config(device_type: str, shelf_type: str) -> Tuple[bool, str]:
        """
        Validate if a device type and shelf type combination is supported.
        
        Args:
            device_type: Device type to validate
            shelf_type: Shelf type to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        key = (device_type.upper(), shelf_type.upper())
        
        if key in DEVICE_PATH_MAPPINGS:
            return True, ""
        
        # Check if it's a valid FX family pattern
        if device_type.upper().startswith("FANT-") and shelf_type.upper().startswith("FX-"):
            return True, ""
        
        return False, f"Unsupported device configuration: {device_type} / {shelf_type}"
    
    def _get_blueprint_params(self, shelf_family: str, device_type: Optional[str] = None, 
                               shelf_type: Optional[str] = None) -> Tuple[str, str]:
        """
        Get blueprint path component and suffix for a device or family.
        
        DFMB-C has a special blueprint path that matches its shelf_ne extension.
        
        Args:
            shelf_family: Shelf family (fx, mf, sf, df)
            device_type: Optional device type (e.g., "DFMB-C")
            shelf_type: Optional shelf type (e.g., "DF-32")
            
        Returns:
            Tuple of (blueprint_path_component, blueprint_suffix)
        """
        # Check for device-specific blueprint path (e.g., DFMB-C)
        if device_type and shelf_type:
            key = (device_type, shelf_type)
            if key in DEVICE_PATH_MAPPINGS:
                mapping = DEVICE_PATH_MAPPINGS[key]
                if "blueprint_path" in mapping:
                    blueprint_path = mapping["blueprint_path"]
                    blueprint_suffix = mapping.get("blueprint_suffix", "")
                    return blueprint_path, blueprint_suffix
        
        # Default family-based path
        family = shelf_family.lower()
        blueprint_path = f"ls-{family}"
        blueprint_suffix = "-1" if family == "fx" else ""
        
        return blueprint_path, blueprint_suffix

    def list_blueprint_versions(self, shelf_family: str, sw_version: str,
                                device_type: Optional[str] = None,
                                shelf_type: Optional[str] = None) -> List[Dict[str, str]]:
        """
        List available Altiplano versions for a blueprint.
        
        Args:
            shelf_family: Shelf family (fx, mf, sf, df)
            sw_version: Software version (e.g., "24.9")
            device_type: Optional device type for special handling (e.g., "DFMB-C")
            shelf_type: Optional shelf type for special handling (e.g., "DF-32")
            
        Returns:
            List of dictionaries with version info (ap_version, type: REL/MAIN)
        """
        family = shelf_family.lower()
        if family not in ['fx', 'mf', 'sf', 'df']:
            raise ValueError(f"Invalid shelf_family: {shelf_family}. Must be: fx, mf, sf, or df")
        
        major, minor = self._parse_version(sw_version)
        blueprint_path, blueprint_suffix = self._get_blueprint_params(family, device_type, shelf_type)
        
        base_url = (f"{self.api_url}/{blueprint_path}/{major}/{minor}/blueprint-downloaders/"
                    f"blueprint-downloader-{blueprint_path}-{sw_version}{blueprint_suffix}/")
        
        try:
            response = self.session.get(base_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            versions = []
            
            for link in soup.find_all('a'):
                href = link.get('href', '').rstrip('/')
                if href and not href.startswith('..') and href.endswith('/') is False:
                    # Check if it's an actual href (directory link)
                    href_text = link.get('href', '')
                    if href_text and not href_text.startswith('..') and href_text.endswith('/'):
                        dir_name = href_text.rstrip('/')
                        # Determine if REL or MAIN version
                        version_type = 'REL' if 'REL' in dir_name else 'MAIN' if 'MAIN' in dir_name else 'OTHER'
                        versions.append({
                            'ap_version': dir_name,
                            'type': version_type
                        })
            
            # Sort: REL versions first (descending), then MAIN versions (descending)
            rel_versions = sorted([v for v in versions if v['type'] == 'REL'], 
                                  key=lambda x: x['ap_version'], reverse=True)
            main_versions = sorted([v for v in versions if v['type'] == 'MAIN'], 
                                   key=lambda x: x['ap_version'], reverse=True)
            other_versions = [v for v in versions if v['type'] == 'OTHER']
            
            return rel_versions + main_versions + other_versions
            
        except requests.RequestException as e:
            logger.error(f"Failed to list blueprint versions: {e}")
            return []
    
    def get_blueprint_url_with_version(self, shelf_family: str, sw_version: str, 
                                       ap_version: str,
                                       device_type: Optional[str] = None,
                                       shelf_type: Optional[str] = None) -> str:
        """
        Get blueprint download URL with specific Altiplano version.
        
        Args:
            shelf_family: Shelf family (fx, mf, sf, df)
            sw_version: Software version (e.g., "24.9")
            ap_version: Altiplano version (e.g., "24.12.0-REL_116")
            device_type: Optional device type for special handling (e.g., "DFMB-C")
            shelf_type: Optional shelf type for special handling (e.g., "DF-32")
            
        Returns:
            Full URL to the blueprint zip file
        """
        family = shelf_family.lower()
        major, minor = self._parse_version(sw_version)
        blueprint_path, blueprint_suffix = self._get_blueprint_params(family, device_type, shelf_type)
        
        # Filename pattern: blueprint-downloader-{blueprint_path}-{sw_version}[-1]-{ap_version}.zip
        filename = f"blueprint-downloader-{blueprint_path}-{sw_version}{blueprint_suffix}-{ap_version}.zip"
        
        url = (f"{self.api_url}/{blueprint_path}/{major}/{minor}/blueprint-downloaders/"
               f"blueprint-downloader-{blueprint_path}-{sw_version}{blueprint_suffix}/"
               f"{ap_version}/{filename}")
        
        return url
    
    def download_blueprint(self, 
                           shelf_family: str, 
                           sw_version: str,
                           ap_version: Optional[str] = None,
                           progress_callback: Optional[callable] = None,
                           device_type: Optional[str] = None,
                           shelf_type: Optional[str] = None) -> DownloadResult:
        """
        Download blueprint for a shelf family and execute the blueprint downloader script.
        
        This method:
        1. Downloads the blueprint zip from Artifactory
        2. Unzips it to find the .sh script
        3. Executes the script with required environment variables
        4. Returns the path to the generated downloaded-ls-*.zip file
        
        Args:
            shelf_family: Shelf family (fx, mf, sf, df)
            sw_version: Software version (e.g., "24.9")
            ap_version: Altiplano version (optional, defaults to latest REL)
            progress_callback: Optional callback for progress updates
            device_type: Optional device type for special handling (e.g., "DFMB-C")
            shelf_type: Optional shelf type for special handling (e.g., "DF-32")
            
        Returns:
            DownloadResult with status and details (local_path points to the final downloaded-*.zip)
        """
        family = shelf_family.lower()
        download_url = ""
        
        try:
            # If no AP version specified, get the latest REL version
            if not ap_version:
                versions = self.list_blueprint_versions(family, sw_version, device_type, shelf_type)
                rel_versions = [v for v in versions if v['type'] == 'REL']
                
                if not rel_versions:
                    # Fall back to any version if no REL available
                    if versions:
                        ap_version = versions[0]['ap_version']
                    else:
                        return DownloadResult(
                            success=False,
                            artifact_type=ArtifactType.BLUEPRINT,
                            url="",
                            error="No blueprint versions found"
                        )
                else:
                    ap_version = rel_versions[0]['ap_version']
            
            download_url = self.get_blueprint_url_with_version(family, sw_version, ap_version, device_type, shelf_type)
            
            # Extract filename from URL
            filename = download_url.split('/')[-1]
            blueprint_dir = os.path.join(self.download_dir, f"blueprint_{family}_{sw_version}")
            local_path = os.path.join(blueprint_dir, filename)
            
            # Create directory structure
            os.makedirs(blueprint_dir, exist_ok=True)
            
            logger.info(f"Downloading blueprint: {download_url}")
            
            # Stream download
            response = self.session.get(download_url, stream=True, timeout=300)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        if progress_callback and total_size > 0:
                            progress = (downloaded / total_size) * 100
                            progress_callback(progress, downloaded, total_size)
            
            logger.info(f"Downloaded blueprint zip to {local_path}")
            
            # Now process the downloaded blueprint:
            # 1. Unzip it
            # 2. Find and run the .sh script
            # 3. Return the path to the generated downloaded-*.zip
            
            processed_result = self._process_blueprint_zip(local_path, blueprint_dir, family, sw_version, ap_version)
            
            if processed_result['success']:
                return DownloadResult(
                    success=True,
                    artifact_type=ArtifactType.BLUEPRINT,
                    url=download_url,
                    local_path=processed_result['final_zip_path'],
                    file_size=os.path.getsize(processed_result['final_zip_path']) if os.path.exists(processed_result['final_zip_path']) else 0
                )
            else:
                return DownloadResult(
                    success=False,
                    artifact_type=ArtifactType.BLUEPRINT,
                    url=download_url,
                    local_path=local_path,  # Return raw zip path on failure
                    error=processed_result.get('error', 'Blueprint processing failed')
                )
            
        except requests.RequestException as e:
            logger.error(f"Blueprint download failed: {e}")
            return DownloadResult(
                success=False,
                artifact_type=ArtifactType.BLUEPRINT,
                url=download_url,
                error=str(e)
            )
        except Exception as e:
            logger.error(f"Unexpected error during blueprint download: {e}")
            return DownloadResult(
                success=False,
                artifact_type=ArtifactType.BLUEPRINT,
                url=download_url,
                error=str(e)
            )
    
    def _process_blueprint_zip(self, zip_path: str, output_dir: str, 
                                family: str, sw_version: str, ap_version: str) -> Dict:
        """
        Process a downloaded blueprint zip:
        1. Unzip it
        2. Find the .sh script
        3. Execute it with required environment variables (or use Python fallback)
        4. Return the path to the generated downloaded-*.zip
        
        Args:
            zip_path: Path to the downloaded blueprint zip
            output_dir: Directory where the blueprint was downloaded
            family: Shelf family (fx, mf, sf, df)
            sw_version: Software version
            ap_version: Altiplano version
            
        Returns:
            Dict with success status and final_zip_path or error
        """
        result = {'success': False}
        
        try:
            # Extract the zip file name without extension to create a subfolder
            zip_basename = os.path.splitext(os.path.basename(zip_path))[0]
            extract_dir = os.path.join(output_dir, zip_basename)
            
            # Unzip the blueprint
            logger.info(f"Extracting blueprint zip to {extract_dir}")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
            
            # Find the .sh script
            sh_files = glob.glob(os.path.join(extract_dir, "**", "*.sh"), recursive=True)
            if not sh_files:
                sh_files = glob.glob(os.path.join(extract_dir, "*.sh"))
            
            if not sh_files:
                result['error'] = f"No .sh script found in blueprint zip"
                logger.error(result['error'])
                return result
            
            sh_script = sh_files[0]
            sh_script_dir = os.path.dirname(sh_script)
            logger.info(f"Found blueprint script: {sh_script}")
            
            # Make the script executable (for Unix-like systems)
            try:
                os.chmod(sh_script, os.stat(sh_script).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except Exception as e:
                logger.warning(f"Could not set execute permission: {e}")
            
            # Configuration for blueprint download - use the Espoo artifactory that's reachable
            nokia_url = 'http://artifactory-espoo-fnms.int.net.nokia.com:8082'
            artifactory_dir = 'artifactory/libs_cr_local'
            
            # Find bash executable
            bash_paths = [
                r'C:\Program Files\Git\bin\bash.exe',
                r'C:\Program Files (x86)\Git\bin\bash.exe',
                r'C:\Git\bin\bash.exe',
                shutil.which('bash'),
                shutil.which('sh'),
                r'C:\Windows\System32\bash.exe',  # WSL
            ]
            
            bash_exe = None
            for path in bash_paths:
                if path and os.path.exists(path):
                    bash_exe = path
                    break
            
            # Try bash execution first, fall back to Python-based processing
            if bash_exe:
                env = os.environ.copy()
                env['NOKIAURL'] = nokia_url
                env['NOKIALOGIN'] = 'nologin'
                env['ARTIFACTORY_DIR'] = artifactory_dir
                
                logger.info(f"Executing blueprint script with bash: {bash_exe}")
                result = self._run_blueprint_script_bash(bash_exe, sh_script, sh_script_dir, env, output_dir)
            else:
                logger.info("No bash available, using Python-based blueprint processing")
                result = self._run_blueprint_script_python(sh_script, sh_script_dir, nokia_url, artifactory_dir, output_dir)
            
            return result
            
        except zipfile.BadZipFile as e:
            result['error'] = f"Invalid zip file: {e}"
            logger.error(result['error'])
            return result
        except Exception as e:
            result['error'] = f"Blueprint processing error: {e}"
            logger.exception(result['error'])
            return result
    
    def _run_blueprint_script_bash(self, bash_exe: str, sh_script: str, sh_script_dir: str, 
                                    env: dict, output_dir: str) -> Dict:
        """Run blueprint script using bash."""
        result = {'success': False}
        
        try:
            # Run script from its directory
            process = subprocess.run(
                [bash_exe, os.path.basename(sh_script)],
                cwd=sh_script_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=600  # 10 minute timeout
            )
            
            logger.info(f"Script stdout: {process.stdout[:2000] if process.stdout else 'None'}")
            if process.stderr:
                logger.warning(f"Script stderr: {process.stderr[:1000]}")
            
            if process.returncode != 0:
                logger.warning(f"Script exited with code {process.returncode}")
            
            # Find the generated downloaded-*.zip file
            final_zip = self._find_downloaded_zip(sh_script_dir, output_dir)
            
            if final_zip:
                result['success'] = True
                result['final_zip_path'] = final_zip
            else:
                result['error'] = "Blueprint script ran but no downloaded-*.zip was generated."
                logger.error(result['error'])
            
            return result
            
        except subprocess.TimeoutExpired:
            result['error'] = "Blueprint script timed out after 10 minutes"
            logger.error(result['error'])
            return result
        except Exception as e:
            result['error'] = f"Bash execution error: {e}"
            logger.error(result['error'])
            return result
    
    def _run_blueprint_script_python(self, sh_script: str, sh_script_dir: str,
                                      nokia_url: str, artifactory_dir: str, output_dir: str) -> Dict:
        """
        Python-based implementation of the blueprint downloader script.
        Parses the shell script to extract fileList and buildInfo, then downloads.
        """
        result = {'success': False}
        
        try:
            # Read the shell script to extract fileList and buildInfo
            with open(sh_script, 'r', encoding='utf-8', errors='ignore') as f:
                script_content = f.read()
            
            # Extract buildInfo (e.g., "26.6.0-MAIN_17605")
            build_info_match = re.search(r'buildInfo="([^"]+)"', script_content)
            if not build_info_match:
                result['error'] = "Could not extract buildInfo from script"
                return result
            build_info = build_info_match.group(1)
            logger.info(f"Extracted buildInfo: {build_info}")
            
            # Extract fileList
            file_list_match = re.search(r'fileList="([^"]+)"', script_content)
            if not file_list_match:
                result['error'] = "Could not extract fileList from script"
                return result
            file_list_raw = file_list_match.group(1)
            file_list = [f.strip() for f in file_list_raw.split(',') if f.strip()]
            logger.info(f"Found {len(file_list)} files to download")
            
            # Create downloads directory
            downloads_dir = os.path.join(sh_script_dir, 'tempDir', 'downloads')
            os.makedirs(downloads_dir, exist_ok=True)
            
            # Download each file
            success_count = 0
            fail_count = 0
            
            for file_path in file_list:
                try:
                    # Parse the file path to get directory_prefix and file_name_prefix
                    # e.g., "extensions/blueprints/nvmodels/altiplano/nv-ls-fx-mf-sf-lt"
                    directory_prefix = '/'.join(file_path.split('/')[:-1])
                    file_name_prefix = file_path.split('/')[-1]
                    
                    # Construct download URL
                    download_url = f"{nokia_url}/{artifactory_dir}/com/nokia/fnms/{directory_prefix}/{file_name_prefix}/{build_info}/{file_name_prefix}-{build_info}.zip"
                    
                    output_file = os.path.join(downloads_dir, f"{file_name_prefix}-{build_info}.zip")
                    
                    # Download with shorter timeout (connect=10s, read=30s)
                    response = self.session.get(download_url, stream=True, timeout=(10, 30), verify=False)
                    
                    if response.status_code == 200:
                        with open(output_file, 'wb') as f:
                            for chunk in response.iter_content(chunk_size=8192):
                                if chunk:
                                    f.write(chunk)
                        success_count += 1
                        logger.debug(f"{file_name_prefix}-{build_info}.zip [OK]")
                    else:
                        fail_count += 1
                        logger.warning(f"{file_name_prefix}-{build_info}.zip [Failed: {response.status_code}]")
                        
                except Exception as e:
                    fail_count += 1
                    logger.warning(f"Failed to download {file_path}: {e}")
            
            logger.info(f"Download summary: {success_count} success, {fail_count} failures")
            
            if success_count == 0:
                result['error'] = f"All downloads failed ({fail_count} files)"
                return result
            
            # Create the super zip file
            # Get device info from script name (e.g., blueprint-downloader-ls-sf-26.3-26.6.0-MAIN_17618.sh)
            script_basename = os.path.basename(sh_script)
            # Remove .sh extension first, then extract after "blueprint-downloader-"
            script_name_no_ext = script_basename.rsplit('.sh', 1)[0]
            zip_file_name_match = re.search(r'blueprint-downloader-(.+)$', script_name_no_ext)
            if zip_file_name_match:
                zip_file_name = zip_file_name_match.group(1)
            else:
                zip_file_name = f"ls-{build_info}"
            
            super_zip_name = f"downloaded-{zip_file_name}.zip"
            super_zip_path = os.path.join(sh_script_dir, super_zip_name)
            
            logger.info(f"Creating super zip: {super_zip_path}")
            
            # Create the zip with all downloaded files
            with zipfile.ZipFile(super_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(downloads_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, downloads_dir)
                        zipf.write(file_path, arcname)
            
            # Clean up temp downloads
            shutil.rmtree(os.path.join(sh_script_dir, 'tempDir'), ignore_errors=True)
            
            # Move to output directory
            final_path = os.path.join(output_dir, super_zip_name)
            if super_zip_path != final_path:
                shutil.move(super_zip_path, final_path)
            
            logger.info(f"Blueprint processing complete: {final_path}")
            result['success'] = True
            result['final_zip_path'] = final_path
            
            return result
            
        except Exception as e:
            result['error'] = f"Python blueprint processing error: {e}"
            logger.exception(result['error'])
            return result
    
    def _find_downloaded_zip(self, script_dir: str, output_dir: str) -> Optional[str]:
        """Find the generated downloaded-*.zip file and move it to output directory."""
        downloaded_patterns = [
            os.path.join(script_dir, "downloaded-*.zip"),
            os.path.join(script_dir, "downloaded-ls-*.zip"),
            os.path.join(output_dir, "downloaded-*.zip"),
        ]
        
        for pattern in downloaded_patterns:
            matches = glob.glob(pattern)
            if matches:
                final_zip = matches[0]
                # Move to output directory if not already there
                final_dest = os.path.join(output_dir, os.path.basename(final_zip))
                if final_zip != final_dest:
                    shutil.move(final_zip, final_dest)
                    final_zip = final_dest
                logger.info(f"Found downloaded zip: {final_zip}")
                return final_zip
        
        return None


def get_artifact_urls(device_type: str, 
                      shelf_type: str, 
                      sw_version: str) -> Dict[str, str]:
    """
    Convenience function to get artifact URLs without creating a downloader instance.
    
    Args:
        device_type: Device type (e.g., "FANT-F")
        shelf_type: Shelf type (e.g., "FX-4")
        sw_version: Software version (e.g., "24.9")
        
    Returns:
        Dictionary with artifact URLs
    """
    downloader = ArtifactDownloader()
    return downloader.get_all_artifact_urls(device_type, shelf_type, sw_version)


# Example usage
if __name__ == "__main__":
    # Create downloader instance
    downloader = ArtifactDownloader(download_dir="./test_artifacts")
    
    # Example: Get URLs for FANT-F, FX-4, version 24.9
    print("\n=== FANT-F / FX-4 / 24.9 ===")
    urls = downloader.get_all_artifact_urls("FANT-F", "FX-4", "24.9")
    for artifact_type, url in urls.items():
        print(f"  {artifact_type}: {url}")
    
    # Example: Get URLs for LANT-A, MF-14, version 26.3
    print("\n=== LANT-A / MF-14 / 26.3 ===")
    urls = downloader.get_all_artifact_urls("LANT-A", "MF-14", "26.3")
    for artifact_type, url in urls.items():
        print(f"  {artifact_type}: {url}")
    
    # Example: Get URLs for SFMB-A, SF-8, version 26.3
    print("\n=== SFMB-A / SF-8 / 26.3 ===")
    urls = downloader.get_all_artifact_urls("SFMB-A", "SF-8", "26.3")
    for artifact_type, url in urls.items():
        print(f"  {artifact_type}: {url}")
    
    # List supported devices
    print("\n=== Supported Devices ===")
    for device in downloader.get_supported_devices():
        print(f"  {device['device_type']} / {device['shelf_type']} ({device['family']})")
