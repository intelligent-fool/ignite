"""
IGNITE Settings Configuration
"""

import os
import json


class Settings:
    """Application settings manager"""
    
    def __init__(self):
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.config_dir = os.path.join(self.base_dir, 'config')
        self._load_settings()
    
    def _load_settings(self):
        """Load settings from configuration file"""
        config_path = os.path.join(self.config_dir, 'turnup_config.json')
        
        try:
            with open(config_path, 'r') as f:
                self.config = json.load(f)
        except FileNotFoundError:
            self.config = self._get_default_config()
            self._save_settings()
    
    def _save_settings(self):
        """Save current settings to file"""
        config_path = os.path.join(self.config_dir, 'turnup_config.json')
        os.makedirs(self.config_dir, exist_ok=True)
        
        with open(config_path, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def _get_default_config(self):
        """Get default configuration"""
        return {
            "application": {
                "name": "IGNITE",
                "version": "1.0.0",
                "debug": True
            },
            "device_defaults": {
                "ssh_port": 22,
                "ssh_timeout": 30,
                "ping_timeout": 5,
                "ping_count": 3
            },
            "factory_image": {
                "default_paths": {
                    "IHUB": "/cf3/images/",
                    "LANT-A": "/cf3/images/"
                },
                "download_servers": []
            },
            "altiplano": {
                "default_url": "",
                "artifact_base_path": "/opt/altiplano/artifacts/",
                "supported_device_types": ["IHUB", "LANT-A", "LANT-B"],
                "selenium_timeout": 60,
                "headless_mode": True
            },
            "topologies": {
                "available": [
                    "standalone",
                    "ring",
                    "mesh",
                    "dual_homing",
                    "lag_hierarchy"
                ]
            }
        }
    
    def get(self, key, default=None):
        """Get a configuration value"""
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
        
        return value if value is not None else default
    
    def set(self, key, value):
        """Set a configuration value"""
        keys = key.split('.')
        config = self.config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        self._save_settings()
    
    def reload(self):
        """Reload settings from file"""
        self._load_settings()
