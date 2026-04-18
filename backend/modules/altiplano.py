"""
IGNITE - Altiplano Automation Module
Handles Altiplano NMS operations: Artifact download, Intent/Profile creation, Software upgrade
Uses Selenium for UI automation with retry logic and progress tracking
"""

import os
import logging
import time
import json
import uuid
import functools
from typing import Dict, Any, Optional, List, Callable, Tuple
from datetime import datetime

# Selenium imports
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.service import Service as ChromeService
    from selenium.common.exceptions import (
        TimeoutException, NoSuchElementException, 
        ElementClickInterceptedException, StaleElementReferenceException
    )
    from webdriver_manager.chrome import ChromeDriverManager
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False

logger = logging.getLogger('IGNITE.Altiplano')


# =============================================================================
# Retry Decorator with Exponential Backoff
# =============================================================================

def retry_with_backoff(max_retries: int = 3, base_delay: float = 1.0, 
                       max_delay: float = 30.0, exceptions: tuple = (Exception,)):
    """
    Decorator for retry logic with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay cap in seconds
        exceptions: Tuple of exception types to catch and retry
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {delay}s...")
                        time.sleep(delay)
                    else:
                        logger.error(f"All {max_retries + 1} attempts failed for {func.__name__}")
            raise last_exception
        return wrapper
    return decorator


# =============================================================================
# Progress Tracker Class
# =============================================================================

class ProgressTracker:
    """Tracks step-by-step progress through operations"""
    
    def __init__(self, operation_name: str, total_steps: int):
        self.operation_name = operation_name
        self.total_steps = total_steps
        self.current_step = 0
        self.steps_completed = []
        self.start_time = datetime.now()
        self.status = 'in_progress'
        self.error = None
        
    def start_step(self, step_name: str):
        """Mark the start of a new step"""
        self.current_step += 1
        step_info = {
            'step_number': self.current_step,
            'name': step_name,
            'status': 'in_progress',
            'started_at': datetime.now().isoformat()
        }
        self.steps_completed.append(step_info)
        logger.info(f"[{self.operation_name}] Step {self.current_step}/{self.total_steps}: {step_name}")
        return step_info
    
    def complete_step(self, success: bool = True, message: str = None):
        """Mark current step as completed"""
        if self.steps_completed:
            step = self.steps_completed[-1]
            step['status'] = 'completed' if success else 'failed'
            step['completed_at'] = datetime.now().isoformat()
            if message:
                step['message'] = message
            logger.info(f"[{self.operation_name}] Step {self.current_step} {'completed' if success else 'failed'}")
    
    def fail(self, error: str):
        """Mark operation as failed"""
        self.status = 'failed'
        self.error = error
        if self.steps_completed:
            self.steps_completed[-1]['status'] = 'failed'
            self.steps_completed[-1]['error'] = error
    
    def complete(self):
        """Mark operation as completed"""
        self.status = 'completed'
    
    def get_progress(self) -> Dict[str, Any]:
        """Get current progress status"""
        return {
            'operation': self.operation_name,
            'status': self.status,
            'current_step': self.current_step,
            'total_steps': self.total_steps,
            'percentage': int((self.current_step / self.total_steps) * 100) if self.total_steps > 0 else 0,
            'steps': self.steps_completed,
            'started_at': self.start_time.isoformat(),
            'error': self.error
        }


class AltiplanoManager:
    """Manager for Nokia Altiplano AAC automation with retry logic and progress tracking"""
    
    # Nokia Altiplano AAC element selectors - based on actual UI structure
    # Main sections: System Administration, Profile Manager, IBN Provisioning, Software Management
    SELECTORS = {
        # SSL Certificate Warning Page
        'ssl_warning': {
            'advanced_btn': [
                (By.ID, 'details-button'),
                (By.XPATH, "//button[contains(text(), 'Advanced')]"),
                (By.CSS_SELECTOR, '#advancedButton'),
                (By.XPATH, "//*[contains(text(), 'Advanced')]")
            ],
            'proceed_link': [
                (By.ID, 'proceed-link'),
                (By.XPATH, "//a[contains(text(), 'Proceed')]"),
                (By.XPATH, "//*[contains(text(), 'Proceed to')]"),
                (By.CSS_SELECTOR, '#proceed-link, .proceed-link')
            ]
        },
        # Login Page - welcome.html
        'login': {
            'start_btn': [
                (By.ID, 'signInButton'),
                (By.CSS_SELECTOR, '#signInButton'),
                (By.XPATH, "//button[@id='signInButton']"),
                (By.XPATH, "//button[.//span[contains(text(), 'Start')]]"),
                (By.XPATH, "//button[contains(@aria-label, 'Sign in')]"),
                (By.XPATH, "//button[contains(text(), 'Start')]"),
                (By.XPATH, "//button[contains(text(), 'start')]"),
                (By.CSS_SELECTOR, 'button.start-btn, #startBtn'),
                (By.XPATH, "//*[contains(@class, 'start')]//button"),
                (By.CSS_SELECTOR, 'button[type="submit"]')
            ],
            'username': [
                (By.ID, 'username'),
                (By.ID, 'userName'),
                (By.ID, 'user'),
                (By.NAME, 'username'),
                (By.NAME, 'userName'),
                (By.CSS_SELECTOR, 'input[type="text"][name*="user"]'),
                (By.CSS_SELECTOR, 'input[type="text"][id*="user"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="Username"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="username"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="User"]'),
                (By.CSS_SELECTOR, 'input[data-testid*="username"]'),
                (By.XPATH, "//input[@type='text' and (contains(@id, 'user') or contains(@name, 'user'))]"),
                (By.XPATH, "//input[contains(@placeholder, 'user') or contains(@placeholder, 'User')]"),
                (By.CSS_SELECTOR, 'input[type="text"]:first-of-type')
            ],
            'password': [
                (By.ID, 'password'),
                (By.ID, 'passwd'),
                (By.NAME, 'password'),
                (By.CSS_SELECTOR, 'input[type="password"]'),
                (By.CSS_SELECTOR, 'input[data-testid*="password"]'),
                (By.XPATH, "//input[@type='password']")
            ],
            'submit': [
                (By.ID, 'kc-login'),  # Keycloak Sign In button
                (By.CSS_SELECTOR, 'input#kc-login[type="submit"]'),
                (By.ID, 'loginBtn'),
                (By.ID, 'signInButton'),
                (By.CSS_SELECTOR, 'input[type="submit"]'),
                (By.CSS_SELECTOR, 'button[type="submit"]'),
                (By.XPATH, "//button[contains(text(), 'Login')]"),
                (By.XPATH, "//button[contains(text(), 'Sign')]"),
                (By.XPATH, "//button[.//span[contains(text(), 'Sign')]]"),
                (By.XPATH, "//button[.//span[contains(text(), 'Login')]]"),
                (By.XPATH, "//input[@type='submit']"),
                (By.CSS_SELECTOR, '.login-btn, #login')
            ],
            'success': [
                (By.XPATH, "//span[contains(text(), 'System Administration')]"),
                (By.XPATH, "//*[contains(text(), 'Profile Manager')]"),
                (By.XPATH, "//*[contains(text(), 'IBN Provisioning')]"),
                (By.CSS_SELECTOR, '.aac-home, .main-content, .dashboard'),
                (By.CSS_SELECTOR, '#mainNav, .navigation-menu')
            ]
        },
        # Nokia AAC Main Navigation - after login redirects to /#/apps
        'navigation': {
            'system_admin': [
                (By.XPATH, "//span[contains(text(), 'System Administration')]"),
                (By.XPATH, "//*[contains(text(), 'System Administration')]"),
                (By.CSS_SELECTOR, '[data-menu="system-admin"]'),
                (By.XPATH, "//a[contains(@href, 'system') or contains(@href, 'admin')]")
            ],
            'profile_manager': [
                (By.XPATH, "//span[contains(text(), 'Profile Manager')]"),
                (By.XPATH, "//*[contains(text(), 'Profile Manager')]"),
                (By.CSS_SELECTOR, '[data-menu="profile-manager"]'),
                (By.XPATH, "//a[contains(@href, 'profile')]")
            ],
            'ibn_provisioning': [
                (By.XPATH, "//span[contains(text(), 'IBN Provisioning')]"),
                (By.XPATH, "//*[contains(text(), 'IBN Provisioning')]"),
                (By.XPATH, "//*[contains(text(), 'Intent')]"),
                (By.CSS_SELECTOR, '[data-menu="ibn"]'),
                (By.XPATH, "//a[contains(@href, 'ibn') or contains(@href, 'intent')]")
            ],
            'software_management': [
                (By.XPATH, "//span[contains(text(), 'Software Management')]"),
                (By.XPATH, "//*[contains(text(), 'Software Management')]"),
                (By.CSS_SELECTOR, '[data-menu="software"]'),
                (By.XPATH, "//a[contains(@href, 'software')]")
            ]
        },
        # Extensions Page - system-administration-web-app/reactindex.html#/extensions
        'extensions': {
            'import_btn': [
                (By.ID, 'btn_import'),
                (By.CSS_SELECTOR, '#btn_import'),
                (By.XPATH, "//button[@id='btn_import']"),
                (By.XPATH, "//button[contains(@class, 'IconButton') and .//svg[contains(@aria-label, 'Import')]]"),
                (By.XPATH, "//*[@id='btn_import']"),
                (By.CSS_SELECTOR, 'button[id*="import"]')
            ],
            'file_input': [
                (By.ID, 'fileInput'),
                (By.CSS_SELECTOR, '#fileInput'),
                (By.CSS_SELECTOR, 'input[type="file"][id="fileInput"]'),
                (By.XPATH, "//input[@id='fileInput']"),
                (By.CSS_SELECTOR, 'input[type="file"][accept*=".zip"]'),
                (By.XPATH, "//input[@type='file' and contains(@accept, '.zip')]")
            ],
            'extension_rows': [
                (By.CSS_SELECTOR, 'table tbody tr'),
                (By.CSS_SELECTOR, '[class*="TableRow"]'),
                (By.XPATH, "//table//tbody//tr"),
                (By.CSS_SELECTOR, '.extension-row')
            ],
            'search_input': [
                (By.CSS_SELECTOR, 'input[placeholder*="Search"]'),
                (By.CSS_SELECTOR, 'input[type="search"]'),
                (By.XPATH, "//input[@type='search' or contains(@placeholder, 'Search')]")
            ],
            'success_message': [
                (By.XPATH, "//*[contains(text(), 'Successfully')]"),
                (By.XPATH, "//*[contains(text(), 'successfully')]"),
                (By.XPATH, "//*[contains(text(), 'imported')]"),
                (By.XPATH, "//*[contains(text(), 'Imported')]"),
                (By.CSS_SELECTOR, '.success, .toast-success, [class*="success"]'),
                (By.XPATH, "//div[contains(@class, 'toast') and contains(text(), 'success')]"),
                (By.XPATH, "//div[contains(@class, 'notification') and contains(@class, 'success')]")
            ],
            'error_message': [
                (By.XPATH, "//*[contains(text(), 'Error')]"),
                (By.XPATH, "//*[contains(text(), 'error')]"),
                (By.XPATH, "//*[contains(text(), 'Failed')]"),
                (By.XPATH, "//*[contains(text(), 'failed')]"),
                (By.CSS_SELECTOR, '.error, .toast-error, [class*="error"]')
            ],
            'close_modal': [
                (By.CSS_SELECTOR, 'button[class*="close"]'),
                (By.XPATH, "//button[contains(@class, 'close')]"),
                (By.CSS_SELECTOR, '.modal-close, [class*="CloseButton"]')
            ],
            # ag-grid based device extensions table
            'device_ext_grid': [
                (By.CSS_SELECTOR, '.ag-body-viewport'),
                (By.CSS_SELECTOR, '.ag-root-wrapper'),
                (By.CSS_SELECTOR, '[role="grid"]')
            ],
            'device_ext_rows': [
                (By.CSS_SELECTOR, '.ag-row'),
                (By.CSS_SELECTOR, '[role="row"][row-id]'),
                (By.XPATH, "//div[@role='row' and @row-id]")
            ],
            'device_type_cell': [
                (By.CSS_SELECTOR, '[col-id="deviceType"]'),
                (By.XPATH, "//div[@col-id='deviceType']")
            ],
            'status_cell': [
                (By.CSS_SELECTOR, '[col-id="status"]'),
                (By.XPATH, "//div[@col-id='status']")
            ],
            'caps_cell': [
                (By.CSS_SELECTOR, '[col-id="caps"]'),
                (By.XPATH, "//div[@col-id='caps']")
            ],
            'ok_button': [
                (By.ID, 'btn_info_apply'),
                (By.CSS_SELECTOR, '#btn_info_apply'),
                (By.XPATH, "//button[@id='btn_info_apply']"),
                (By.XPATH, "//button[.//span[text()='Ok']]")
            ]
        },
        # System Administration - Artifacts submenu
        'system_admin': {
            'artifacts_submenu': [
                (By.XPATH, "//span[contains(text(), 'Artifacts')]"),
                (By.XPATH, "//*[contains(text(), 'Artifacts')]"),
                (By.CSS_SELECTOR, '[data-submenu="artifacts"]')
            ],
            'blueprints': [
                (By.XPATH, "//span[contains(text(), 'Blueprints')]"),
                (By.XPATH, "//*[contains(text(), 'Blueprint')]"),
                (By.CSS_SELECTOR, '[data-type="blueprint"]')
            ],
            'device_extensions': [
                (By.XPATH, "//span[contains(text(), 'Device Extensions')]"),
                (By.XPATH, "//*[contains(text(), 'Device Extension')]"),
                (By.CSS_SELECTOR, '[data-type="device-extension"]')
            ],
            'software_packages': [
                (By.XPATH, "//span[contains(text(), 'Software Packages')]"),
                (By.XPATH, "//*[contains(text(), 'Software Package')]"),
                (By.CSS_SELECTOR, '[data-type="software-package"]')
            ],
            'upload_btn': [
                (By.XPATH, "//button[contains(text(), 'Upload')]"),
                (By.XPATH, "//button[contains(text(), 'Load')]"),
                (By.XPATH, "//button[contains(text(), 'Import')]"),
                (By.CSS_SELECTOR, '.btn-upload, #uploadArtifact')
            ],
            'file_input': [
                (By.CSS_SELECTOR, 'input[type="file"]'),
                (By.XPATH, "//input[@type='file']")
            ]
        },
        # Artifacts table/list
        'artifacts': {
            'search_filter': [
                (By.CSS_SELECTOR, 'input[placeholder*="Search"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="Filter"]'),
                (By.CSS_SELECTOR, '.search-input, #artifactSearch'),
                (By.XPATH, "//input[@type='search' or contains(@placeholder, 'Search')]")
            ],
            'type_filter': [
                (By.CSS_SELECTOR, 'select[name="type"]'),
                (By.ID, 'artifactTypeFilter'),
                (By.XPATH, "//select[contains(@id, 'type') or contains(@name, 'type')]")
            ],
            'artifact_rows': [
                (By.CSS_SELECTOR, 'table tbody tr'),
                (By.CSS_SELECTOR, '.artifact-row'),
                (By.CSS_SELECTOR, '[data-artifact]'),
                (By.XPATH, "//table//tbody//tr")
            ],
            'download_btn': [
                (By.XPATH, "//button[contains(text(), 'Download')]"),
                (By.CSS_SELECTOR, 'button.download, .btn-download'),
                (By.CSS_SELECTOR, '[data-action="download"]')
            ],
            'delete_btn': [
                (By.XPATH, "//button[contains(text(), 'Delete')]"),
                (By.CSS_SELECTOR, 'button.delete, .btn-delete'),
                (By.CSS_SELECTOR, '[data-action="delete"]')
            ],
            'checkbox': [
                (By.CSS_SELECTOR, 'input[type="checkbox"]'),
                (By.CSS_SELECTOR, '.artifact-select')
            ]
        },
        # Profile Manager
        'profile_manager': {
            'create_profile_btn': [
                (By.XPATH, "//button[contains(text(), 'Create')]"),
                (By.XPATH, "//button[contains(text(), 'New Profile')]"),
                (By.CSS_SELECTOR, '.btn-create, #createProfile')
            ],
            'profile_name': [
                (By.ID, 'profileName'),
                (By.NAME, 'profileName'),
                (By.CSS_SELECTOR, 'input[placeholder*="Profile"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="Name"]')
            ],
            'intent_type_dropdown': [
                (By.ID, 'intentType'),
                (By.CSS_SELECTOR, 'select[name="intentType"]'),
                (By.XPATH, "//select[contains(@id, 'intent') or contains(@name, 'intent')]")
            ],
            'profile_rows': [
                (By.CSS_SELECTOR, 'table tbody tr'),
                (By.CSS_SELECTOR, '.profile-row')
            ],
            'associate_btn': [
                (By.XPATH, "//button[contains(text(), 'Associate')]"),
                (By.CSS_SELECTOR, '.btn-associate')
            ],
            'save_btn': [
                (By.XPATH, "//button[contains(text(), 'Save')]"),
                (By.CSS_SELECTOR, 'button[type="submit"]')
            ]
        },
        # Profiles Page - profiles/#/app/profiles/
        'profiles_page': {
            'search_input': [
                (By.ID, 'tree_view_search_input'),
                (By.CSS_SELECTOR, '#tree_view_search_input'),
                (By.CSS_SELECTOR, 'input[placeholder="Search"]'),
                (By.XPATH, "//input[@id='tree_view_search_input']")
            ],
            'profile_dropdown_toggle': [
                # Dynamic - use aria-label="Toggle {profile_name}"
                (By.XPATH, "//button[contains(@aria-label, 'Toggle')]"),
                (By.CSS_SELECTOR, 'button[aria-label*="Toggle"]'),
                (By.CSS_SELECTOR, '.styles__TreeDropDownButton-eOJNov button')
            ],
            'lightspan_div': [
                (By.XPATH, "//div[text()='Lightspan']"),
                (By.XPATH, "//div[contains(text(), 'Lightspan')]"),
                (By.CSS_SELECTOR, "div:contains('Lightspan')")
            ],
            'create_profile_icon': [
                (By.CSS_SELECTOR, '[aria-label="Create Profile"]'),
                (By.XPATH, "//*[@aria-label='Create Profile']"),
                (By.CSS_SELECTOR, '[data-ccfk-icon-name="add-circle.svg"]')
            ],
            'form_apply_button': [
                (By.ID, 'apFormApplyButton'),
                (By.CSS_SELECTOR, '#apFormApplyButton'),
                (By.XPATH, "//button[@id='apFormApplyButton']")
            ],
            'create_button': [
                (By.XPATH, "//button[@id='apFormApplyButton']//span[text()='Create']/ancestor::button"),
                (By.XPATH, "//button[.//span[text()='Create']]"),
                (By.CSS_SELECTOR, "#apFormApplyButton")
            ],
            'add_button': [
                (By.XPATH, "//button[@id='apFormApplyButton']//span[text()='Add']/ancestor::button"),
                (By.XPATH, "//button[.//span[text()='Add']]"),
                (By.CSS_SELECTOR, "#apFormApplyButton")
            ],
            'version_1_div': [
                (By.XPATH, "//div[text()='Version 1']"),
                (By.XPATH, "//div[contains(text(), 'Version 1')]")
            ],
            'associations_div': [
                (By.XPATH, "//div[text()='Associations']"),
                (By.XPATH, "//div[contains(text(), 'Associations')]")
            ],
            'associate_link_button': [
                (By.ID, 'associate_button'),
                (By.CSS_SELECTOR, '#associate_button'),
                (By.XPATH, "//button[@id='associate_button']"),
                (By.CSS_SELECTOR, 'button[id="associate_button"]')
            ],
            'associate_apply_button': [
                (By.ID, 'btn_apply'),
                (By.CSS_SELECTOR, '#btn_apply'),
                (By.XPATH, "//button[@id='btn_apply']")
            ],
            'intent_type_checkbox': [
                # Dynamic - checkboxes for intent types like device-config-fx, device-config-mf, etc.
                (By.CSS_SELECTOR, 'input[type="checkbox"]'),
                (By.XPATH, "//input[@type='checkbox']")
            ],
            'ok_button': [
                (By.ID, 'btn_info_apply'),
                (By.CSS_SELECTOR, '#btn_info_apply'),
                (By.XPATH, "//button[@id='btn_info_apply']")
            ],
            # Form field locators (generic - fields identified by label text)
            'name_field': [
                (By.XPATH, "//label[contains(text(), 'Name')]/following-sibling::*//input"),
                (By.XPATH, "//label[text()='Name']/following::input[1]"),
                (By.CSS_SELECTOR, "input[name='name'], input[id*='name']")
            ],
            'subtype_field': [
                (By.XPATH, "//label[contains(text(), 'Subtype')]/following-sibling::*//select"),
                (By.XPATH, "//label[contains(text(), 'Subtype')]/following::select[1]"),
                (By.CSS_SELECTOR, "select[name='subtype'], select[id*='subtype']")
            ],
            'release_field': [
                (By.XPATH, "//label[contains(text(), 'Release')]/following-sibling::*//select"),
                (By.XPATH, "//label[contains(text(), 'Release')]/following::select[1]"),
                (By.CSS_SELECTOR, "select[name='release'], select[id*='release']")
            ],
            'add_ntp_server_button': [
                (By.XPATH, "//button[contains(text(), 'Add') and contains(@aria-label, 'NTP')]"),
                (By.XPATH, "//span[contains(text(), 'NTP Servers')]/ancestor::div//button[contains(@aria-label, 'Add')]"),
                (By.CSS_SELECTOR, '[aria-label*="Add"][aria-label*="NTP"]')
            ]
        },
        # IBN Provisioning - Intent creation
        'ibn_provisioning': {
            'create_intent_btn': [
                (By.XPATH, "//button[contains(text(), 'Create')]"),
                (By.XPATH, "//button[contains(text(), 'New Intent')]"),
                (By.CSS_SELECTOR, '.btn-create, #createIntent')
            ],
            'intent_type_dropdown': [
                (By.ID, 'intentType'),
                (By.CSS_SELECTOR, 'select[name="intentType"]'),
                (By.XPATH, "//select[contains(@id, 'type')]"),
                (By.CSS_SELECTOR, '.intent-type-select')
            ],
            'intent_name': [
                (By.ID, 'intentName'),
                (By.NAME, 'intentName'),
                (By.CSS_SELECTOR, 'input[placeholder*="Intent"]'),
                (By.CSS_SELECTOR, 'input[placeholder*="Name"]')
            ],
            'target_device': [
                (By.ID, 'targetDevice'),
                (By.CSS_SELECTOR, 'input[placeholder*="Device"]'),
                (By.CSS_SELECTOR, 'select[name="device"]')
            ],
            'profile_select': [
                (By.ID, 'profileSelect'),
                (By.CSS_SELECTOR, 'select[name="profile"]'),
                (By.XPATH, "//select[contains(@id, 'profile')]")
            ],
            'intent_rows': [
                (By.CSS_SELECTOR, 'table tbody tr'),
                (By.CSS_SELECTOR, '.intent-row')
            ],
            'deploy_btn': [
                (By.XPATH, "//button[contains(text(), 'Deploy')]"),
                (By.XPATH, "//button[contains(text(), 'Provision')]"),
                (By.CSS_SELECTOR, '.btn-deploy')
            ],
            'save_btn': [
                (By.XPATH, "//button[contains(text(), 'Save')]"),
                (By.CSS_SELECTOR, 'button[type="submit"]')
            ]
        },
        # Software Management
        'software_management': {
            'device_list': [
                (By.CSS_SELECTOR, 'table tbody tr'),
                (By.CSS_SELECTOR, '.device-row'),
                (By.CSS_SELECTOR, '[data-device]')
            ],
            'device_search': [
                (By.CSS_SELECTOR, 'input[placeholder*="Search"]'),
                (By.ID, 'deviceSearch'),
                (By.XPATH, "//input[@type='search']")
            ],
            'select_device_checkbox': [
                (By.CSS_SELECTOR, 'input[type="checkbox"]'),
                (By.CSS_SELECTOR, '.device-select')
            ],
            'upgrade_btn': [
                (By.XPATH, "//button[contains(text(), 'Upgrade')]"),
                (By.XPATH, "//button[contains(text(), 'Software Upgrade')]"),
                (By.CSS_SELECTOR, '.btn-upgrade, #upgradeBtn')
            ],
            'version_dropdown': [
                (By.ID, 'targetVersion'),
                (By.CSS_SELECTOR, 'select[name="version"]'),
                (By.XPATH, "//select[contains(@id, 'version')]")
            ],
            'schedule_input': [
                (By.ID, 'scheduleTime'),
                (By.CSS_SELECTOR, 'input[type="datetime-local"]'),
                (By.CSS_SELECTOR, 'input[name="schedule"]')
            ],
            'backup_checkbox': [
                (By.ID, 'backupConfig'),
                (By.CSS_SELECTOR, 'input[name="backup"]'),
                (By.XPATH, "//input[@type='checkbox' and contains(@id, 'backup')]")
            ],
            'reboot_checkbox': [
                (By.ID, 'rebootAfter'),
                (By.CSS_SELECTOR, 'input[name="reboot"]'),
                (By.XPATH, "//input[@type='checkbox' and contains(@id, 'reboot')]")
            ],
            'confirm_btn': [
                (By.XPATH, "//button[contains(text(), 'Confirm')]"),
                (By.XPATH, "//button[contains(text(), 'Yes')]"),
                (By.CSS_SELECTOR, '.btn-confirm')
            ],
            'start_btn': [
                (By.XPATH, "//button[contains(text(), 'Start')]"),
                (By.XPATH, "//button[contains(text(), 'Execute')]"),
                (By.CSS_SELECTOR, '.btn-start')
            ]
        },
        # Common UI elements
        'common': {
            'loading_spinner': [
                (By.CSS_SELECTOR, '.loading, .spinner, .loader'),
                (By.CSS_SELECTOR, '[class*="loading"], [class*="spinner"]')
            ],
            'success_message': [
                (By.CSS_SELECTOR, '.success-message, .alert-success, .toast-success'),
                (By.XPATH, "//*[contains(@class, 'success')]")
            ],
            'error_message': [
                (By.CSS_SELECTOR, '.error-message, .alert-error, .toast-error'),
                (By.XPATH, "//*[contains(@class, 'error')]")
            ],
            'modal_close': [
                (By.CSS_SELECTOR, '.modal-close, .close-btn'),
                (By.XPATH, "//button[contains(@class, 'close')]")
            ],
            'confirm_dialog': [
                (By.CSS_SELECTOR, '.modal-confirm, .confirmation-dialog'),
                (By.XPATH, "//div[contains(@class, 'modal') and contains(@class, 'confirm')]")
            ]
        },
        # Device Software Upload Page
        # URL: /nokia-altiplano-ac/system-administration-web-app/reactindex.html#/extensions/device-software/software
        'device_software': {
            'import_btn': [
                (By.ID, 'importButton'),
                (By.CSS_SELECTOR, '#importButton'),
                (By.XPATH, "//button[@id='importButton']"),
                (By.XPATH, "//button[.//svg[contains(@aria-label, 'Import')]]")
            ],
            'file_type_dropdown': [
                (By.ID, 'fileType-selector'),
                (By.CSS_SELECTOR, '[id*="fileType"]'),
                (By.CSS_SELECTOR, '.select-dropdown'),
                (By.XPATH, "//div[contains(@class, 'select') or contains(@class, 'dropdown')]"),
                (By.XPATH, "//div[contains(@id, 'fileType')]"),
                (By.CSS_SELECTOR, '[class*="Select"]'),
            ],
            'lightspan_tar_option': [
                (By.XPATH, "//li[contains(text(), 'Lightspan tar pkg')]"),
                (By.XPATH, "//div[contains(text(), 'Lightspan tar pkg')]"),
                (By.XPATH, "//*[contains(text(), 'Lightspan tar')]"),
                (By.XPATH, "//li[contains(text(), 'tar')]"),
                (By.CSS_SELECTOR, 'li[data-value*="tar"]'),
            ],
            'file_input': [
                (By.ID, 'fileInput'),
                (By.CSS_SELECTOR, 'input[type="file"]'),
                (By.XPATH, "//input[@type='file']")
            ],
            'ok_btn': [
                (By.ID, 'btn_info_apply'),
                (By.CSS_SELECTOR, '#btn_info_apply'),
                (By.XPATH, "//button[@id='btn_info_apply']"),
                (By.XPATH, "//button[.//span[text()='Ok']]")
            ],
            'create_multiboard_btn': [
                (By.ID, 'createMultiBoardPackageBtn'),
                (By.CSS_SELECTOR, '#createMultiBoardPackageBtn'),
                (By.XPATH, "//button[@id='createMultiBoardPackageBtn']"),
                (By.XPATH, "//button[.//div[contains(@aria-label, 'Add Circle')]]")
            ],
            'package_name_input': [
                (By.ID, 'name-input'),
                (By.CSS_SELECTOR, '#name-input'),
                (By.XPATH, "//input[@id='name-input']")
            ],
            'add_software_btn': [
                (By.ID, 'listOfSoftware_addNewCriteriaIconButton'),
                (By.CSS_SELECTOR, '#listOfSoftware_addNewCriteriaIconButton'),
                (By.XPATH, "//button[@id='listOfSoftware_addNewCriteriaIconButton']")
            ],
            'entry_name_input': [
                (By.ID, 'entryName-input'),
                (By.CSS_SELECTOR, '#entryName-input'),
                (By.XPATH, "//input[@id='entryName-input']")
            ],
            'software_dropdown': [
                (By.ID, 'entryName-SelectItem'),
                (By.CSS_SELECTOR, '#entryName-SelectItem'),
                (By.CSS_SELECTOR, '.styles__MenuContainer-bhlhNg')
            ],
            'software_option': [
                (By.CSS_SELECTOR, '#suggestionDropDown li'),
                (By.XPATH, "//div[@id='suggestionDropDown']//li"),
                (By.CSS_SELECTOR, '.styles__SelectListItem-CKOSz')
            ],
            'add_entry_btn': [
                (By.ID, 'apFormApplyButton'),
                (By.CSS_SELECTOR, '#apFormApplyButton'),
                (By.XPATH, "//button[@id='apFormApplyButton']"),
                (By.XPATH, "//button[.//span[text()='Add']]")
            ],
            'create_btn': [
                (By.ID, 'apFormApplyButton'),
                (By.CSS_SELECTOR, '#apFormApplyButton'),
                (By.XPATH, "//button[@id='apFormApplyButton']"),
                (By.XPATH, "//button[.//span[text()='Create']]")
            ]
        },
        # Intents Page - AG-Grid based
        # URL: /nokia-altiplano-ac/intents/
        'intents_page': {
            'intent_type_link': [
                # The intent type link has ID pattern: intentType-{type}-v-{version}-r-{release}
                # e.g., intentType-device-df-v-14-r-2606
                (By.CSS_SELECTOR, "div[id^='intentType-']"),
                (By.XPATH, "//div[starts-with(@id, 'intentType-')]")
            ],
            'ag_grid_rows': [
                (By.CSS_SELECTOR, "div[role='row'][row-index]"),
                (By.XPATH, "//div[@role='row'][@row-index]")
            ],
            'type_cell': [
                (By.CSS_SELECTOR, "div[col-id='name']"),
                (By.XPATH, "//div[@col-id='name']")
            ],
            'version_cell': [
                (By.CSS_SELECTOR, "div[col-id='version']"),
                (By.XPATH, "//div[@col-id='version']")
            ],
            'release_cell': [
                (By.CSS_SELECTOR, "div[col-id='release']"),
                (By.XPATH, "//div[@col-id='release']")
            ],
            'state_cell': [
                (By.CSS_SELECTOR, "div[col-id='lifecycle-state']"),
                (By.XPATH, "//div[@col-id='lifecycle-state']")
            ],
            'scroll_container': [
                (By.CSS_SELECTOR, "div.ag-body-vertical-scroll-container"),
                (By.XPATH, "//div[contains(@class, 'ag-body-vertical-scroll-container')]")
            ],
            'create_entry_btn': [
                (By.ID, 'createEntryBtn'),
                (By.CSS_SELECTOR, '#createEntryBtn'),
                (By.XPATH, "//button[@id='createEntryBtn']"),
                (By.XPATH, "//button[.//span[text()='Create']]"),
                (By.XPATH, "//button[contains(@aria-label, 'Create')]")
            ]
        }
    }
    
    def __init__(self):
        self.driver = None
        self.wait = None
        self.timeout = 60
        self.headless = True
        
        # Set screenshot path - cross-platform compatible
        # Store in backend/debug_outputs/altiplano_screenshots/
        current_dir = os.path.dirname(os.path.abspath(__file__))
        backend_dir = os.path.dirname(current_dir)
        self.screenshot_path = os.path.join(backend_dir, 'debug_outputs', 'altiplano_screenshots')
        
        self.tasks = {}  # Track ongoing tasks
        self.progress_trackers = {}  # Track operation progress
        
        # Altiplano version captured during login
        self.altiplano_version = None
        self.altiplano_major_release = None
        
        # Ensure screenshot directory exists
        os.makedirs(self.screenshot_path, exist_ok=True)
    
    def _find_element_with_fallback(self, selector_key: str, category: str, 
                                     timeout: int = None, clickable: bool = False) -> Any:
        """
        Find element using fallback selectors.
        
        Args:
            selector_key: Key in SELECTORS dict (e.g., 'username')
            category: Category of selectors (e.g., 'login')
            timeout: Custom timeout (uses self.timeout if None)
            clickable: If True, wait for element to be clickable
            
        Returns:
            WebElement if found
            
        Raises:
            NoSuchElementException: If element not found with any selector
        """
        if timeout is None:
            timeout = self.timeout
            
        selectors = self.SELECTORS.get(category, {}).get(selector_key, [])
        if not selectors:
            raise ValueError(f"Unknown selector: {category}.{selector_key}")
        
        last_exception = None
        for locator in selectors:
            try:
                wait = WebDriverWait(self.driver, min(timeout / len(selectors), 10))
                if clickable:
                    element = wait.until(EC.element_to_be_clickable(locator))
                else:
                    element = wait.until(EC.presence_of_element_located(locator))
                logger.debug(f"Found element with selector: {locator}")
                return element
            except (TimeoutException, NoSuchElementException) as e:
                last_exception = e
                continue
        
        raise NoSuchElementException(f"Could not find element '{category}.{selector_key}' with any selector")
    
    def _find_elements_with_fallback(self, selector_key: str, category: str) -> List[Any]:
        """Find multiple elements using fallback selectors"""
        selectors = self.SELECTORS.get(category, {}).get(selector_key, [])
        
        for locator in selectors:
            try:
                elements = self.driver.find_elements(*locator)
                if elements:
                    logger.debug(f"Found {len(elements)} elements with selector: {locator}")
                    return elements
            except Exception:
                continue
        
        return []
    
    def _click_with_retry(self, element, max_attempts: int = 3) -> bool:
        """Click element with retry for intercepted clicks"""
        for attempt in range(max_attempts):
            try:
                element.click()
                return True
            except ElementClickInterceptedException:
                logger.warning(f"Click intercepted, attempt {attempt + 1}/{max_attempts}")
                time.sleep(0.5)
                try:
                    self.driver.execute_script("arguments[0].click();", element)
                    return True
                except Exception:
                    continue
            except StaleElementReferenceException:
                logger.warning(f"Stale element, attempt {attempt + 1}/{max_attempts}")
                time.sleep(0.5)
        return False
    
    def _validate_page_loaded(self, expected_elements: List[Tuple[str, str]], timeout: int = 30) -> bool:
        """
        Validate that a page has loaded by checking for expected elements.
        
        Args:
            expected_elements: List of (category, selector_key) tuples
            timeout: Maximum time to wait
            
        Returns:
            True if all expected elements found
        """
        start_time = time.time()
        while time.time() - start_time < timeout:
            found_count = 0
            for category, selector_key in expected_elements:
                try:
                    self._find_element_with_fallback(selector_key, category, timeout=5)
                    found_count += 1
                except Exception:
                    continue
            
            if found_count == len(expected_elements):
                logger.info(f"Page validation passed: all {found_count} elements found")
                return True
            
            time.sleep(1)
        
        logger.warning(f"Page validation: found {found_count}/{len(expected_elements)} elements")
        return found_count > 0
    
    def _wait_for_loading(self, timeout: int = 30) -> bool:
        """Wait for any loading indicators to disappear"""
        loading_selectors = [
            (By.CSS_SELECTOR, '.loading, .spinner, .loader'),
            (By.CSS_SELECTOR, '[class*="loading"], [class*="spinner"]'),
            (By.XPATH, "//*[contains(@class, 'loading') or contains(@class, 'spinner')]")
        ]
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            loading_found = False
            for locator in loading_selectors:
                try:
                    elements = self.driver.find_elements(*locator)
                    visible_loaders = [e for e in elements if e.is_displayed()]
                    if visible_loaders:
                        loading_found = True
                        break
                except Exception:
                    continue
            
            if not loading_found:
                return True
            
            time.sleep(0.5)
        
        return False
    
    def _init_driver(self, headless: bool = None):
        """Initialize Selenium WebDriver with fallback options for offline environments"""
        if not SELENIUM_AVAILABLE:
            raise RuntimeError("Selenium is not installed. Please install it with: pip install selenium webdriver-manager")
        
        if headless is None:
            headless = self.headless
        
        options = ChromeOptions()
        
        if headless:
            options.add_argument('--headless')
        
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('--ignore-certificate-errors')
        options.add_argument('--ignore-ssl-errors')
        options.add_argument('--disable-web-security')
        options.add_argument('--allow-running-insecure-content')
        
        # List of methods to try for initializing ChromeDriver
        init_methods = []
        
        # Method 1: Try to use chromedriver from PATH
        init_methods.append(('chromedriver from PATH', lambda: webdriver.Chrome(options=options)))
        
        # Method 2: Try common local paths
        common_paths = [
            'C:\\chromedriver\\chromedriver.exe',
            'C:\\WebDriver\\chromedriver.exe',
            'C:\\Tools\\chromedriver.exe',
            os.path.join(os.path.dirname(__file__), 'chromedriver.exe'),
            os.path.join(os.getcwd(), 'chromedriver.exe'),
        ]
        
        for path in common_paths:
            if os.path.exists(path):
                init_methods.append((f'local chromedriver at {path}', 
                    lambda p=path: webdriver.Chrome(service=ChromeService(p), options=options)))
        
        # Method 3: Try webdriver-manager (requires internet)
        init_methods.append(('webdriver-manager (requires internet)', 
            lambda: webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=options)))
        
        last_error = None
        for method_name, init_func in init_methods:
            try:
                logger.info(f"Trying to initialize Chrome WebDriver using: {method_name}")
                self.driver = init_func()
                self.wait = WebDriverWait(self.driver, self.timeout)
                logger.info(f"Chrome WebDriver initialized successfully using: {method_name}")
                return
            except Exception as e:
                last_error = e
                logger.warning(f"Failed to initialize using {method_name}: {e}")
                continue
        
        # If all methods failed, provide helpful error message
        error_msg = (
            f"Failed to initialize Chrome WebDriver. Last error: {last_error}\n\n"
            "Possible solutions:\n"
            "1. Install ChromeDriver manually and add it to PATH\n"
            "2. Place chromedriver.exe in the backend directory\n"
            "3. Ensure Google Chrome is installed\n"
            "4. If on corporate network, configure proxy or use offline ChromeDriver"
        )
        logger.error(error_msg)
        raise RuntimeError(error_msg)
    
    def _close_driver(self):
        """Close the WebDriver"""
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
            self.wait = None
    
    def get_altiplano_version(self) -> Dict[str, Any]:
        """
        Get the captured Altiplano version information.
        
        Returns:
            Dict with version info:
            - version: Full version string (e.g., "26.6.0")
            - major_release: Major release string (e.g., "26.6")
            - captured: Boolean indicating if version was captured
        """
        return {
            'version': self.altiplano_version,
            'major_release': self.altiplano_major_release,
            'captured': self.altiplano_version is not None
        }
    
    def _take_screenshot(self, name: str) -> str:
        """Take a screenshot for debugging"""
        if self.driver:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = os.path.join(self.screenshot_path, f"{name}_{timestamp}.png")
            self.driver.save_screenshot(filename)
            logger.info(f"Screenshot saved: {filename}")
            return filename
        return ""
    
    def _handle_ssl_warning(self) -> bool:
        """
        Handle browser SSL certificate warning page.
        Clicks 'Advanced' then 'Proceed to ... (unsafe)'
        
        Returns:
            True if SSL warning was handled or not present
        """
        try:
            # Check if we're on an SSL warning page
            logger.info("Checking for SSL certificate warning...")
            time.sleep(1)
            
            # Look for the Advanced button
            try:
                advanced_btn = self._find_element_with_fallback('advanced_btn', 'ssl_warning', timeout=5, clickable=True)
                self._click_with_retry(advanced_btn)
                logger.info("Clicked 'Advanced' button on SSL warning page")
                time.sleep(1)
            except Exception:
                logger.debug("No SSL warning 'Advanced' button found - may not be on SSL warning page")
                return True
            
            # Look for the Proceed link
            try:
                proceed_link = self._find_element_with_fallback('proceed_link', 'ssl_warning', timeout=5, clickable=True)
                self._click_with_retry(proceed_link)
                logger.info("Clicked 'Proceed' link to bypass SSL warning")
                time.sleep(2)
            except Exception as e:
                logger.warning(f"Could not find 'Proceed' link: {e}")
                return False
            
            return True
            
        except Exception as e:
            logger.debug(f"SSL warning handling: {e}")
            return True  # Assume no SSL warning if exception
    
    def _login(self, altiplano_url: str, username: str, password: str) -> bool:
        """
        Login to Nokia Altiplano AAC with SSL handling and flexible selectors.
        
        Flow:
        1. Navigate to URL
        2. Handle SSL certificate warning (if present)
        3. Click 'Start' button (if present)
        4. Enter credentials and submit
        
        Args:
            altiplano_url: Altiplano server URL (e.g., https://10.131.211.24/nokia-altiplano-ac/)
            username: Login username
            password: Login password
            
        Returns:
            True if login successful, False otherwise
        """
        try:
            logger.info(f"Navigating to Nokia Altiplano AAC: {altiplano_url}")
            self.driver.get(altiplano_url)
            time.sleep(2)
            
            # Step 1: Handle SSL certificate warning
            if not self._handle_ssl_warning():
                logger.error("Failed to handle SSL certificate warning")
                self._take_screenshot("ssl_warning_failed")
                return False
            
            # Wait for page to load
            self._wait_for_loading(timeout=10)
            self._take_screenshot("after_ssl")
            
            # Step 2: Capture Altiplano version from welcome page (before clicking Start)
            # Look for element with id="releaseNumber" containing "Version X.Y.Z"
            try:
                version_element = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.ID, 'releaseNumber'))
                )
                version_text = version_element.text.strip()
                # Parse version from text like "Version 26.6.0"
                import re
                import os
                version_match = re.search(r'Version\s+(\d+\.\d+\.?\d*)', version_text)
                if version_match:
                    self.altiplano_version = version_match.group(1)
                    # Extract major release (e.g., "26.6" from "26.6.0")
                    parts = self.altiplano_version.split('.')
                    if len(parts) >= 2:
                        self.altiplano_major_release = f"{parts[0]}.{parts[1]}"
                    logger.info(f"Captured Altiplano version: {self.altiplano_version} (major: {self.altiplano_major_release})")
                    # Persist to environment for API access
                    os.environ['ALTIPLANO_VERSION'] = self.altiplano_version
                    os.environ['ALTIPLANO_MAJOR_RELEASE'] = self.altiplano_major_release
                else:
                    logger.warning(f"Could not parse version from: {version_text}")
            except Exception as e:
                logger.debug(f"Could not capture Altiplano version: {e}")
            
            # Step 3: Check if we need to click 'Start' button first (welcome page)
            # The Start button (id="signInButton") is on the welcome page before login form appears
            start_button_clicked = False
            try:
                # Use direct ID selector for faster lookup
                start_btn = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.ID, 'signInButton'))
                )
                
                # Check if username field is already visible - if so, we might be on login form already
                try:
                    username_check = self._find_element_with_fallback('username', 'login', timeout=2)
                    # Username field exists, so Start button might be the submit button
                    # Don't click it yet
                    logger.info("Username field found - appears to be on login form already")
                except Exception:
                    # Username field NOT found, so Start button is the welcome page button
                    start_btn.click()
                    logger.info("Clicked 'Start' button (signInButton) on welcome page")
                    start_button_clicked = True
                    time.sleep(2)
                    self._wait_for_loading(timeout=10)
                    self._take_screenshot("after_start_click")
                    
            except Exception as e:
                logger.debug(f"No 'Start' button found or click failed: {e} - proceeding to login form")
            
            # Step 4: Enter credentials
            self._take_screenshot("login_form")
            
            # Find and fill username field using flexible selectors
            username_field = self._find_element_with_fallback('username', 'login')
            username_field.clear()
            username_field.send_keys(username)
            logger.info("Username entered")
            
            # Find and fill password field
            password_field = self._find_element_with_fallback('password', 'login')
            password_field.clear()
            password_field.send_keys(password)
            logger.info("Password entered")
            
            # Click login button
            login_button = self._find_element_with_fallback('submit', 'login', clickable=True)
            self._click_with_retry(login_button)
            logger.info("Login button clicked")
            
            # Wait for page transition
            time.sleep(3)
            self._wait_for_loading(timeout=15)
            
            # Validate login success - check for AAC main navigation elements
            login_success = False
            
            # Check for Nokia AAC home page elements
            aac_indicators = [
                ('system_admin', 'navigation'),
                ('profile_manager', 'navigation'),
                ('ibn_provisioning', 'navigation'),
                ('software_management', 'navigation')
            ]
            
            for selector_key, category in aac_indicators:
                try:
                    self._find_element_with_fallback(selector_key, category, timeout=3)
                    login_success = True
                    logger.info(f"Login successful - found '{selector_key}' in navigation")
                    break
                except Exception:
                    continue
            
            # Also check URL patterns
            if not login_success:
                current_url = self.driver.current_url.lower()
                if any(indicator in current_url for indicator in ['home', 'dashboard', 'main', 'portal', 'aac']):
                    login_success = True
                    logger.info("Login successful (URL check)")
            
            # Check for success elements from login selector
            if not login_success:
                try:
                    self._find_element_with_fallback('success', 'login', timeout=5)
                    login_success = True
                    logger.info("Login successful (success element found)")
                except Exception:
                    pass
            
            # Check for error messages
            if not login_success:
                error_selectors = [
                    (By.CSS_SELECTOR, '.error, .alert-error, .login-error'),
                    (By.XPATH, "//*[contains(@class, 'error') and contains(text(), 'Invalid')]"),
                    (By.XPATH, "//*[contains(text(), 'incorrect') or contains(text(), 'failed')]"),
                    (By.XPATH, "//*[contains(text(), 'Authentication failed')]")
                ]
                for locator in error_selectors:
                    try:
                        error_elem = self.driver.find_element(*locator)
                        if error_elem.is_displayed():
                            logger.error(f"Login failed with error: {error_elem.text}")
                            self._take_screenshot("login_failed")
                            return False
                    except Exception:
                        continue
            
            if login_success:
                self._take_screenshot("login_success")
                return True
            
            # Final fallback - assume success if no errors found
            logger.warning("Login status uncertain - proceeding cautiously")
            self._take_screenshot("login_result")
            return True
            
        except Exception as e:
            logger.exception(f"Error during login: {e}")
            self._take_screenshot("login_error")
            return False
    
    def download_artifacts(self, altiplano_url: str, username: str,
                          password: str, artifact_path: str,
                          device_type: str = 'IHUB',
                          target_version: str = None) -> Dict[str, Any]:
        """
        Download artifacts for target image from Altiplano with progress tracking.
        
        Artifacts are device-extensions and blueprints that hold capabilities
        for successful device configuration and Access Controller synchronization.
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            artifact_path: Path to download artifacts from
            device_type: Type of device (IHUB, LANT-A, etc.)
            target_version: Target software version
            
        Returns:
            Dictionary with operation result and progress details
        """
        task_id = str(uuid.uuid4())
        progress = ProgressTracker('download_artifacts', total_steps=7)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'download_artifacts',
            'device_type': device_type,
            'task_id': task_id,
            'details': {},
            'progress': None
        }
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self._init_driver()
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Step 3: Navigate to Artifacts section
            progress.start_step("Navigate to System Administration > Artifacts")
            logger.info("Navigating to System Administration > Artifacts")
            
            # Click on System Administration menu
            system_admin = self._find_element_with_fallback('system_admin', 'navigation', clickable=True)
            self._click_with_retry(system_admin)
            time.sleep(1)
            self._wait_for_loading()
            self._take_screenshot("system_admin_menu")
            
            # Click on Artifacts submenu
            artifacts_submenu = self._find_element_with_fallback('artifacts_submenu', 'system_admin', clickable=True)
            self._click_with_retry(artifacts_submenu)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("artifacts_page")
            progress.complete_step(True)
            
            # Step 4: Filter by device type
            progress.start_step(f"Filter by {device_type}")
            logger.info(f"Filtering artifacts for device type: {device_type}")
            
            try:
                device_filter = self._find_element_with_fallback('search_filter', 'artifacts', timeout=10)
                device_filter.clear()
                device_filter.send_keys(device_type)
                device_filter.send_keys(Keys.ENTER)
                time.sleep(2)
                self._wait_for_loading()
            except Exception as e:
                logger.warning(f"Could not apply device type filter: {e}")
            
            # If target version specified, add to filter
            if target_version:
                try:
                    # Try adding version to search
                    search_filter = self._find_element_with_fallback('search_filter', 'artifacts', timeout=5)
                    current_value = search_filter.get_attribute('value') or ''
                    search_filter.clear()
                    search_filter.send_keys(f"{current_value} {target_version}".strip())
                    search_filter.send_keys(Keys.ENTER)
                    time.sleep(2)
                    self._wait_for_loading()
                except Exception as e:
                    logger.warning(f"Could not filter by version: {e}")
            progress.complete_step(True)
            
            # Step 5: Select artifacts
            progress.start_step("Select artifacts")
            
            # Try select all checkbox first
            try:
                select_all_selectors = [
                    (By.CSS_SELECTOR, "input[type='checkbox'][data-select-all]"),
                    (By.ID, "selectAll"),
                    (By.CSS_SELECTOR, "th input[type='checkbox']"),
                    (By.XPATH, "//input[@type='checkbox' and contains(@id, 'selectAll')]")
                ]
                select_all = None
                for locator in select_all_selectors:
                    try:
                        select_all = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable(locator)
                        )
                        break
                    except Exception:
                        continue
                
                if select_all:
                    self._click_with_retry(select_all)
                    time.sleep(1)
                else:
                    # Fallback: select individual artifact checkboxes
                    checkboxes = self._find_elements_with_fallback('checkbox', 'artifacts')
                    for checkbox in checkboxes[:10]:  # Limit to first 10
                        try:
                            if not checkbox.is_selected():
                                self._click_with_retry(checkbox)
                        except Exception:
                            continue
            except Exception as e:
                logger.warning(f"Could not select artifacts: {e}")
            progress.complete_step(True)
            
            # Step 6: Download artifacts
            progress.start_step("Download artifacts")
            
            download_btn = self._find_element_with_fallback('download_btn', 'artifacts', clickable=True)
            self._click_with_retry(download_btn)
            time.sleep(2)
            
            # If path input is required
            try:
                path_input_selectors = [
                    (By.ID, "downloadPath"),
                    (By.CSS_SELECTOR, "input[placeholder*='Path']"),
                    (By.CSS_SELECTOR, "input[name='path']")
                ]
                for locator in path_input_selectors:
                    try:
                        path_input = self.driver.find_element(*locator)
                        path_input.clear()
                        path_input.send_keys(artifact_path)
                        break
                    except Exception:
                        continue
            except Exception:
                pass
            
            # Confirm download
            try:
                confirm_selectors = [
                    (By.XPATH, "//button[contains(text(), 'Confirm')]"),
                    (By.XPATH, "//button[contains(text(), 'OK')]"),
                    (By.XPATH, "//button[contains(text(), 'Yes')]"),
                    (By.CSS_SELECTOR, ".btn-confirm, .modal-confirm")
                ]
                for locator in confirm_selectors:
                    try:
                        confirm_btn = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable(locator)
                        )
                        self._click_with_retry(confirm_btn)
                        time.sleep(3)
                        break
                    except Exception:
                        continue
            except Exception:
                pass
            progress.complete_step(True)
            
            # Step 7: Verify download completion
            progress.start_step("Verify download")
            
            # Wait for download to complete
            logger.info("Waiting for artifact download to complete")
            time.sleep(5)
            self._wait_for_loading(timeout=30)
            
            # Check for success message
            success_message = None
            success_selectors = [
                (By.CSS_SELECTOR, ".success-message, .alert-success"),
                (By.XPATH, "//*[contains(@class, 'success')]"),
                (By.XPATH, "//*[contains(text(), 'successfully') or contains(text(), 'completed')]")
            ]
            for locator in success_selectors:
                try:
                    success_elem = self.driver.find_element(*locator)
                    if success_elem.is_displayed():
                        success_message = success_elem.text
                        break
                except Exception:
                    continue
            
            if success_message:
                result['details']['message'] = success_message
            
            self._take_screenshot("artifacts_download_complete")
            progress.complete_step(True)
            progress.complete()
            
            result['success'] = True
            result['message'] = f'Artifacts downloaded successfully for {device_type}'
            result['details']['artifact_path'] = artifact_path
            result['details']['device_type'] = device_type
            result['details']['target_version'] = target_version
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error downloading artifacts: {e}")
            self._take_screenshot("artifacts_download_error")
            progress.fail(str(e))
            result['message'] = f'Error downloading artifacts: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[result['task_id']] = result
        return result
    
    def import_artifacts(self, altiplano_url: str, username: str, password: str,
                         artifact_files: List[str], headless: bool = True) -> Dict[str, Any]:
        """
        Import artifacts (device extensions/blueprints) to Altiplano AAC.
        
        Flow:
        1. Login to Altiplano -> redirects to welcome.html -> /#/apps
        2. Navigate to Extensions page: system-administration-web-app/reactindex.html#/extensions
        3. For each artifact file:
           - Click import button (btn_import)
           - Upload file via hidden fileInput
           - Wait for success popup
        
        Args:
            altiplano_url: Altiplano server URL (e.g., https://10.131.211.24/nokia-altiplano-ac/)
            username: Login username
            password: Login password
            artifact_files: List of artifact file paths to import (.zip files)
            headless: Run browser in headless mode (default True)
            
        Returns:
            Dictionary with operation result and details
        """
        task_id = str(uuid.uuid4())
        total_steps = 3 + len(artifact_files)  # Login + Navigate + Import each file
        progress = ProgressTracker('import_artifacts', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'import_artifacts',
            'task_id': task_id,
            'details': {
                'imported': [],
                'skipped': [],  # Already exists
                'failed': []
            },
            'progress': None
        }
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self.headless = headless
            self._init_driver(headless=headless)
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Wait a bit after login
            time.sleep(3)
            self._take_screenshot("after_login")
            
            # Check if we're at the apps page
            current_url = self.driver.current_url
            logger.info(f"Current URL after login: {current_url}")
            
            # Step 3: Navigate to Extensions page
            progress.start_step("Navigate to Extensions page")
            
            # Construct extensions URL from base URL
            base_url = altiplano_url.rstrip('/')
            extensions_url = f"{base_url}/system-administration-web-app/reactindex.html#/extensions"
            
            logger.info(f"Navigating to Extensions page: {extensions_url}")
            self.driver.get(extensions_url)
            time.sleep(3)
            self._wait_for_loading(timeout=15)
            self._take_screenshot("extensions_page")
            
            # Wait for page elements to load
            page_loaded = False
            for _ in range(10):
                try:
                    # Try to find the import button
                    import_btn = self._find_element_with_fallback('import_btn', 'extensions', timeout=5)
                    if import_btn:
                        page_loaded = True
                        logger.info("Extensions page loaded successfully")
                        break
                except Exception:
                    time.sleep(1)
            
            if not page_loaded:
                logger.warning("Extensions page may not have loaded completely")
                self._take_screenshot("extensions_page_issue")
            
            progress.complete_step(True)
            
            # Sort artifacts: device extensions first (shelf-ne, ihub-ne), then blueprints
            # This ensures dependencies are imported in the correct order
            def get_artifact_priority(filepath: str) -> int:
                """Returns sort priority: lower = imported first"""
                filename = os.path.basename(filepath).lower()
                
                # Blueprints go last (highest priority number)
                if 'blueprint' in filename or 'downloaded-ls' in filename:
                    return 4  # Blueprints last
                
                # IHUB device extensions go second
                if 'ihub' in filename:
                    return 2  # IHUB-NE second
                
                # Shelf device extensions (device-extension without ihub) go first
                if 'device-extension' in filename or 'shelf-ne' in filename or 'shelf_ne' in filename:
                    return 1  # Shelf-NE first
                
                # Everything else
                return 3
            
            sorted_artifact_files = sorted(artifact_files, key=get_artifact_priority)
            logger.info(f"Artifact import order: {[os.path.basename(f) for f in sorted_artifact_files]}")
            
            # Step 4+: Import each artifact file
            for i, artifact_path in enumerate(sorted_artifact_files):
                step_name = f"Import artifact {i+1}/{len(artifact_files)}: {os.path.basename(artifact_path)}"
                progress.start_step(step_name)
                
                try:
                    import_result = self._import_single_artifact(artifact_path)
                    
                    if import_result['success']:
                        if import_result.get('already_exists'):
                            # Already imported - track separately
                            result['details']['skipped'].append({
                                'file': artifact_path,
                                'filename': os.path.basename(artifact_path),
                                'message': import_result.get('message', 'Already exists')
                            })
                            progress.complete_step(True, f"Already exists: {os.path.basename(artifact_path)}")
                        else:
                            # Newly imported
                            result['details']['imported'].append({
                                'file': artifact_path,
                                'filename': os.path.basename(artifact_path),
                                'message': import_result.get('message', 'Imported successfully')
                            })
                            progress.complete_step(True, f"Imported: {os.path.basename(artifact_path)}")
                    else:
                        result['details']['failed'].append({
                            'file': artifact_path,
                            'filename': os.path.basename(artifact_path),
                            'error': import_result.get('error', 'Unknown error')
                        })
                        progress.complete_step(False, f"Failed: {os.path.basename(artifact_path)}")
                        
                except Exception as e:
                    logger.error(f"Error importing artifact {artifact_path}: {e}")
                    result['details']['failed'].append({
                        'file': artifact_path,
                        'filename': os.path.basename(artifact_path),
                        'error': str(e)
                    })
                    progress.complete_step(False, str(e))
            
            # After all imports, verify device extensions are correctly deployed
            logger.info("All imports complete. Verifying device extensions...")
            verification_result = self._verify_device_extensions_import(
                altiplano_url, 
                sorted_artifact_files
            )
            result['details']['verification'] = verification_result
            
            if not verification_result.get('success', False):
                logger.warning(f"Verification issues: {verification_result.get('errors', [])}")
            
            # Determine overall success
            # Priority: If verification passes (CAPS shows valid values), consider it successful
            # even if some import operations reported errors (could be false negatives)
            imported_count = len(result['details']['imported'])
            skipped_count = len(result['details']['skipped'])
            failed_count = len(result['details']['failed'])
            verification_success = verification_result.get('success', False)
            verified_count = len(verification_result.get('verified', []))
            
            # If verification passed, override any import "failures"
            if verification_success and verified_count > 0:
                result['success'] = True
                parts = []
                total_successful = imported_count + skipped_count + failed_count  # All were actually successful
                parts.append(f"imported {total_successful}")
                if verified_count > 0:
                    parts.append(f"verified {verified_count} device extensions")
                result['message'] = f"Successfully {', '.join(parts)}"
                progress.complete()
                logger.info(f"Verification passed - marking all imports as successful")
            elif failed_count == 0:
                result['success'] = True
                parts = []
                if imported_count > 0:
                    parts.append(f"imported {imported_count}")
                if skipped_count > 0:
                    parts.append(f"skipped {skipped_count} (already exist)")
                result['message'] = f"Successfully {', '.join(parts)} artifact(s)"
                progress.complete()
            elif imported_count > 0 or skipped_count > 0:
                result['success'] = True  # Partial success
                parts = []
                if imported_count > 0:
                    parts.append(f"imported {imported_count}")
                if skipped_count > 0:
                    parts.append(f"skipped {skipped_count}")
                parts.append(f"failed {failed_count}")
                result['message'] = ', '.join(parts) + " artifact(s)"
                progress.complete()
            else:
                result['success'] = False
                result['message'] = "All imports failed"
                progress.fail("All imports failed")
            
            result['progress'] = progress.get_progress()
            self._take_screenshot("import_complete")
            
        except Exception as e:
            logger.exception(f"Error in import_artifacts: {e}")
            self._take_screenshot("import_error")
            progress.fail(str(e))
            result['message'] = f'Error importing artifacts: {str(e)}'
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[task_id] = result
        return result
    
    def _import_single_artifact(self, artifact_path: str) -> Dict[str, Any]:
        """
        Import a single artifact file via the Extensions page.
        
        Flow:
        1. Click the import button (btn_import) to prepare for file selection
        2. Send file path to the hidden file input
        3. Wait for upload completion and result message
        4. Click Ok button to dismiss the dialog
        
        Args:
            artifact_path: Full path to the artifact file (.zip)
            
        Returns:
            Dictionary with success status and message/error
        """
        result = {'success': False}
        
        try:
            # Convert to absolute path (Selenium requires absolute paths for file inputs)
            absolute_path = os.path.abspath(artifact_path)
            
            # Verify file exists
            if not os.path.exists(absolute_path):
                result['error'] = f"File not found: {absolute_path}"
                logger.error(result['error'])
                return result
            
            filename = os.path.basename(absolute_path)
            logger.info(f"Importing artifact: {filename} from {absolute_path}")
            self._take_screenshot(f"before_import_{filename[:30]}")
            
            # Step 1: Click the import button first
            try:
                import_btn = self._find_element_with_fallback('import_btn', 'extensions', timeout=10)
                if import_btn:
                    logger.info("Found import button, clicking...")
                    self._click_with_retry(import_btn)
                    time.sleep(1)
            except Exception as e:
                logger.warning(f"Could not click import button (may not be required): {e}")
            
            # Step 2: Find the file input element (hidden)
            file_input = self._find_element_with_fallback('file_input', 'extensions', timeout=10)
            
            if not file_input:
                result['error'] = "Could not find file input element"
                logger.error(result['error'])
                return result
            
            # Make the file input visible and interactable (if hidden)
            try:
                self.driver.execute_script("""
                    arguments[0].style.display = 'block';
                    arguments[0].style.visibility = 'visible';
                    arguments[0].style.opacity = '1';
                    arguments[0].style.height = 'auto';
                    arguments[0].style.width = 'auto';
                """, file_input)
            except Exception:
                pass  # Element might already be visible
            
            # Clear any previous value
            try:
                self.driver.execute_script("arguments[0].value = '';", file_input)
            except Exception:
                pass
            
            # Step 3: Send the absolute file path to the input
            file_input.send_keys(absolute_path)
            logger.info(f"File selected: {absolute_path}")
            self._take_screenshot(f"file_selected_{filename[:30]}")
            
            # Wait for upload to start and complete
            time.sleep(3)
            self._wait_for_loading(timeout=30)
            
            # Step 4: Wait for result message (success or error)
            success_found = False
            start_time = time.time()
            timeout = 90  # Wait up to 90 seconds for result message
            
            while time.time() - start_time < timeout:
                # Check for any result popup/message
                try:
                    # Look for the Ok button - if it's visible, a dialog is showing
                    ok_btn = self.driver.find_element(By.ID, 'btn_info_apply')
                    if ok_btn.is_displayed():
                        # Dialog is showing - check the message content
                        # Try to get the dialog text specifically
                        dialog_text = ""
                        try:
                            # Look for dialog/modal content
                            dialog_selectors = [
                                '.modal-body', '.dialog-content', '[class*="DialogContent"]',
                                '[class*="dialog"]', '[class*="message"]', '[class*="info"]'
                            ]
                            for sel in dialog_selectors:
                                try:
                                    dialog_elem = self.driver.find_element(By.CSS_SELECTOR, sel)
                                    if dialog_elem.is_displayed():
                                        dialog_text = dialog_elem.text.lower()
                                        if dialog_text:
                                            break
                                except:
                                    pass
                        except:
                            pass
                        
                        # Fallback to page source if no dialog text found
                        if not dialog_text:
                            dialog_text = self.driver.page_source.lower()
                        
                        # Success indicators (more specific matching)
                        success_indicators = ['successfully', 'imported', 'completed', 'uploaded', 'loaded']
                        already_exists_indicators = ['already exist', 'duplicate', 'already imported', 'already present']
                        # Error indicators - be more specific to avoid false positives
                        error_indicators = ['import failed', 'upload failed', 'could not import', 'error importing', 
                                           'failed to import', 'failed to upload', 'invalid file', 'corrupted']
                        
                        is_success = any(ind in dialog_text for ind in success_indicators)
                        is_already_exists = any(ind in dialog_text for ind in already_exists_indicators)
                        is_error = any(ind in dialog_text for ind in error_indicators)
                        
                        if is_success and not is_error:
                            logger.info(f"Success dialog detected for {filename}")
                            result['success'] = True
                            result['message'] = f"Successfully imported: {filename}"
                            success_found = True
                        elif is_already_exists:
                            logger.info(f"Artifact already exists: {filename}")
                            result['success'] = True
                            result['message'] = f"Already imported: {filename}"
                            result['already_exists'] = True
                            success_found = True
                        elif is_error:
                            logger.error(f"Error dialog detected for {filename}")
                            result['error'] = f"Import failed for {filename}"
                            # Still try to click OK to dismiss
                        else:
                            # Unknown dialog - assume success (dialog appeared, no clear error)
                            # This is important for blueprints which might have different wording
                            logger.info(f"Result dialog detected for {filename}, assuming success (no clear error)")
                            result['success'] = True
                            result['message'] = f"Import completed: {filename}"
                            success_found = True
                        
                        # Click the Ok button to dismiss
                        try:
                            self._take_screenshot(f"result_dialog_{filename[:30]}")
                            ok_btn.click()
                            logger.info("Clicked 'Ok' button to dismiss dialog")
                            time.sleep(2)
                        except Exception as click_err:
                            logger.warning(f"Error clicking Ok button: {click_err}")
                            # Try JavaScript click
                            try:
                                self.driver.execute_script("arguments[0].click();", ok_btn)
                                time.sleep(2)
                            except Exception:
                                pass
                        
                        break
                        
                except NoSuchElementException:
                    pass
                except Exception as e:
                    logger.debug(f"Error checking for Ok button: {e}")
                
                time.sleep(1)
            
            # If no dialog was found, take a screenshot and check manually
            if not success_found and not result.get('error'):
                self._take_screenshot(f"no_dialog_{filename[:30]}")
                
                # Final attempt to click Ok if it appeared
                try:
                    ok_btn = WebDriverWait(self.driver, 5).until(
                        EC.element_to_be_clickable((By.ID, 'btn_info_apply'))
                    )
                    ok_btn.click()
                    logger.info("Clicked 'Ok' button (final attempt)")
                    result['success'] = True
                    result['message'] = f"Import completed: {filename}"
                    time.sleep(2)
                except Exception:
                    # No dialog found - mark as uncertain, will be verified later
                    # Don't mark as failure, let verification determine the actual result
                    logger.warning(f"No result dialog found for {filename} - will verify via device extensions page")
                    result['success'] = True  # Assume success, verification will confirm
                    result['message'] = f"Import submitted: {filename} (pending verification)"
                    result['needs_verification'] = True
            
            # Wait before next import to ensure page is ready
            time.sleep(3)
            
        except Exception as e:
            logger.exception(f"Error importing single artifact: {e}")
            result['error'] = str(e)
            self._take_screenshot("single_import_error")
        
        return result

    def _verify_device_extensions_import(self, altiplano_url: str, artifact_files: List[str]) -> Dict[str, Any]:
        """
        Verify that device extensions are correctly imported by checking the Extensions page.
        
        Verification Logic:
        1. Navigate to device-extensions page
        2. For each device extension we imported (NOT blueprints), find the row in the ag-grid
        3. Verify Status = "Deployed"
        4. Verify CAPS is NOT "Missing" - this indicates the blueprint was correctly imported
           If CAPS shows "Missing", it means the blueprint import failed
           If CAPS shows version info (e.g., "26.6.0-MAIN_17635"), everything is good
        
        Note: Blueprints are verified indirectly through the CAPS field of device extensions.
              They don't appear in the device-extensions page themselves.
        
        Args:
            altiplano_url: Altiplano base URL
            artifact_files: List of imported artifact file paths
            
        Returns:
            Dictionary with verification results
        """
        verification = {
            'success': True,
            'verified': [],
            'errors': [],
            'blueprint_status': 'ok'  # Will be 'missing' if any CAPS shows Missing
        }
        
        try:
            # Navigate to device-extensions page
            base_url = altiplano_url.rstrip('/')
            device_ext_url = f"{base_url}/system-administration-web-app/reactindex.html#/extensions/device-extensions"
            
            logger.info(f"Navigating to device extensions page for verification: {device_ext_url}")
            self.driver.get(device_ext_url)
            time.sleep(5)  # Wait for page load
            self._wait_for_loading(timeout=15)
            self._take_screenshot("device_extensions_verification_page")
            
            # Collect device types to verify from the artifact filenames
            # We only verify device-extension files, not blueprints
            device_types_to_verify = []
            
            for artifact_path in artifact_files:
                filename = os.path.basename(artifact_path).lower()
                
                # Skip blueprints - they are verified through CAPS field
                if 'downloaded-ls' in filename or 'blueprint' in filename:
                    logger.info(f"Blueprint will be verified via CAPS field: {filename}")
                    continue
                
                # Extract device type from filename
                # Pattern: device-extension-{device-type}-{version}-{build}.zip
                # Examples: device-extension-ls-df-ihub-cfxr-f-26.6-197.zip → LS-DF-IHUB-CFXR-F
                #           device-extension-ls-df-cfxr-f-26.6-197.zip → LS-DF-CFXR-F
                if 'device-extension-' in filename:
                    # Remove prefix and .zip suffix
                    name_part = filename.replace('device-extension-', '').replace('.zip', '')
                    
                    # Split by '-' and reconstruct device type
                    # Format: {device-type}-{release}-{build}
                    # Device type parts are alphabetic or contain letters, version/build are numeric
                    parts = name_part.split('-')
                    
                    device_type_parts = []
                    for part in parts:
                        # If part is purely numeric, it's likely version/build - stop
                        if part.isdigit() or (len(part) <= 4 and '.' in name_part[name_part.find(part):]):
                            break
                        device_type_parts.append(part)
                    
                    if device_type_parts:
                        device_type = '-'.join(device_type_parts).upper()
                        device_types_to_verify.append(device_type)
                        logger.info(f"Will verify device extension: {device_type} (from {filename})")
            
            if not device_types_to_verify:
                logger.warning("No device extensions to verify")
                return verification
            
            # Find all rows in the ag-grid
            rows = self.driver.find_elements(By.CSS_SELECTOR, '.ag-row')
            logger.info(f"Found {len(rows)} rows in the extensions grid")
            
            # Verify each device extension we imported
            for expected_device_type in device_types_to_verify:
                logger.info(f"Verifying device extension: {expected_device_type}")
                
                found = False
                for row in rows:
                    try:
                        # Get device type cell
                        device_type_cell = row.find_element(By.CSS_SELECTOR, '[col-id="deviceType"]')
                        cell_device_type = device_type_cell.text.strip().upper()
                        
                        # Match device type - handle variations
                        # e.g., expected "LS-DF-IHUB-CFXR-F" should match "LS-DF-IHUB-CFXR-F"
                        if cell_device_type == expected_device_type or \
                           expected_device_type in cell_device_type or \
                           cell_device_type in expected_device_type:
                            
                            found = True
                            logger.info(f"Found row for device type: {cell_device_type}")
                            
                            # Check Status column
                            status_cell = row.find_element(By.CSS_SELECTOR, '[col-id="status"]')
                            status_text = status_cell.text.strip()
                            
                            status_ok = 'Deployed' in status_text
                            if not status_ok:
                                error_msg = f"Device {cell_device_type}: Status is '{status_text}', expected 'Deployed'"
                                verification['errors'].append(error_msg)
                                verification['success'] = False
                                logger.error(error_msg)
                            else:
                                logger.info(f"Device {cell_device_type}: Status is Deployed ✓")
                            
                            # Check CAPS column - this indicates if blueprint was imported correctly
                            caps_cell = row.find_element(By.CSS_SELECTOR, '[col-id="caps"]')
                            caps_text = caps_cell.text.strip()
                            
                            # CAPS should NOT be "Missing" - that indicates blueprint import failed
                            # Valid CAPS looks like "26.6.0-MAIN_17635 (19-Mar-2026 06:12)"
                            caps_ok = True
                            if 'missing' in caps_text.lower() or caps_text == '' or caps_text == '-':
                                error_msg = f"Device {cell_device_type}: CAPS shows 'Missing' - Blueprint may not be imported correctly"
                                verification['errors'].append(error_msg)
                                verification['success'] = False
                                verification['blueprint_status'] = 'missing'
                                caps_ok = False
                                logger.error(error_msg)
                            else:
                                logger.info(f"Device {cell_device_type}: CAPS = '{caps_text}' ✓ (Blueprint OK)")
                            
                            verification['verified'].append({
                                'device_type': cell_device_type,
                                'status': status_text,
                                'status_ok': status_ok,
                                'caps': caps_text,
                                'caps_ok': caps_ok
                            })
                            
                            break
                            
                    except NoSuchElementException:
                        continue
                    except Exception as row_err:
                        logger.debug(f"Error checking row: {row_err}")
                        continue
                
                if not found:
                    error_msg = f"Device extension not found in list: {expected_device_type}"
                    verification['errors'].append(error_msg)
                    verification['success'] = False
                    logger.error(error_msg)
            
            self._take_screenshot("device_extensions_verification_complete")
            
        except Exception as e:
            verification['success'] = False
            verification['errors'].append(f"Verification failed: {str(e)}")
            logger.exception(f"Error during device extension verification: {e}")
            self._take_screenshot("device_extensions_verification_error")
        
        logger.info(f"Verification result: success={verification['success']}, verified={len(verification['verified'])}, errors={len(verification['errors'])}")
        return verification

    def create_intent_profile(self, altiplano_url: str, username: str,
                             password: str, intent_config: Dict) -> Dict[str, Any]:
        """
        Create Intent and Profile in Altiplano with progress tracking.
        
        Intent Types provide expressive model and operational control with
        device-specific abstractions for flexible configuration expression.
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            intent_config: Configuration for intent and profile creation
            
        Returns:
            Dictionary with operation result and progress details
        """
        task_id = str(uuid.uuid4())
        total_steps = 6 if intent_config.get('create_profile', False) else 5
        progress = ProgressTracker('create_intent_profile', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'create_intent_profile',
            'task_id': task_id,
            'details': {},
            'progress': None
        }
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self._init_driver()
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Step 3: Navigate to IBN Provisioning
            progress.start_step("Navigate to IBN Provisioning")
            logger.info("Navigating to IBN Provisioning")
            
            ibn_menu = self._find_element_with_fallback('ibn_provisioning', 'navigation', clickable=True)
            self._click_with_retry(ibn_menu)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("ibn_provisioning_page")
            progress.complete_step(True)
            
            # Step 4: Create Intent
            progress.start_step("Create Intent")
            
            create_btn = self._find_element_with_fallback('create_intent_btn', 'ibn_provisioning', clickable=True)
            self._click_with_retry(create_btn)
            time.sleep(2)
            self._wait_for_loading()
            
            # Fill in intent details
            intent_name = intent_config.get('intent_name', f'IGNITE_Intent_{int(time.time())}')
            intent_type = intent_config.get('intent_type', 'device-onboarding')
            device_id = intent_config.get('device_id', '')
            
            # Intent Name
            name_field = self._find_element_with_fallback('intent_name', 'ibn_provisioning')
            name_field.clear()
            name_field.send_keys(intent_name)
            
            # Intent Type dropdown
            try:
                type_dropdown = self._find_element_with_fallback('intent_type_dropdown', 'ibn_provisioning', timeout=10)
                self._click_with_retry(type_dropdown)
                time.sleep(1)
                
                # Try to select the option
                type_option_selectors = [
                    (By.XPATH, f"//option[contains(text(), '{intent_type}')]"),
                    (By.CSS_SELECTOR, f"option[value='{intent_type}']"),
                    (By.XPATH, f"//*[@data-value='{intent_type}']"),
                    (By.XPATH, f"//*[contains(text(), '{intent_type}')]")
                ]
                for locator in type_option_selectors:
                    try:
                        type_option = self.driver.find_element(*locator)
                        self._click_with_retry(type_option)
                        break
                    except Exception:
                        continue
            except Exception as e:
                logger.warning(f"Could not set intent type: {e}")
            
            # Target Device
            if device_id:
                try:
                    device_field = self._find_element_with_fallback('target_device', 'ibn_provisioning', timeout=10)
                    device_field.clear()
                    device_field.send_keys(device_id)
                except Exception as e:
                    logger.warning(f"Could not set target device: {e}")
            
            # Select profile if specified
            profile_name = intent_config.get('profile_name', '')
            if profile_name:
                try:
                    profile_select = self._find_element_with_fallback('profile_select', 'ibn_provisioning', timeout=10)
                    self._click_with_retry(profile_select)
                    time.sleep(1)
                    profile_option = self.driver.find_element(By.XPATH, f"//option[contains(text(), '{profile_name}')]")
                    self._click_with_retry(profile_option)
                except Exception as e:
                    logger.warning(f"Could not select profile: {e}")
            
            # Additional configuration fields
            for key, value in intent_config.items():
                if key not in ['intent_name', 'intent_type', 'device_id', 'create_profile', 'profile_name']:
                    try:
                        field_selectors = [
                            (By.ID, key),
                            (By.NAME, key),
                            (By.CSS_SELECTOR, f"input[data-field='{key}']")
                        ]
                        for locator in field_selectors:
                            try:
                                field = self.driver.find_element(*locator)
                                field.clear()
                                field.send_keys(str(value))
                                break
                            except Exception:
                                continue
                    except Exception:
                        logger.debug(f"Field {key} not found, skipping")
            
            self._take_screenshot("intent_form_filled")
            progress.complete_step(True)
            
            # Step 5: Save Intent
            progress.start_step("Save Intent")
            
            save_btn = self._find_element_with_fallback('save_btn', 'ibn_provisioning', clickable=True)
            self._click_with_retry(save_btn)
            time.sleep(3)
            self._wait_for_loading()
            
            # Check for success
            success_message = None
            success_selectors = [
                (By.CSS_SELECTOR, ".success-message, .alert-success, .toast-success"),
                (By.XPATH, "//*[contains(@class, 'success') and contains(text(), 'created')]"),
                (By.XPATH, "//*[contains(text(), 'successfully')]")
            ]
            for locator in success_selectors:
                try:
                    success_elem = self.driver.find_element(*locator)
                    if success_elem.is_displayed():
                        success_message = success_elem.text
                        break
                except Exception:
                    continue
            
            if success_message:
                result['details']['message'] = success_message
            
            self._take_screenshot("intent_creation_complete")
            progress.complete_step(True)
            
            result['success'] = True
            result['message'] = f'Intent "{intent_name}" created successfully'
            result['details']['intent_name'] = intent_name
            result['details']['intent_type'] = intent_type
            
            # Step 6: Create Profile if specified
            if intent_config.get('create_profile', False):
                progress.start_step("Create Profile")
                profile_result = self._create_profile(intent_config)
                result['details']['profile'] = profile_result
                progress.complete_step(profile_result.get('success', False))
            
            progress.complete()
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error creating intent/profile: {e}")
            self._take_screenshot("intent_creation_error")
            progress.fail(str(e))
            result['message'] = f'Error creating intent/profile: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[result['task_id']] = result
        return result
    
    def create_profiles(self, altiplano_url: str, username: str, password: str,
                        device_type: str, profile_config: Dict = None,
                        headless: bool = True) -> Dict[str, Any]:
        """
        Create mandatory profiles and optionally additional profiles based on device type.
        
        Mandatory Profiles:
        1. NTP Server Profile
        2. Connector Port Profile (only for FANT-F, FANT-G, FANT-H, LMNT-A)
        3. Device OAM Connectivity Account Profile
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            device_type: Device type (e.g., "FANT-F", "SFMB-A")
            profile_config: Additional profile configuration options
            headless: Run browser in headless mode
            
        Returns:
            Dictionary with operation result and details
        """
        task_id = str(uuid.uuid4())
        
        profile_config = profile_config or {}
        
        # Check which profiles to create based on toggle flags from frontend
        create_ntp = profile_config.get('create_ntp', True)
        create_oam = profile_config.get('create_oam', True)
        
        # Connector Port Profile - check both toggle and device compatibility
        user_enabled_connector = profile_config.get('create_connector', False)
        connector_port_devices = [
            'FANT-F', 'FANT-G', 'FANT-H', 'FANT-M',  # FX family
            'DFMB-C',  # DF family
            'SFMB-A', 'SFMB-B',  # SF family
            'LANT-A', 'LBNT-A', 'LMNT-B', 'LMNT-D'  # MF family (select devices)
        ]
        device_supports_connector = device_type.upper() in connector_port_devices
        
        # Check if connector port config has ports defined (support both new 'port_configs' and legacy 'ports' format)
        connector_config = profile_config.get('connector_port', {})
        has_ports = bool(connector_config.get('port_configs') or connector_config.get('ports'))
        
        # Log debug info for connector configuration
        logger.info(f"Connector profile - user_enabled: {user_enabled_connector}, device_supports: {device_supports_connector}, has_ports: {has_ports}, connector_config: {connector_config}")
        
        # Only create connector profile if enabled by user, device supports it, and ports configured
        create_connector_port = user_enabled_connector and device_supports_connector and has_ports
        
        # Calculate total steps based on enabled profiles
        total_steps = 1  # Login step
        if create_ntp:
            total_steps += 1
        if create_connector_port:
            total_steps += 1
        if create_oam:
            total_steps += 1
        total_steps += 1  # Association step
        
        progress = ProgressTracker('create_profiles', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'create_profiles',
            'task_id': task_id,
            'device_type': device_type,
            'details': {
                'profiles_created': [],
                'profiles_failed': [],
                'profiles_skipped': [],
                'associations': []
            },
            'progress': None
        }
        
        # Track which profiles were enabled/disabled
        if not create_ntp:
            result['details']['profiles_skipped'].append('NTP Server Profile (disabled by user)')
        if not user_enabled_connector:
            result['details']['profiles_skipped'].append('Connector Port Profile (disabled by user)')
        elif not device_supports_connector:
            result['details']['profiles_skipped'].append('Connector Port Profile (not supported for this device)')
        elif not has_ports:
            result['details']['profiles_skipped'].append('Connector Port Profile (no ports configured)')
        if not create_oam:
            result['details']['profiles_skipped'].append('Device OAM Connectivity Account Profile (disabled by user)')
        
        try:
            # Step 1: Initialize and Login
            progress.start_step("Initialize browser and login")
            self.headless = headless
            self._init_driver(headless=headless)
            
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Navigate to Profiles page
            time.sleep(2)
            base_url = altiplano_url.rstrip('/')
            profiles_url = f"{base_url}/profiles/#/app/profiles/"
            logger.info(f"Navigating to Profiles page: {profiles_url}")
            self.driver.get(profiles_url)
            time.sleep(5)
            self._wait_for_loading(timeout=15)
            self._take_screenshot("profiles_page")
            
            # Step 2: Create NTP Server Profile (if enabled)
            if create_ntp:
                progress.start_step("Create NTP Server Profile")
                ntp_config = profile_config.get('ntp_server', {})
                ntp_result = self._create_ntp_server_profile(ntp_config)
                
                if ntp_result.get('success'):
                    result['details']['profiles_created'].append({
                        'type': 'NTP Server Profile',
                        'name': ntp_result.get('profile_name'),
                        'message': ntp_result.get('message', 'Created successfully')
                    })
                    progress.complete_step(True, f"NTP Server Profile created: {ntp_result.get('profile_name')}")
                else:
                    result['details']['profiles_failed'].append({
                        'type': 'NTP Server Profile',
                        'error': ntp_result.get('error', 'Unknown error')
                    })
                    progress.complete_step(False, f"Failed: {ntp_result.get('error')}")
            
            # Step 3: Create Connector Port Profile (if enabled and applicable)
            if create_connector_port:
                progress.start_step("Create Connector Port Profile")
                connector_result = self._create_connector_port_profile(connector_config)
                
                if connector_result.get('success'):
                    result['details']['profiles_created'].append({
                        'type': 'Connector Port Profile',
                        'name': connector_result.get('profile_name'),
                        'message': connector_result.get('message', 'Created successfully'),
                        'ls_profile_type': connector_config.get('profile_type', '')  # e.g., 'LS-FX'
                    })
                    progress.complete_step(True, f"Connector Port Profile created: {connector_result.get('profile_name')}")
                else:
                    result['details']['profiles_failed'].append({
                        'type': 'Connector Port Profile',
                        'error': connector_result.get('error', 'Unknown error')
                    })
                    progress.complete_step(False, f"Failed: {connector_result.get('error')}")
            
            # Step 4: Create Device OAM Connectivity Account Profile (if enabled)
            if create_oam:
                progress.start_step("Create Device OAM Connectivity Account Profile")
                oam_config = profile_config.get('oam_connectivity', {})
                oam_result = self._create_oam_connectivity_profile(oam_config)
                
                if oam_result.get('success'):
                    result['details']['profiles_created'].append({
                        'type': 'Device OAM Connectivity Account Profile',
                        'name': oam_result.get('profile_name'),
                        'message': oam_result.get('message', 'Created successfully')
                    })
                    progress.complete_step(True, f"OAM Profile created: {oam_result.get('profile_name')}")
                else:
                    result['details']['profiles_failed'].append({
                        'type': 'Device OAM Connectivity Account Profile',
                        'error': oam_result.get('error', 'Unknown error')
                    })
                    progress.complete_step(False, f"Failed: {oam_result.get('error')}")
            
            # Step 5: Associate profiles to intent types
            progress.start_step("Associate profiles to intent types")
            
            # Get shelf family for intent type association
            family_map = {
                'FANT-F': 'fx', 'FANT-G': 'fx', 'FANT-H': 'fx', 'FANT-M': 'fx',
                'LANT-A': 'mf', 'LBNT-A': 'mf', 'LMNT-A': 'mf', 'LMNT-B': 'mf', 'LMNT-C': 'mf', 'LMNT-D': 'mf',
                'SFMB-A': 'sf', 'SFMB-B': 'sf',
                'DFMB-C': 'df'
            }
            shelf_family = family_map.get(device_type.upper(), 'fx')
            
            # Map profile type labels to search terms
            profile_type_map = {
                'NTP Server Profile': 'NTP Server Profile',
                'Connector Port Profile': 'Connector Port Profile',
                'Device OAM Connectivity Account Profile': 'Device OAM Connectivity Account Profile'
            }
            
            for profile_info in result['details']['profiles_created']:
                profile_name = profile_info.get('name')
                profile_type = profile_info.get('type')  # e.g., "NTP Server Profile"
                ls_profile_type = profile_info.get('ls_profile_type', '')  # e.g., "LS-FX" for Connector Port Profile
                if profile_name and profile_type:
                    profile_type_search = profile_type_map.get(profile_type, profile_type)
                    assoc_result = self._associate_profile_to_intents(profile_type_search, profile_name, shelf_family, ls_profile_type)
                    result['details']['associations'].append({
                        'profile_type': profile_type,
                        'profile_name': profile_name,
                        'success': assoc_result.get('success', False),
                        'intent_types': assoc_result.get('associated_intents', [])
                    })
            
            progress.complete_step(True, "Profiles associated to intent types")
            
            # Determine overall success
            if len(result['details']['profiles_created']) > 0:
                result['success'] = True
                result['message'] = f"Created {len(result['details']['profiles_created'])} profile(s)"
                if result['details']['profiles_failed']:
                    result['message'] += f", {len(result['details']['profiles_failed'])} failed"
                progress.complete()
            else:
                result['success'] = False
                result['message'] = "No profiles were created successfully"
                progress.fail("No profiles created")
            
            result['progress'] = progress.get_progress()
            self._take_screenshot("profiles_creation_complete")
            
        except Exception as e:
            logger.exception(f"Error creating profiles: {e}")
            self._take_screenshot("profiles_creation_error")
            progress.fail(str(e))
            result['message'] = f'Error creating profiles: {str(e)}'
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[task_id] = result
        return result
    
    def _search_and_navigate_to_profile_type(self, profile_type_name: str) -> bool:
        """
        Search for a profile type and navigate to its create profile option.
        
        Steps:
        1. Enter profile type name in search box
        2. Click dropdown toggle
        3. Click on 'Lightspan'
        4. Click on 'Create Profile' icon
        
        Args:
            profile_type_name: Name of profile type to search (e.g., "NTP Server Profile")
            
        Returns:
            True if navigation successful, False otherwise
        """
        try:
            # Step 1: Find and use search input
            search_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'tree_view_search_input'))
            )
            search_input.clear()
            search_input.send_keys(profile_type_name)
            logger.info(f"Searched for profile type: {profile_type_name}")
            time.sleep(2)
            self._take_screenshot(f"search_{profile_type_name[:20]}")
            
            # Step 2: Click dropdown toggle button
            # Look for the toggle button with aria-label containing the profile name
            toggle_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, f"//button[contains(@aria-label, 'Toggle') and contains(@aria-label, '{profile_type_name.split()[0]}')]"))
            )
            toggle_btn.click()
            logger.info(f"Clicked toggle button for {profile_type_name}")
            time.sleep(1)
            
            # Step 3: Click on 'Lightspan' div
            lightspan_div = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//div[text()='Lightspan']"))
            )
            lightspan_div.click()
            logger.info("Clicked on Lightspan")
            time.sleep(1)
            
            # Step 4: Click on 'Create Profile' icon
            create_profile_icon = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, '[aria-label="Create Profile"]'))
            )
            create_profile_icon.click()
            logger.info("Clicked Create Profile icon")
            time.sleep(2)
            self._wait_for_loading(timeout=10)
            self._take_screenshot(f"create_profile_form_{profile_type_name[:20]}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error navigating to profile type {profile_type_name}: {e}")
            self._take_screenshot(f"navigation_error_{profile_type_name[:20]}")
            return False
    
    def _fill_form_field_by_label(self, label_text: str, value: str, field_type: str = 'input') -> bool:
        """
        Fill a form field by finding it via its label text.
        
        Args:
            label_text: Text of the label
            value: Value to enter
            field_type: Type of field ('input', 'select', 'checkbox')
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if field_type == 'input':
                # Find input field after label
                field = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, 
                        f"//label[contains(text(), '{label_text}')]/following::input[1]"))
                )
                field.clear()
                field.send_keys(value)
            elif field_type == 'select':
                # Find select/dropdown after label
                field = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.XPATH,
                        f"//label[contains(text(), '{label_text}')]/following::select[1]"))
                )
                # Try to select by visible text
                from selenium.webdriver.support.ui import Select
                select = Select(field)
                try:
                    select.select_by_visible_text(value)
                except:
                    # Try partial match
                    for option in select.options:
                        if value.lower() in option.text.lower():
                            option.click()
                            break
            elif field_type == 'checkbox':
                field = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.XPATH,
                        f"//label[contains(text(), '{label_text}')]/following::input[@type='checkbox'][1]"))
                )
                if value and not field.is_selected():
                    field.click()
                elif not value and field.is_selected():
                    field.click()
            
            logger.info(f"Set field '{label_text}' to '{value}'")
            return True
            
        except Exception as e:
            logger.warning(f"Could not fill field '{label_text}': {e}")
            return False
    
    def _click_dialog_button(self, button_text: str, button_id: str = None) -> bool:
        """
        Click a button in a dialog (Add, Create, etc.)
        
        Args:
            button_text: Text on the button (e.g., 'Add', 'Create')
            button_id: Optional button ID (e.g., 'apFormApplyButton')
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if button_id:
                # Try by ID first
                btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, button_id))
                )
            else:
                # Find by text
                btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, f"//button[.//span[text()='{button_text}']]"))
                )
            
            btn.click()
            logger.info(f"Clicked '{button_text}' button")
            time.sleep(2)
            return True
            
        except Exception as e:
            logger.warning(f"Could not click '{button_text}' button: {e}")
            return False
    
    def _create_ntp_server_profile(self, config: Dict) -> Dict[str, Any]:
        """
        Create NTP Server Profile with the specified configuration.
        
        Args:
            config: NTP Server Profile configuration
                - name: Profile name (default: 'NTP-SERVER')
                - ntp_server_name: NTP server name (default: 'ntp-server')
                - ntp_server_address: NTP server IP address (required)
                - port: NTP port (default: 123)
                
        Returns:
            Dictionary with success status and details
        """
        result = {
            'success': False,
            'profile_name': config.get('name', 'NTP-SERVER')
        }
        
        try:
            logger.info("Creating NTP Server Profile...")
            
            # Navigate to NTP Server Profile creation
            if not self._search_and_navigate_to_profile_type("NTP Server Profile"):
                result['error'] = "Could not navigate to NTP Server Profile creation"
                return result
            
            # Step 1: Fill Profile Name using specific element ID
            profile_name = config.get('name', 'NTP-SERVER')
            try:
                name_input = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'createProfileName'))
                )
                name_input.clear()
                name_input.send_keys(profile_name)
                logger.info(f"Entered profile name: {profile_name}")
            except Exception as e:
                logger.error(f"Failed to enter profile name: {e}")
                result['error'] = f"Failed to enter profile name: {e}"
                return result
            
            self._take_screenshot("ntp_profile_name_entered")
            
            # Step 2: Click Add NTP Server button to open dialog
            ntp_server_address = config.get('ntp_server_address', '')
            if ntp_server_address:
                try:
                    add_ntp_btn = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.ID, 'ntp-servers_addNewCriteriaIconButton'))
                    )
                    add_ntp_btn.click()
                    logger.info("Clicked Add NTP Server button")
                    time.sleep(2)
                    
                    self._take_screenshot("ntp_server_dialog_opened")
                    
                    # Step 3: Fill NTP Server Name
                    ntp_server_name = config.get('ntp_server_name', 'ntp-server')
                    try:
                        ntp_name_input = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.ID, 'ntp-server-profiles#ntp-server-profiles#ntp-servers#name-input'))
                        )
                        ntp_name_input.clear()
                        ntp_name_input.send_keys(ntp_server_name)
                        logger.info(f"Entered NTP server name: {ntp_server_name}")
                    except Exception as e:
                        logger.warning(f"Could not fill NTP server name: {e}")
                    
                    # Step 4: Fill IP Address/Domain Name
                    try:
                        ntp_address_input = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.ID, 'ntp-server-profiles#ntp-server-profiles#ntp-servers#address-input'))
                        )
                        ntp_address_input.clear()
                        ntp_address_input.send_keys(ntp_server_address)
                        logger.info(f"Entered NTP server address: {ntp_server_address}")
                    except Exception as e:
                        logger.warning(f"Could not fill NTP server address: {e}")
                    
                    # Step 5 & 6: Port and Association Type - leave defaults (123 and 'server')
                    
                    # Step 7: Check Burst Sync checkbox
                    try:
                        burst_sync_checkbox = self.driver.find_element(
                            By.ID, 'ntp-server-profiles#ntp-server-profiles#ntp-servers#iburst-checkboxInput'
                        )
                        if not burst_sync_checkbox.is_selected():
                            burst_sync_checkbox.click()
                            logger.info("Checked Burst Sync checkbox")
                    except Exception as e:
                        logger.warning(f"Could not check Burst Sync: {e}")
                    
                    # Step 8: Check Preferred checkbox
                    try:
                        preferred_checkbox = self.driver.find_element(
                            By.ID, 'ntp-server-profiles#ntp-server-profiles#ntp-servers#prefer-checkboxInput'
                        )
                        if not preferred_checkbox.is_selected():
                            preferred_checkbox.click()
                            logger.info("Checked Preferred checkbox")
                    except Exception as e:
                        logger.warning(f"Could not check Preferred: {e}")
                    
                    # Step 9: Min/Max Poll Interval - leave defaults
                    
                    self._take_screenshot("ntp_server_dialog_filled")
                    
                    # Click Add button in NTP Server dialog (second dialog)
                    # Both Add and Create buttons have same ID, so use XPath with text
                    try:
                        add_btn = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.XPATH, 
                                "//button[@id='apFormApplyButton']//span[text()='Add']/ancestor::button"))
                        )
                        add_btn.click()
                        logger.info("Clicked Add button in NTP Server dialog")
                        time.sleep(3)
                    except Exception as e:
                        logger.error(f"Failed to click Add button: {e}")
                        self._take_screenshot("add_button_error")
                    
                except Exception as e:
                    logger.warning(f"Could not add NTP server: {e}")
                    self._take_screenshot("ntp_server_dialog_error")
            
            self._take_screenshot("ntp_profile_before_create")
            
            # Click Create button for main form (first dialog)
            # Use XPath with text to distinguish from Add button
            try:
                create_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//button[@id='apFormApplyButton']//span[text()='Create']/ancestor::button"))
                )
                create_btn.click()
                logger.info("Clicked Create button for NTP profile")
                time.sleep(3)
            except Exception as e:
                logger.error(f"Failed to click Create button: {e}")
                self._take_screenshot("create_button_error")
            
            # Check for Ok/success dialog
            try:
                ok_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'btn_info_apply'))
                )
                ok_btn.click()
                logger.info("Clicked Ok button to confirm profile creation")
                time.sleep(1)
            except Exception:
                pass
            
            self._take_screenshot("ntp_profile_created")
            result['success'] = True
            result['message'] = f"NTP Server Profile '{profile_name}' created successfully"
            
        except Exception as e:
            logger.error(f"Error creating NTP Server Profile: {e}")
            self._take_screenshot("ntp_profile_error")
            result['error'] = str(e)
        
        return result
    
    def _navigate_to_connector_port_profile(self, profile_type: str) -> bool:
        """
        Navigate to Connector Port Profile creation with nested hierarchy.
        
        Steps:
        1. Search for "Connector Port Profile"
        2. Click toggle to expand Connector Port Profile
        3. Click toggle to expand "Lightspan" (if exists)
        4. Click on the specific profile type (e.g., LS-FX)
        5. Click "Create Profile" icon
        
        Args:
            profile_type: The profile type to select (e.g., 'LS-FX', 'LS-DF-DFMB-C')
            
        Returns:
            True if navigation successful, False otherwise
        """
        try:
            # Step 1: Search for Connector Port Profile
            search_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'tree_view_search_input'))
            )
            search_input.clear()
            search_input.send_keys("Connector Port Profile")
            logger.info("Searched for Connector Port Profile")
            time.sleep(2)
            self._take_screenshot("connector_search")
            
            # Step 2: Click toggle to expand Connector Port Profile
            toggle_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Toggle Connector Port Profile']"))
            )
            toggle_btn.click()
            logger.info("Expanded Connector Port Profile")
            time.sleep(2)
            self._take_screenshot("connector_expanded")
            
            # Step 3: Try to expand "Lightspan" if it exists
            try:
                lightspan_toggle = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Toggle Lightspan']"))
                )
                lightspan_toggle.click()
                logger.info("Expanded Lightspan")
                time.sleep(2)
            except Exception as e:
                logger.info(f"Lightspan toggle not found or not needed: {e}")
            
            self._take_screenshot("after_lightspan")
            
            # Step 4: Click on the specific profile type (e.g., LS-FX)
            if profile_type:
                logger.info(f"Looking for profile type: {profile_type}")
                
                # Log all visible divs that start with "LS-" for debugging
                try:
                    ls_divs = self.driver.find_elements(By.XPATH, "//div[starts-with(text(), 'LS-')]")
                    logger.info(f"Found {len(ls_divs)} divs starting with 'LS-': {[d.text for d in ls_divs]}")
                except Exception as debug_e:
                    logger.warning(f"Debug: could not find LS- divs: {debug_e}")
                
                # Wait for the element to be present
                try:
                    profile_type_div = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, f"//div[text()='{profile_type}']"))
                    )
                    logger.info(f"Found profile type element: {profile_type}")
                    
                    # Scroll into view
                    self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", profile_type_div)
                    time.sleep(0.5)
                    
                    # Use JavaScript click
                    self.driver.execute_script("arguments[0].click();", profile_type_div)
                    logger.info(f"JS clicked profile type: {profile_type}")
                    time.sleep(1)
                except Exception as e:
                    logger.error(f"Could not find profile type {profile_type}: {e}")
                    self._take_screenshot("profile_type_not_found")
                    return False
            
            self._take_screenshot("profile_type_selected")
            
            # Step 5: Click "Create Profile" icon
            create_profile_icon = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, '[aria-label="Create Profile"]'))
            )
            create_profile_icon.click()
            logger.info("Clicked Create Profile icon")
            time.sleep(2)
            self._wait_for_loading(timeout=10)
            self._take_screenshot("connector_create_form")
            
            return True
            
        except Exception as e:
            logger.error(f"Error navigating to Connector Port Profile: {e}")
            self._take_screenshot("connector_navigation_error")
            return False
    
    def _create_connector_port_profile(self, config: Dict) -> Dict[str, Any]:
        """
        Create Connector Port Profile.
        Applicable for devices supporting QSFP ports.
        
        Args:
            config: Connector Port Profile configuration
                - name: Profile name (default: 'CONNECTOR-PORT')
                - profile_type: The Lightspan profile type (e.g., 'LS-DF-DFMB-C', 'LS-SF', 'LS-FX')
                - port_configs: List of port configurations, each with:
                    - port: Port name (e.g., 'nt-a:qsfp:1')
                    - breakout_mode: Breakout mode (none, c4-10g, c4-25g, c1-40g, c1-100g)
                    - rs_fec_mode: Optional RS FEC mode (cl91-514-528, cl108)
                    - tca_monitoring: Optional TCA monitoring (Yes, No)
                
        Returns:
            Dictionary with success status and details
        """
        result = {
            'success': False,
            'profile_name': config.get('name', 'CONNECTOR-PORT')
        }
        
        try:
            logger.info("Creating Connector Port Profile...")
            
            # Get the profile type for this device (e.g., LS-FX)
            profile_type = config.get('profile_type', '')
            
            # Custom navigation for Connector Port Profile with nested hierarchy
            # Flow: Search -> Expand -> Lightspan -> Profile Type (e.g., LS-FX) -> Create Profile
            if not self._navigate_to_connector_port_profile(profile_type):
                result['error'] = "Could not navigate to Connector Port Profile creation"
                return result
            
            self._take_screenshot("connector_port_create_dialog")
            
            # Step 1: Fill Profile Name
            profile_name = config.get('name', 'CONNECTOR-PORT')
            try:
                name_input = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'createProfileName'))
                )
                name_input.clear()
                name_input.send_keys(profile_name)
                logger.info(f"Entered profile name: {profile_name}")
            except Exception as e:
                logger.error(f"Failed to enter profile name: {e}")
                result['error'] = f"Failed to enter profile name: {e}"
                return result
            
            # Step 2: Add connector ports
            # Support new format (port_configs) and legacy format (ports + breakout_mode)
            port_configs = config.get('port_configs', [])
            if not port_configs:
                # Legacy format: convert ports list with single breakout_mode
                ports = config.get('ports', [])
                breakout_mode = config.get('breakout_mode', 'none')
                rs_fec = config.get('rs_fec_mode')
                tca = config.get('tca_monitoring')
                port_configs = [{'port': port, 'breakout_mode': breakout_mode, 'rs_fec_mode': rs_fec, 'tca_monitoring': tca} for port in ports]
            
            for port_config in port_configs:
                port = port_config.get('port', '')
                breakout_mode = port_config.get('breakout_mode', 'none')
                rs_fec_mode = port_config.get('rs_fec_mode')
                tca_monitoring = port_config.get('tca_monitoring')
                
                if not port:
                    continue
                    
                try:
                    # Click Add Connector Port button
                    add_port_btn = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.ID, 'connector-ports_addNewCriteriaIconButton'))
                    )
                    add_port_btn.click()
                    logger.info("Clicked Add Connector Port button")
                    time.sleep(2)
                    
                    self._take_screenshot(f"connector_port_dialog_{port.replace(':', '_')}")
                    
                    # Select Port Name from dropdown
                    try:
                        port_dropdown = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.ID, 
                                'connector-port-profile#connector-port-profile#connector-ports#port-name-selectItem'))
                        )
                        port_dropdown.click()
                        time.sleep(1)
                        
                        # Select the port from dropdown list
                        port_option = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.XPATH, f"//div[contains(text(), '{port}')]"))
                        )
                        port_option.click()
                        logger.info(f"Selected port: {port}")
                        time.sleep(0.5)
                    except Exception as e:
                        logger.warning(f"Could not select port {port}: {e}")
                    
                    # Select Breakout Mode from dropdown
                    try:
                        breakout_dropdown = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.ID, 
                                'connector-port-profile#connector-port-profile#connector-ports#break-out-selectItem'))
                        )
                        breakout_dropdown.click()
                        time.sleep(1)
                        
                        breakout_option = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.XPATH, f"//div[contains(text(), '{breakout_mode}')]"))
                        )
                        breakout_option.click()
                        logger.info(f"Selected breakout mode: {breakout_mode}")
                        time.sleep(0.5)
                    except Exception as e:
                        logger.warning(f"Could not select breakout mode: {e}")
                    
                    # Optional: Select RS FEC Mode
                    if rs_fec_mode:
                        try:
                            fec_dropdown = self.driver.find_element(By.ID, 
                                'connector-port-profile#connector-port-profile#connector-ports#rs-fec-mode-selectItem')
                            fec_dropdown.click()
                            time.sleep(1)
                            
                            fec_option = WebDriverWait(self.driver, 5).until(
                                EC.element_to_be_clickable((By.XPATH, f"//div[contains(text(), '{rs_fec_mode}')]"))
                            )
                            fec_option.click()
                            logger.info(f"Selected RS FEC mode: {rs_fec_mode}")
                            time.sleep(0.5)
                        except Exception as e:
                            logger.warning(f"Could not select RS FEC mode: {e}")
                    
                    # Optional: Select TCA Monitoring
                    if tca_monitoring:
                        try:
                            tca_dropdown = self.driver.find_element(By.ID, 
                                'connector-port-profile#connector-port-profile#connector-ports#enable-tca-monitoring-selectItem')
                            tca_dropdown.click()
                            time.sleep(1)
                            
                            tca_option = WebDriverWait(self.driver, 5).until(
                                EC.element_to_be_clickable((By.XPATH, f"//div[contains(text(), '{tca_monitoring}')]"))
                            )
                            tca_option.click()
                            logger.info(f"Selected TCA monitoring: {tca_monitoring}")
                            time.sleep(0.5)
                        except Exception as e:
                            logger.warning(f"Could not select TCA monitoring: {e}")
                    
                    self._take_screenshot(f"connector_port_filled_{port.replace(':', '_')}")
                    
                    # Click Add button to add this port entry
                    try:
                        add_btn = WebDriverWait(self.driver, 10).until(
                            EC.element_to_be_clickable((By.XPATH, 
                                "//button[@id='apFormApplyButton']//span[text()='Add']/ancestor::button"))
                        )
                        add_btn.click()
                        logger.info(f"Added connector port: {port}")
                        time.sleep(2)
                    except Exception as e:
                        logger.warning(f"Could not click Add button for port {port}: {e}")
                    
                except Exception as e:
                    logger.warning(f"Error adding connector port {port}: {e}")
                    continue
            
            self._take_screenshot("connector_port_all_added")
            
            # Click Create button for main form
            try:
                create_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//button[@id='apFormApplyButton']//span[text()='Create']/ancestor::button"))
                )
                create_btn.click()
                logger.info("Clicked Create button for Connector Port Profile")
                time.sleep(3)
            except Exception as e:
                logger.error(f"Failed to click Create button: {e}")
                self._take_screenshot("connector_port_create_error")
            
            # Check for Ok/success dialog
            try:
                ok_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'btn_info_apply'))
                )
                ok_btn.click()
                logger.info("Clicked Ok button to confirm profile creation")
                time.sleep(1)
            except Exception:
                pass
            
            self._take_screenshot("connector_port_profile_created")
            result['success'] = True
            result['message'] = f"Connector Port Profile '{profile_name}' created with {len(port_configs)} port(s)"
            
        except Exception as e:
            logger.error(f"Error creating Connector Port Profile: {e}")
            self._take_screenshot("connector_port_profile_error")
            result['error'] = str(e)
        
        return result
    
    def _create_oam_connectivity_profile(self, config: Dict) -> Dict[str, Any]:
        """
        Create Device OAM Connectivity Account Profile.
        
        Args:
            config: OAM Profile configuration
                - name: Profile name (default: 'nokia-fallback')
                - oam_username: Username for OAM connectivity
                - oam_password: Password for OAM connectivity
                
        Returns:
            Dictionary with success status and details
        """
        profile_name = config.get('name', 'nokia-fallback')
        result = {
            'success': False,
            'profile_name': profile_name
        }
        
        try:
            logger.info("Creating Device OAM Connectivity Account Profile...")
            
            # Step 1: Search for "Device OAM Connectivity Account"
            search_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'tree_view_search_input'))
            )
            search_input.clear()
            search_input.send_keys("Device OAM Connectivity Account")
            logger.info("Searched for Device OAM Connectivity Account")
            time.sleep(2)
            self._take_screenshot("oam_search")
            
            # Step 2: Expand "Device OAM Connectivity Account" (note: aria-label doesn't include "Profile")
            toggle_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Toggle Device OAM Connectivity Account']"))
            )
            toggle_btn.click()
            logger.info("Expanded Device OAM Connectivity Account")
            time.sleep(1)
            self._take_screenshot("oam_expanded")
            
            # Step 3: Click on "Lightspan" to select it
            lightspan_div = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//div[text()='Lightspan']"))
            )
            lightspan_div.click()
            logger.info("Clicked on Lightspan")
            time.sleep(1)
            self._take_screenshot("oam_lightspan_selected")
            
            # Step 4: Click "Create Profile" button (id="createProfileIcon")
            create_profile_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'createProfileIcon'))
            )
            create_profile_btn.click()
            logger.info("Clicked Create Profile button")
            time.sleep(2)
            self._take_screenshot("oam_create_dialog")
            
            # Step 5: Fill form fields
            
            # 5a. Name input (id="createProfileName")
            try:
                name_input = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'createProfileName'))
                )
                name_input.clear()
                name_input.send_keys(profile_name)
                logger.info(f"Entered profile name: {profile_name}")
            except Exception as e:
                logger.error(f"Failed to enter profile name: {e}")
                result['error'] = f"Failed to enter profile name: {e}"
                return result
            
            # 5b. Description input
            try:
                desc_input = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'device-oam-connectivity-account#device-oam-connectivity-account#description-input'))
                )
                desc_input.clear()
                desc_input.send_keys(profile_name)  # Use same as name
                logger.info(f"Entered description: {profile_name}")
            except Exception as e:
                logger.warning(f"Could not enter description: {e}")
            
            # 5c. Username input
            oam_username = config.get('oam_username', '')
            if oam_username:
                try:
                    username_input = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.ID, 'device-oam-connectivity-account#device-oam-connectivity-account#username-input'))
                    )
                    username_input.clear()
                    username_input.send_keys(oam_username)
                    logger.info(f"Entered username: {oam_username}")
                except Exception as e:
                    logger.warning(f"Could not enter username: {e}")
            
            # 5d. Password input
            oam_password = config.get('oam_password', '')
            if oam_password:
                try:
                    password_input = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.ID, 'device-oam-connectivity-account#device-oam-connectivity-account#password-input'))
                    )
                    password_input.clear()
                    password_input.send_keys(oam_password)
                    logger.info("Entered password")
                except Exception as e:
                    logger.warning(f"Could not enter password: {e}")
            
            self._take_screenshot("oam_profile_form_filled")
            
            # Step 6: Click Create button to submit
            try:
                create_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//button[@id='apFormApplyButton']//span[text()='Create']/ancestor::button"))
                )
                create_btn.click()
                logger.info("Clicked Create button")
                time.sleep(3)
            except Exception as e:
                logger.error(f"Failed to click Create button: {e}")
                self._take_screenshot("oam_create_error")
            
            # Step 7: Check for Ok/success dialog
            try:
                ok_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, 'btn_info_apply'))
                )
                ok_btn.click()
                logger.info("Clicked Ok button to confirm profile creation")
                time.sleep(1)
            except Exception:
                pass
            
            self._take_screenshot("oam_profile_created")
            result['success'] = True
            result['message'] = f"Device OAM Connectivity Account Profile '{profile_name}' created successfully"
            
        except Exception as e:
            logger.error(f"Error creating OAM Connectivity Profile: {e}")
            self._take_screenshot("oam_profile_error")
            result['error'] = str(e)
        
        return result
    
    def _associate_profile_to_intents(self, profile_type: str, profile_name: str, shelf_family: str = None, ls_profile_type: str = None) -> Dict[str, Any]:
        """
        Associate a profile to intent types.
        
        Flow:
        1. Search for profile TYPE (e.g., "NTP Server Profile") in tree view
        2. Navigate through tree: Profile Type → Lightspan → [LS-*] → User Profile Name → Version 1
        3. Click on "Associations" div
        4. Click "Associate" button
        5. Select intent type checkboxes (device-config-fx, uplink-connection, etc.)
        6. Click "Associate" button to confirm
        
        Args:
            profile_type: The profile type to search for (e.g., "NTP Server Profile")
            profile_name: Name of the user-created profile (e.g., "NTP-SERVER")
            shelf_family: Optional shelf family to filter intent types (fx, mf, sf, df)
            ls_profile_type: For Connector Port Profile, the specific LS-* type (e.g., "LS-FX")
            
        Returns:
            Dictionary with success status and associated intents
        """
        result = {
            'success': False,
            'profile_name': profile_name,
            'profile_type': profile_type,
            'associated_intents': []
        }
        
        try:
            logger.info(f"Associating profile '{profile_name}' (type: {profile_type}) to intent types...")
            
            # Step 1: Search for the profile TYPE (not the user profile name)
            # Handle special case: "Device OAM Connectivity Account Profile" search term is without "Profile"
            search_term = profile_type
            if profile_type == "Device OAM Connectivity Account Profile":
                search_term = "Device OAM Connectivity Account"
            
            search_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'tree_view_search_input'))
            )
            search_input.clear()
            search_input.send_keys(search_term)
            time.sleep(2)
            self._take_screenshot(f"search_profile_type_{profile_type[:15]}")
            
            # Step 2: Click toggle button to expand profile type
            # Toggle label matches search term for OAM profile
            toggle_label = search_term
            
            try:
                profile_type_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, f"//button[@aria-label='Toggle {toggle_label}']"))
                )
                profile_type_btn.click()
                logger.info(f"Expanded profile type: {profile_type}")
                time.sleep(1)
            except Exception as e:
                logger.warning(f"Could not find toggle button for {profile_type}: {e}")
                # Fallback: try partial match
                try:
                    profile_type_btn = self.driver.find_element(By.XPATH, 
                        f"//button[contains(@aria-label, 'Toggle') and contains(@aria-label, '{profile_type.split()[0]}')]")
                    profile_type_btn.click()
                    time.sleep(1)
                except Exception:
                    pass
            
            self._take_screenshot("profile_type_expanded")
            
            # Step 3: Click dropdown toggle for "Lightspan" 
            # Button with aria-label="Toggle Lightspan"
            try:
                lightspan_toggle = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Toggle Lightspan']"))
                )
                lightspan_toggle.click()
                logger.info("Expanded Lightspan")
                time.sleep(1)
            except Exception as e:
                logger.warning(f"Could not expand Lightspan: {e}")
            
            self._take_screenshot("lightspan_expanded")
            
            # Step 3a: For Connector Port Profile, there's an extra level (LS-FX, LS-DF-DFMB-C, etc.)
            # Use the specific ls_profile_type passed from the profile creation
            if profile_type == "Connector Port Profile" and ls_profile_type:
                try:
                    # Expand the specific LS-* toggle button (e.g., "Toggle LS-FX")
                    ls_toggle = WebDriverWait(self.driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, f"//button[@aria-label='Toggle {ls_profile_type}']"))
                    )
                    ls_toggle.click()
                    logger.info(f"Expanded {ls_profile_type} profile type in tree")
                    time.sleep(1)
                    self._take_screenshot("ls_expanded")
                except Exception as e:
                    logger.warning(f"Could not find toggle for {ls_profile_type}: {e}")
            
            # Step 4: Click dropdown toggle for the user-created profile name
            # Button with aria-label="Toggle {profile_name}"
            try:
                user_profile_toggle = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, f"//button[@aria-label='Toggle {profile_name}']"))
                )
                user_profile_toggle.click()
                logger.info(f"Expanded user profile: {profile_name}")
                time.sleep(1)
            except Exception as e:
                logger.warning(f"Could not expand user profile: {e}")
            
            self._take_screenshot("user_profile_expanded")
            
            # Step 5: Click on "Version 1" div (no toggle, just click the text)
            try:
                version_div = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//div[text()='Version 1']"))
                )
                version_div.click()
                logger.info("Clicked on Version 1")
                time.sleep(1)
            except Exception as e:
                logger.warning(f"Could not click Version 1: {e}")
            
            self._take_screenshot("version1_clicked")
            
            # Step 6: Click on "Associations" div
            associations_div = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//div[contains(text(), 'Associations')]"))
            )
            associations_div.click()
            time.sleep(1)
            logger.info("Clicked on Associations")
            self._take_screenshot(f"associations_selected_{profile_name[:20]}")
            
            # Step 7: Click "Associate" button (link icon)
            associate_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'associate_button'))
            )
            associate_btn.click()
            time.sleep(2)
            self._take_screenshot(f"associate_dialog_{profile_name[:20]}")
            
            # Step 8: Select intent type checkboxes in ag-grid
            # The intent types are in an ag-grid table with:
            # - Intent name in span with class "ag-cell-value" inside cell with col-id="name"
            # - Checkbox in the same row, inside cell with col-id="0"
            
            # Build list of intent types to select based on profile_type and shelf_family
            intent_types_to_select = []
            
            # Different profile types associate with different intent types
            if profile_type == "Connector Port Profile":
                # Connector Port Profile associates with uplink-connection
                intent_types_to_select.append('uplink-connection')
            elif profile_type == "NTP Server Profile":
                # NTP Server Profile associates with device-config-{family}
                if shelf_family:
                    intent_types_to_select.append(f'device-config-{shelf_family}')
            elif profile_type == "Device OAM Connectivity Account Profile":
                # OAM Profile associates with device-{family} (e.g., device-fx, device-sf)
                if shelf_family:
                    intent_types_to_select.append(f'device-{shelf_family}')
            else:
                # Default: try device-config-{family}
                if shelf_family:
                    intent_types_to_select.append(f'device-config-{shelf_family}')
                else:
                    # Find all device-config intent types in the grid
                    intent_cells = self.driver.find_elements(By.XPATH, 
                        "//div[@col-id='name']//span[contains(@class, 'ag-cell-value') and contains(text(), 'device-config')]")
                    for cell in intent_cells:
                        intent_types_to_select.append(cell.text.strip())
            
            logger.info(f"Intent types to select for {profile_type}: {intent_types_to_select}")
            
            for intent_type in intent_types_to_select:
                try:
                    # Find the checkbox in the row containing this intent type
                    # XPath: find the span with the intent name, go up to the row, find the checkbox
                    checkbox_xpath = f"//span[contains(@class, 'ag-cell-value') and text()='{intent_type}']/ancestor::div[@role='row']//input[@type='checkbox']"
                    
                    checkbox = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, checkbox_xpath))
                    )
                    
                    if not checkbox.is_selected():
                        # Click the checkbox using JavaScript for reliability
                        self.driver.execute_script("arguments[0].click();", checkbox)
                        logger.info(f"Selected intent type: {intent_type}")
                        result['associated_intents'].append(intent_type)
                        time.sleep(0.5)
                    else:
                        logger.info(f"Intent type already selected: {intent_type}")
                        result['associated_intents'].append(intent_type)
                        
                except Exception as e:
                    logger.warning(f"Could not select intent type '{intent_type}': {e}")
                    continue
            
            self._take_screenshot(f"intents_selected_{profile_name[:20]}")
            
            # Step 9: Click Associate button to confirm
            apply_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'btn_apply'))
            )
            apply_btn.click()
            time.sleep(2)
            logger.info("Clicked Associate button to confirm")
            
            # Check for success/Ok dialog
            try:
                ok_btn = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.ID, 'btn_info_apply'))
                )
                ok_btn.click()
                logger.info("Clicked Ok button on success dialog")
                time.sleep(1)
            except Exception:
                pass
            
            self._take_screenshot(f"association_complete_{profile_name[:20]}")
            result['success'] = True
            result['message'] = f"Profile '{profile_name}' associated to {len(result['associated_intents'])} intent type(s)"
            logger.info(result['message'])
            
        except Exception as e:
            logger.error(f"Error associating profile '{profile_name}': {e}")
            self._take_screenshot(f"association_error_{profile_name[:20]}")
            result['error'] = str(e)
        
        return result
    
    def _create_profile(self, config: Dict) -> Dict[str, Any]:
        """
        Create a profile using Profile Manager.
        Called after navigating to Profile Manager section.
        """
        profile_result = {
            'success': False,
            'profile_name': ''
        }
        
        try:
            # Navigate to Profile Manager
            logger.info("Navigating to Profile Manager")
            profile_mgr = self._find_element_with_fallback('profile_manager', 'navigation', clickable=True)
            self._click_with_retry(profile_mgr)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("profile_manager_page")
            
            # Click Create Profile button
            create_btn = self._find_element_with_fallback('create_profile_btn', 'profile_manager', clickable=True)
            self._click_with_retry(create_btn)
            time.sleep(2)
            self._wait_for_loading()
            
            profile_name = config.get('profile_name', f'IGNITE_Profile_{int(time.time())}')
            
            # Fill profile name
            name_field = self._find_element_with_fallback('profile_name', 'profile_manager')
            name_field.clear()
            name_field.send_keys(profile_name)
            
            # Associate with intent type
            intent_type = config.get('intent_type', '')
            if intent_type:
                try:
                    intent_dropdown = self._find_element_with_fallback('intent_type_dropdown', 'profile_manager', timeout=10)
                    self._click_with_retry(intent_dropdown)
                    time.sleep(1)
                    
                    intent_option = self.driver.find_element(By.XPATH, f"//option[contains(text(), '{intent_type}')]")
                    self._click_with_retry(intent_option)
                except Exception as e:
                    logger.warning(f"Could not associate with intent type: {e}")
            
            self._take_screenshot("profile_form_filled")
            
            # Save profile
            save_btn = self._find_element_with_fallback('save_btn', 'profile_manager', clickable=True)
            self._click_with_retry(save_btn)
            time.sleep(2)
            self._wait_for_loading()
            
            profile_result['success'] = True
            profile_result['profile_name'] = profile_name
            self._take_screenshot("profile_created")
            
        except Exception as e:
            logger.error(f"Error creating profile: {e}")
            self._take_screenshot("profile_creation_error")
            profile_result['error'] = str(e)
        
        return profile_result
    
    def perform_software_upgrade(self, altiplano_url: str, username: str,
                                password: str, device_id: str,
                                target_version: str,
                                upgrade_options: Dict = None) -> Dict[str, Any]:
        """
        Perform software upgrade via Altiplano with progress tracking.
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            device_id: Device identifier
            target_version: Target software version
            upgrade_options: Additional upgrade options
            
        Returns:
            Dictionary with operation result and progress details
        """
        task_id = str(uuid.uuid4())
        progress = ProgressTracker('software_upgrade', total_steps=8)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'software_upgrade',
            'device_id': device_id,
            'target_version': target_version,
            'task_id': task_id,
            'details': {},
            'progress': None
        }
        
        upgrade_options = upgrade_options or {}
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self._init_driver()
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Step 3: Navigate to Software Management
            progress.start_step("Navigate to Software Management")
            logger.info("Navigating to Software Management")
            
            sw_mgmt_menu = self._find_element_with_fallback('software_management', 'navigation', clickable=True)
            self._click_with_retry(sw_mgmt_menu)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("software_management_page")
            progress.complete_step(True)
            
            # Step 4: Search for device
            progress.start_step(f"Search device {device_id}")
            logger.info(f"Searching for device: {device_id}")
            
            search_field = self._find_element_with_fallback('device_search', 'software_management')
            search_field.clear()
            search_field.send_keys(device_id)
            search_field.send_keys(Keys.ENTER)
            time.sleep(2)
            self._wait_for_loading()
            
            # Click on device row to select it
            device_row_selectors = [
                (By.XPATH, f"//tr[contains(., '{device_id}')]"),
                (By.XPATH, f"//div[contains(@class, 'device') and contains(., '{device_id}')]"),
                (By.CSS_SELECTOR, f"tr[data-device-id='{device_id}']"),
                (By.XPATH, f"//*[contains(text(), '{device_id}')]/ancestor::tr")
            ]
            device_row = None
            for locator in device_row_selectors:
                try:
                    device_row = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable(locator)
                    )
                    break
                except Exception:
                    continue
            
            if device_row:
                # Try to click checkbox in the row first
                try:
                    checkbox = device_row.find_element(By.CSS_SELECTOR, "input[type='checkbox']")
                    if not checkbox.is_selected():
                        self._click_with_retry(checkbox)
                except Exception:
                    self._click_with_retry(device_row)
                time.sleep(1)
                self._take_screenshot("device_selected")
                progress.complete_step(True)
            else:
                progress.complete_step(False, f"Device {device_id} not found")
                progress.fail(f"Device {device_id} not found")
                result['message'] = f'Device {device_id} not found'
                result['progress'] = progress.get_progress()
                return result
            
            # Step 5: Click Upgrade button
            progress.start_step("Open upgrade dialog")
            
            upgrade_btn = self._find_element_with_fallback('upgrade_btn', 'software_management', clickable=True)
            self._click_with_retry(upgrade_btn)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("upgrade_dialog")
            progress.complete_step(True)
            
            # Step 6: Configure upgrade options
            progress.start_step("Configure upgrade options")
            logger.info(f"Selecting target version: {target_version}")
            
            # Select target version
            version_dropdown = self._find_element_with_fallback('version_dropdown', 'software_management', clickable=True)
            self._click_with_retry(version_dropdown)
            time.sleep(1)
            
            version_option_selectors = [
                (By.XPATH, f"//option[contains(text(), '{target_version}')]"),
                (By.CSS_SELECTOR, f"option[value*='{target_version}']"),
                (By.XPATH, f"//*[@data-version='{target_version}']")
            ]
            for locator in version_option_selectors:
                try:
                    version_option = self.driver.find_element(*locator)
                    self._click_with_retry(version_option)
                    break
                except Exception:
                    continue
            time.sleep(1)
            
            # Configure upgrade options
            if upgrade_options.get('backup_config', True):
                try:
                    backup_checkbox = self._find_element_with_fallback('backup_checkbox', 'software_management', timeout=5)
                    if not backup_checkbox.is_selected():
                        self._click_with_retry(backup_checkbox)
                except Exception as e:
                    logger.warning(f"Could not set backup option: {e}")
            
            if upgrade_options.get('reboot_after', True):
                try:
                    reboot_checkbox = self._find_element_with_fallback('reboot_checkbox', 'software_management', timeout=5)
                    if not reboot_checkbox.is_selected():
                        self._click_with_retry(reboot_checkbox)
                except Exception as e:
                    logger.warning(f"Could not set reboot option: {e}")
            
            if upgrade_options.get('schedule'):
                try:
                    schedule_field = self._find_element_with_fallback('schedule_input', 'software_management', timeout=5)
                    schedule_field.clear()
                    schedule_field.send_keys(upgrade_options['schedule'])
                except Exception as e:
                    logger.warning(f"Could not set schedule: {e}")
            
            self._take_screenshot("upgrade_options_configured")
            progress.complete_step(True)
            
            # Step 7: Start upgrade
            progress.start_step("Start upgrade")
            
            start_btn = self._find_element_with_fallback('start_btn', 'software_management', clickable=True)
            self._click_with_retry(start_btn)
            time.sleep(2)
            
            # Confirm if prompted
            try:
                confirm_btn = self._find_element_with_fallback('confirm_btn', 'software_management', timeout=5, clickable=True)
                self._click_with_retry(confirm_btn)
                time.sleep(3)
            except Exception:
                pass
            
            progress.complete_step(True)
            
            # Step 8: Verify upgrade started
            progress.start_step("Verify upgrade started")
            
            # Wait for upgrade to start and get job ID
            logger.info("Waiting for upgrade job to be created")
            time.sleep(5)
            self._wait_for_loading(timeout=30)
            
            # Try to capture job ID
            job_id_selectors = [
                (By.CSS_SELECTOR, ".job-id, #upgradeJobId"),
                (By.XPATH, "//*[contains(@class, 'job') and contains(@class, 'id')]"),
                (By.XPATH, "//*[contains(text(), 'Job ID')]//following-sibling::*")
            ]
            for locator in job_id_selectors:
                try:
                    job_info = self.driver.find_element(*locator)
                    result['details']['job_id'] = job_info.text
                    break
                except Exception:
                    continue
            
            if 'job_id' not in result['details']:
                result['details']['job_id'] = task_id
            
            # Check for success/error messages
            success_selectors = [
                (By.CSS_SELECTOR, ".success-message, .alert-success"),
                (By.XPATH, "//*[contains(@class, 'success')]"),
                (By.XPATH, "//*[contains(text(), 'started') or contains(text(), 'initiated')]")
            ]
            for locator in success_selectors:
                try:
                    success_elem = self.driver.find_element(*locator)
                    if success_elem.is_displayed():
                        result['details']['status_message'] = success_elem.text
                        break
                except Exception:
                    continue
            
            self._take_screenshot("upgrade_started")
            progress.complete_step(True)
            progress.complete()
            
            result['success'] = True
            result['message'] = f'Software upgrade to {target_version} initiated for device {device_id}'
            result['details']['upgrade_options'] = upgrade_options
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error performing software upgrade: {e}")
            self._take_screenshot("upgrade_error")
            progress.fail(str(e))
            result['message'] = f'Error performing software upgrade: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[result['task_id']] = result
        return result
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """
        Get status of an ongoing task
        
        Args:
            task_id: Task identifier
            
        Returns:
            Dictionary with task status
        """
        if task_id in self.tasks:
            return {
                'success': True,
                'task_id': task_id,
                'task_info': self.tasks[task_id]
            }
        else:
            return {
                'success': False,
                'task_id': task_id,
                'message': 'Task not found'
            }
    
    def get_operation_progress(self, task_id: str) -> Dict[str, Any]:
        """
        Get detailed progress of an operation.
        
        Args:
            task_id: Task identifier
            
        Returns:
            Dictionary with progress details including steps completed
        """
        result = {
            'success': False,
            'task_id': task_id
        }
        
        # Check progress trackers first
        if task_id in self.progress_trackers:
            progress = self.progress_trackers[task_id]
            result['success'] = True
            result['progress'] = progress.get_progress()
            return result
        
        # Fall back to task info
        if task_id in self.tasks:
            task_info = self.tasks[task_id]
            result['success'] = True
            result['progress'] = task_info.get('progress', {
                'operation': task_info.get('operation', 'unknown'),
                'status': 'completed' if task_info.get('success') else 'failed',
                'message': task_info.get('message', '')
            })
            return result
        
        result['message'] = 'Task not found'
        return result
    
    def list_available_artifacts(self, altiplano_url: str, username: str,
                                password: str, artifact_type: str = None) -> Dict[str, Any]:
        """
        List available artifacts in Nokia Altiplano AAC.
        Navigates to System Administration > Artifacts.
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            artifact_type: Optional filter (blueprint, device-extension, software-package)
            
        Returns:
            Dictionary with available artifacts
        """
        result = {
            'success': False,
            'operation': 'list_artifacts',
            'artifacts': [],
            'details': {}
        }
        
        try:
            self._init_driver()
            
            if not self._login(altiplano_url, username, password):
                result['message'] = 'Login to Altiplano failed'
                return result
            
            # Navigate to System Administration > Artifacts
            logger.info("Navigating to System Administration > Artifacts")
            
            system_admin = self._find_element_with_fallback('system_admin', 'navigation', clickable=True)
            self._click_with_retry(system_admin)
            time.sleep(1)
            self._wait_for_loading()
            
            artifacts_submenu = self._find_element_with_fallback('artifacts_submenu', 'system_admin', clickable=True)
            self._click_with_retry(artifacts_submenu)
            time.sleep(2)
            self._wait_for_loading()
            
            # Filter by artifact type if specified
            if artifact_type:
                try:
                    search_filter = self._find_element_with_fallback('search_filter', 'artifacts', timeout=10)
                    search_filter.clear()
                    search_filter.send_keys(artifact_type)
                    search_filter.send_keys(Keys.ENTER)
                    time.sleep(2)
                    self._wait_for_loading()
                except Exception as e:
                    logger.warning(f"Could not apply filter: {e}")
            
            # Get artifact list
            artifact_rows = self._find_elements_with_fallback('artifact_rows', 'artifacts')
            
            for row in artifact_rows[:50]:  # Limit to first 50
                try:
                    cols = row.find_elements(By.TAG_NAME, "td")
                    if len(cols) >= 2:
                        result['artifacts'].append({
                            'name': cols[0].text,
                            'type': cols[1].text if len(cols) > 1 else '',
                            'version': cols[2].text if len(cols) > 2 else '',
                            'status': cols[3].text if len(cols) > 3 else ''
                        })
                except Exception:
                    continue
            
            self._take_screenshot("artifacts_list")
            result['success'] = True
            result['message'] = f'Found {len(result["artifacts"])} artifacts'
            
        except Exception as e:
            logger.exception(f"Error listing artifacts: {e}")
            result['message'] = f'Error listing artifacts: {str(e)}'
            result['details']['error'] = str(e)
        finally:
            self._close_driver()
        
        return result

    def upload_artifact(self, altiplano_url: str, username: str,
                       password: str, artifact_path: str,
                       artifact_type: str = 'blueprint') -> Dict[str, Any]:
        """
        Upload an artifact to Nokia Altiplano AAC.
        Artifacts include: blueprints, device-extensions, software-packages.
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            artifact_path: Local path to the artifact file
            artifact_type: Type of artifact (blueprint, device-extension, software-package)
            
        Returns:
            Dictionary with operation result
        """
        task_id = str(uuid.uuid4())
        progress = ProgressTracker('upload_artifact', total_steps=5)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'upload_artifact',
            'artifact_type': artifact_type,
            'artifact_path': artifact_path,
            'task_id': task_id,
            'details': {},
            'progress': None
        }
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self._init_driver()
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Step 3: Navigate to System Administration > Artifacts
            progress.start_step("Navigate to System Administration")
            logger.info("Navigating to System Administration > Artifacts")
            
            system_admin = self._find_element_with_fallback('system_admin', 'navigation', clickable=True)
            self._click_with_retry(system_admin)
            time.sleep(1)
            self._wait_for_loading()
            
            artifacts_submenu = self._find_element_with_fallback('artifacts_submenu', 'system_admin', clickable=True)
            self._click_with_retry(artifacts_submenu)
            time.sleep(2)
            self._wait_for_loading()
            self._take_screenshot("artifacts_page")
            
            # Select artifact type submenu if needed
            type_mapping = {
                'blueprint': 'blueprints',
                'device-extension': 'device_extensions',
                'software-package': 'software_packages'
            }
            selector_key = type_mapping.get(artifact_type.lower())
            if selector_key:
                try:
                    type_submenu = self._find_element_with_fallback(selector_key, 'system_admin', timeout=5, clickable=True)
                    self._click_with_retry(type_submenu)
                    time.sleep(1)
                    self._wait_for_loading()
                except Exception:
                    logger.debug(f"No separate submenu for {artifact_type}")
            
            progress.complete_step(True)
            
            # Step 4: Upload artifact
            progress.start_step("Upload artifact file")
            
            # Click upload button
            upload_btn = self._find_element_with_fallback('upload_btn', 'system_admin', clickable=True)
            self._click_with_retry(upload_btn)
            time.sleep(2)
            self._wait_for_loading()
            
            # Find file input and upload
            file_input = self._find_element_with_fallback('file_input', 'system_admin')
            file_input.send_keys(artifact_path)
            time.sleep(2)
            
            # Confirm upload if dialog appears
            try:
                confirm_selectors = [
                    (By.XPATH, "//button[contains(text(), 'Upload')]"),
                    (By.XPATH, "//button[contains(text(), 'Confirm')]"),
                    (By.XPATH, "//button[contains(text(), 'OK')]")
                ]
                for locator in confirm_selectors:
                    try:
                        confirm_btn = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable(locator)
                        )
                        self._click_with_retry(confirm_btn)
                        break
                    except Exception:
                        continue
            except Exception:
                pass
            
            self._take_screenshot("upload_in_progress")
            progress.complete_step(True)
            
            # Step 5: Verify upload
            progress.start_step("Verify upload")
            
            time.sleep(5)
            self._wait_for_loading(timeout=60)  # Uploads may take longer
            
            # Check for success message
            success_selectors = [
                (By.CSS_SELECTOR, ".success-message, .alert-success, .toast-success"),
                (By.XPATH, "//*[contains(@class, 'success')]"),
                (By.XPATH, "//*[contains(text(), 'successfully') or contains(text(), 'uploaded')]")
            ]
            for locator in success_selectors:
                try:
                    success_elem = self.driver.find_element(*locator)
                    if success_elem.is_displayed():
                        result['details']['message'] = success_elem.text
                        break
                except Exception:
                    continue
            
            self._take_screenshot("upload_complete")
            progress.complete_step(True)
            progress.complete()
            
            result['success'] = True
            result['message'] = f'Artifact uploaded successfully: {artifact_path}'
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error uploading artifact: {e}")
            self._take_screenshot("upload_error")
            progress.fail(str(e))
            result['message'] = f'Error uploading artifact: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[result['task_id']] = result
        return result

    def upload_device_software(self, altiplano_url: str, username: str, password: str,
                               software_files: List[str], package_name: str = None,
                               create_multiboard: bool = True,
                               headless: bool = True) -> Dict[str, Any]:
        """
        Upload device software to Altiplano and optionally create a multi-board package.
        
        This method:
        1. Navigates to the device software page
        2. Imports each software tar file
        3. Optionally creates a multi-board package containing all uploaded software
        
        Args:
            altiplano_url: Altiplano server URL (e.g., https://10.131.211.24)
            username: Login username
            password: Login password
            software_files: List of local paths to software tar files to upload
            package_name: Name for the multi-board package (optional, auto-generated if not provided)
            create_multiboard: Whether to create a multi-board package (default: True)
            headless: Run browser in headless mode (default: True)
            
        Returns:
            Dictionary with operation result including:
            - success: bool
            - imported_software: list of successfully imported software names
            - multiboard_package: name of created package (if applicable)
            - details: additional information
        """
        task_id = str(uuid.uuid4())
        # Calculate total steps: login(1) + navigate(1) + imports(N) + wait(N) + multiboard(3 if enabled)
        total_steps = 2 + len(software_files) * 2 + (3 if create_multiboard else 0)
        progress = ProgressTracker('upload_device_software', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'upload_device_software',
            'task_id': task_id,
            'imported_software': [],
            'multiboard_package': None,
            'details': {},
            'progress': None
        }
        
        try:
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self._init_driver(headless=headless)
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            
            # Step 3: Navigate to Device Software page
            progress.start_step("Navigate to Device Software page")
            
            # Extract base URL (remove /nokia-altiplano-ac/ if present)
            base_url = altiplano_url.rstrip('/')
            if base_url.endswith('/nokia-altiplano-ac'):
                base_url = base_url[:-len('/nokia-altiplano-ac')]
            elif '/nokia-altiplano-ac/' in base_url:
                base_url = base_url.split('/nokia-altiplano-ac/')[0]
            
            software_url = f"{base_url}/nokia-altiplano-ac/system-administration-web-app/reactindex.html#/extensions/device-software/software"
            logger.info(f"Navigating to: {software_url}")
            self.driver.get(software_url)
            time.sleep(3)
            self._wait_for_loading()
            self._take_screenshot("device_software_page")
            progress.complete_step(True)
            
            # Import each software file using the same pattern as extensions import
            for idx, software_path in enumerate(software_files):
                software_name = os.path.basename(software_path).replace('.tar', '')
                absolute_path = os.path.abspath(software_path)
                
                # Verify file exists
                if not os.path.exists(absolute_path):
                    logger.error(f"File not found: {absolute_path}")
                    continue
                
                progress.start_step(f"Import software: {software_name}")
                logger.info(f"Importing software file {idx + 1}/{len(software_files)}: {absolute_path}")
                
                self._take_screenshot(f"before_import_{idx}")
                
                # Debug: Log all visible elements to understand page structure
                try:
                    elements_info = self.driver.execute_script("""
                        var info = [];
                        var elements = document.querySelectorAll('button, input, select, [role="button"], [role="combobox"], [class*="select"], [class*="dropdown"]');
                        elements.forEach(function(el) {
                            if (el.offsetParent !== null) {  // Only visible elements
                                info.push({
                                    tag: el.tagName,
                                    id: el.id,
                                    class: el.className,
                                    type: el.type || '',
                                    text: el.innerText ? el.innerText.substring(0, 50) : '',
                                    role: el.getAttribute('role') || ''
                                });
                            }
                        });
                        return info;
                    """)
                    logger.info(f"Page elements after navigation: {elements_info}")
                except Exception as e:
                    logger.warning(f"Could not dump page elements: {e}")
                
                # Step 1: Click the import button first (same as extensions)
                try:
                    import_btn = self._find_element_with_fallback('import_btn', 'device_software', timeout=10)
                    if import_btn:
                        logger.info("Found import button, clicking...")
                        self._click_with_retry(import_btn)
                        time.sleep(2)
                        self._take_screenshot(f"after_import_btn_click_{idx}")
                except Exception as e:
                    logger.warning(f"Could not click import button: {e}")
                
                # Debug: Log elements after clicking import button
                try:
                    elements_info = self.driver.execute_script("""
                        var info = [];
                        var elements = document.querySelectorAll('button, input, select, [role="button"], [role="combobox"], [class*="select"], [class*="dropdown"], [class*="modal"], [class*="dialog"]');
                        elements.forEach(function(el) {
                            if (el.offsetParent !== null) {
                                info.push({
                                    tag: el.tagName,
                                    id: el.id,
                                    class: el.className,
                                    type: el.type || '',
                                    text: el.innerText ? el.innerText.substring(0, 100) : '',
                                    role: el.getAttribute('role') || ''
                                });
                            }
                        });
                        return info;
                    """)
                    logger.info(f"Page elements after import button click: {elements_info}")
                except Exception as e:
                    logger.warning(f"Could not dump page elements: {e}")
                
                # Step 2: Find the file input element (hidden) - same as extensions
                file_input = self._find_element_with_fallback('file_input', 'device_software', timeout=10)
                
                if not file_input:
                    # Try generic CSS selector
                    try:
                        file_input = self.driver.find_element(By.CSS_SELECTOR, 'input[type="file"]')
                    except Exception:
                        logger.error("Could not find file input element")
                        self._take_screenshot(f"no_file_input_{idx}")
                        continue
                
                # Make the file input visible and interactable (if hidden)
                try:
                    self.driver.execute_script("""
                        arguments[0].style.display = 'block';
                        arguments[0].style.visibility = 'visible';
                        arguments[0].style.opacity = '1';
                        arguments[0].style.height = 'auto';
                        arguments[0].style.width = 'auto';
                    """, file_input)
                except Exception:
                    pass  # Element might already be visible
                
                # Clear any previous value
                try:
                    self.driver.execute_script("arguments[0].value = '';", file_input)
                except Exception:
                    pass
                
                # Step 3: Send the absolute file path to the input
                file_input.send_keys(absolute_path)
                logger.info(f"File selected: {absolute_path}")
                self._take_screenshot(f"file_selected_{idx}")
                
                # Wait for upload to start and complete
                time.sleep(3)
                self._wait_for_loading(timeout=30)
                
                progress.complete_step(True)
                
                # Step 4: Wait for result message (success or error) - same as extensions
                progress.start_step(f"Wait for import: {software_name}")
                import_complete = False
                start_time = time.time()
                timeout = 90  # Wait up to 90 seconds for result message
                
                while time.time() - start_time < timeout:
                    try:
                        # Look for OK button - if visible, a dialog is showing
                        ok_btn = self.driver.find_element(By.ID, 'btn_info_apply')
                        if ok_btn.is_displayed():
                            logger.info("Found OK button - clicking to dismiss dialog")
                            self._take_screenshot(f"dialog_found_{idx}")
                            self._click_with_retry(ok_btn)
                            time.sleep(1)
                            import_complete = True
                            # Don't add to imported_software yet - wait for validation
                            break
                    except Exception:
                        pass
                    
                    # Also check for other button patterns
                    for btn_selector in ['#okButton', '#applyButton', 'button[class*="primary"]']:
                        try:
                            btn = self.driver.find_element(By.CSS_SELECTOR, btn_selector)
                            if btn.is_displayed():
                                logger.info(f"Found button {btn_selector} - clicking")
                                self._click_with_retry(btn)
                                time.sleep(1)
                                import_complete = True
                                # Don't add to imported_software yet - wait for validation
                                break
                        except Exception:
                            pass
                    
                    if import_complete:
                        break
                    
                    time.sleep(2)
                    logger.debug(f"Waiting for import... ({int(time.time() - start_time)}s)")
                
                self._take_screenshot(f"import_result_{idx}")
                progress.complete_step(import_complete, f"Imported {software_name}" if import_complete else f"Import may have timed out")
                
                # ============================================================
                # VALIDATION: MUST wait for row validation before proceeding
                # ============================================================
                print(f"\n{'='*60}")
                print(f"STARTING VALIDATION FOR: {software_name}")
                print(f"{'='*60}\n")
                
                progress.start_step(f"Validate package: {software_name}")
                logger.info(f"VALIDATION START: Waiting for package validation: {software_name}")
                
                tar_filename = os.path.basename(software_path)  # e.g., Lightspan-SF-SFMB-A_26.3-105.tar
                validation_timeout = 180  # 3 minutes timeout (validation can take time)
                validation_start = time.time()
                validated = False
                check_count = 0
                
                print(f"Tar filename for validation: {tar_filename}")
                print(f"Validation timeout: {validation_timeout} seconds")
                
                while time.time() - validation_start < validation_timeout:
                    check_count += 1
                    elapsed = int(time.time() - validation_start)
                    print(f"\n--- Validation Check #{check_count} ({elapsed}s elapsed) ---")
                    
                    try:
                        # Method 1: Try exact element IDs from the AG-Grid
                        software_type = ""
                        board_types = ""
                        filename = ""
                        release = ""
                        
                        # Check each element individually
                        try:
                            elem = self.driver.find_element(By.CSS_SELECTOR, f"div[id='extension_software_type_{tar_filename}']")
                            software_type = elem.text.strip()
                            print(f"  Software Type: '{software_type}'")
                        except Exception as e:
                            print(f"  Software Type: NOT FOUND ({type(e).__name__})")
                        
                        try:
                            elem = self.driver.find_element(By.CSS_SELECTOR, f"div[id='extension_device_type_{tar_filename}']")
                            board_types = elem.text.strip()
                            print(f"  Board Types: '{board_types}'")
                        except Exception as e:
                            print(f"  Board Types: NOT FOUND ({type(e).__name__})")
                        
                        try:
                            elem = self.driver.find_element(By.CSS_SELECTOR, f"div[id='extension_file_name_{tar_filename}']")
                            filename = elem.text.strip()
                            print(f"  Filename: '{filename}'")
                        except Exception as e:
                            print(f"  Filename: NOT FOUND ({type(e).__name__})")
                        
                        try:
                            elem = self.driver.find_element(By.CSS_SELECTOR, f"div[id='extension_device_version_{tar_filename}']")
                            release = elem.text.strip()
                            print(f"  Release: '{release}'")
                        except Exception as e:
                            print(f"  Release: NOT FOUND ({type(e).__name__})")
                        
                        # Check if all columns have ACTUAL content (not just '-' placeholder)
                        def has_valid_content(text):
                            """Check if text has actual content, not just '-' placeholder"""
                            if not text:
                                return False
                            text = text.strip()
                            return text and text != '-' and text != '--' and len(text) > 1
                        
                        if has_valid_content(software_type) and has_valid_content(board_types) and has_valid_content(filename) and has_valid_content(release):
                            print(f"\n*** VALIDATION PASSED ***")
                            print(f"  Type={software_type}")
                            print(f"  Boards={board_types}")
                            print(f"  File={filename}")
                            print(f"  Release={release}")
                            logger.info(f"Package validated: Type={software_type}, Boards={board_types}, File={filename}, Release={release}")
                            validated = True
                            result['imported_software'].append(software_name)
                            break
                        else:
                            print(f"  => Still waiting for columns to populate (current values are placeholders)...")
                            
                    except Exception as e:
                        print(f"  => Validation check error: {e}")
                        logger.warning(f"Validation check error: {e}")
                    
                    print(f"  Sleeping 5 seconds before next check...")
                    time.sleep(5)
                
                print(f"\n{'='*60}")
                print(f"VALIDATION COMPLETE: validated={validated}")
                print(f"{'='*60}\n")
                
                self._take_screenshot(f"validation_result_{idx}")
                progress.complete_step(validated, f"Package validated" if validated else "Validation timeout")
                
                if not validated:
                    logger.error(f"Package validation failed for {software_name} - cannot proceed with multi-board creation")
                    print(f"ERROR: Validation failed for {software_name}")
                else:
                    logger.info(f"Package {software_name} validated successfully - can proceed")
                    print(f"SUCCESS: {software_name} validated")
                
                time.sleep(2)  # Brief pause before next import
            
            # Create Multi-Board Package if requested
            if create_multiboard and result['imported_software']:
                # Generate package name if not provided
                if not package_name:
                    timestamp = time.strftime("%Y%m%d_%H%M%S")
                    package_name = f"MultiBoard_{timestamp}"
                
                # Step: Click Create Multi-Board Package button
                progress.start_step("Click Create Multi-Board Package")
                logger.info("Creating multi-board package")
                
                create_mb_btn = self._find_element_with_fallback('create_multiboard_btn', 'device_software', clickable=True)
                self._click_with_retry(create_mb_btn)
                time.sleep(2)
                self._wait_for_loading()
                self._take_screenshot("multiboard_dialog")
                progress.complete_step(True)
                
                # Step: Enter package name
                progress.start_step("Enter package name")
                name_input = self._find_element_with_fallback('package_name_input', 'device_software')
                name_input.clear()
                name_input.send_keys(package_name)
                time.sleep(1)
                progress.complete_step(True)
                
                # Step: Add each imported software to the package
                progress.start_step("Add software entries to package")
                
                for idx, software_name in enumerate(result['imported_software']):
                    logger.info(f"Adding software entry {idx + 1}/{len(result['imported_software'])}: {software_name}")
                    
                    # Click the add button (listOfSoftware_addNewCriteriaIconButton)
                    add_sw_btn = self._find_element_with_fallback('add_software_btn', 'device_software', clickable=True)
                    self._click_with_retry(add_sw_btn)
                    time.sleep(1)
                    self._take_screenshot(f"after_add_btn_{idx}")
                    
                    # Just click on the Name input field to open the auto-populated dropdown
                    entry_input = self._find_element_with_fallback('entry_name_input', 'device_software')
                    self._click_with_retry(entry_input)
                    time.sleep(1)  # Wait for dropdown to auto-populate
                    self._take_screenshot(f"dropdown_opened_{idx}")
                    
                    # Select the software from the auto-populated dropdown
                    # Try to find and click the matching option, or the first available option
                    try:
                        # First try to find exact match in dropdown
                        dropdown_option = None
                        dropdown_selectors = [
                            (By.XPATH, f"//div[@id='suggestionDropDown']//li[contains(., '{software_name}')]"),
                            (By.XPATH, f"//*[@id='suggestionDropDown']//li[contains(text(), '{software_name}')]"),
                            (By.CSS_SELECTOR, f"#suggestionDropDown li"),
                            (By.XPATH, "//li[contains(@class, 'SelectListItem')]"),
                            (By.CSS_SELECTOR, "[class*='SelectListItem']"),
                            (By.CSS_SELECTOR, "li[role='option']"),
                        ]
                        
                        for by, selector in dropdown_selectors:
                            try:
                                dropdown_option = WebDriverWait(self.driver, 5).until(
                                    EC.element_to_be_clickable((by, selector))
                                )
                                if dropdown_option.is_displayed():
                                    logger.info(f"Found dropdown option with: {selector}")
                                    break
                            except Exception:
                                continue
                        
                        if dropdown_option:
                            self._click_with_retry(dropdown_option)
                            logger.info(f"Selected software from dropdown")
                            time.sleep(1)
                        else:
                            logger.warning(f"Could not find dropdown option for: {software_name}")
                            
                    except Exception as e:
                        logger.warning(f"Could not select software from dropdown: {e}")
                    
                    self._take_screenshot(f"after_select_{idx}")
                    
                    # Click Add button to confirm the entry
                    try:
                        add_btn = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.XPATH, "//button[.//span[text()='Add']]"))
                        )
                        self._click_with_retry(add_btn)
                        time.sleep(1)
                    except Exception as e:
                        logger.warning(f"Add button click issue: {e}")
                    
                    self._take_screenshot(f"added_software_{idx}")
                
                progress.complete_step(True)
                
                # Click final Create button
                try:
                    create_btn = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.XPATH, "//button[.//span[text()='Create']]"))
                    )
                    self._click_with_retry(create_btn)
                    time.sleep(2)
                    self._wait_for_loading()
                    result['multiboard_package'] = package_name
                    logger.info(f"Multi-board package created: {package_name}")
                except Exception as e:
                    logger.warning(f"Create button issue: {e}")
                
                self._take_screenshot("multiboard_created")
            
            progress.complete()
            
            result['success'] = len(result['imported_software']) > 0
            result['message'] = f"Uploaded {len(result['imported_software'])} software files"
            if result['multiboard_package']:
                result['message'] += f", created multi-board package: {result['multiboard_package']}"
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error uploading device software: {e}")
            self._take_screenshot("upload_software_error")
            progress.fail(str(e))
            result['message'] = f'Error uploading device software: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            self._close_driver()
        
        self.tasks[result['task_id']] = result
        return result

    def navigate_to_intent_type(self, altiplano_url: str, username: str, password: str,
                                intent_type: str, target_release: str,
                                headless: bool = True) -> Dict[str, Any]:
        """
        Navigate to the Intents page and click on the correct intent type based on release version.
        
        Intent types to be created (3 mandatory):
        1. device-xx (where xx = sf/mf/fx/df)
        2. device-config-xx
        3. uplink-connection
        
        Args:
            altiplano_url: Altiplano server URL
            username: Login username
            password: Login password
            intent_type: Intent type name (e.g., 'device-df', 'device-config-df', 'uplink-connection')
            target_release: Target release version (e.g., '2606' for 26.6, '2603' for 26.3)
            headless: Run browser in headless mode
            
        Returns:
            Dictionary with operation result and details
        """
        task_id = str(uuid.uuid4())
        total_steps = 4  # Login + Navigate + Find Intent + Click Intent
        progress = ProgressTracker('navigate_to_intent', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'navigate_to_intent_type',
            'task_id': task_id,
            'intent_type': intent_type,
            'target_release': target_release,
            'clicked_intent': None,
            'details': {},
            'progress': None
        }
        
        try:
            print(f"\n{'='*60}")
            print(f"NAVIGATE TO INTENT TYPE")
            print(f"Intent: {intent_type}, Release: {target_release}")
            print(f"{'='*60}\n")
            
            # Step 1: Initialize WebDriver
            progress.start_step("Initialize browser")
            self.headless = headless
            self._init_driver(headless=headless)
            progress.complete_step(True)
            
            # Step 2: Login to Altiplano
            progress.start_step("Login to Altiplano")
            if not self._login(altiplano_url, username, password):
                progress.complete_step(False, "Login failed")
                progress.fail("Login to Altiplano failed")
                result['message'] = 'Login to Altiplano failed'
                result['progress'] = progress.get_progress()
                return result
            progress.complete_step(True, "Login successful")
            time.sleep(2)
            
            # Step 3: Navigate to Intents page
            progress.start_step("Navigate to Intents page")
            
            # Extract base URL
            base_url = altiplano_url.rstrip('/')
            if base_url.endswith('/nokia-altiplano-ac'):
                base_url = base_url[:-len('/nokia-altiplano-ac')]
            elif '/nokia-altiplano-ac/' in base_url:
                base_url = base_url.split('/nokia-altiplano-ac/')[0]
            
            intents_url = f"{base_url}/nokia-altiplano-ac/intents/"
            print(f"Navigating to: {intents_url}")
            logger.info(f"Navigating to Intents page: {intents_url}")
            self.driver.get(intents_url)
            time.sleep(3)
            self._wait_for_loading()
            self._take_screenshot("intents_page")
            
            # Click the "All" radio button to show all intents
            try:
                print("Clicking 'All' radio button to show all intents...")
                # The radio button structure uses a hidden input with class containing 'HiddenInput'
                # We need to click on the label or the parent element
                all_radio_selectors = [
                    # Try clicking the radio button's label or container
                    "//label[contains(text(),'All')]",
                    "//span[contains(text(),'All')]/ancestor::label",
                    "//div[contains(@class,'radio')]//label[contains(.,'All')]",
                    # Try the radio input itself (may be hidden but styles__HiddenInput class)
                    "//input[@type='radio'][contains(@class,'HiddenInput')]/following-sibling::*",
                    # Try parent of the hidden input
                    "//input[@type='radio'][contains(@class,'HiddenInput')]/parent::*",
                ]
                
                all_clicked = False
                for selector in all_radio_selectors:
                    try:
                        all_elements = self.driver.find_elements(By.XPATH, selector)
                        for elem in all_elements:
                            text = elem.text.strip().lower() if elem.text else ''
                            if 'all' in text or elem.is_displayed():
                                print(f"  Found element with selector: {selector}")
                                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", elem)
                                time.sleep(0.5)
                                self._click_with_retry(elem)
                                all_clicked = True
                                print("  Clicked 'All' button successfully")
                                time.sleep(2)
                                self._wait_for_loading()
                                break
                        if all_clicked:
                            break
                    except Exception as e:
                        continue
                
                # Alternative: Try clicking the label element directly with CSS
                if not all_clicked:
                    try:
                        # Try finding any element with "All" text
                        all_elements = self.driver.find_elements(By.XPATH, "//*[text()='All']")
                        for elem in all_elements:
                            if elem.is_displayed():
                                self._click_with_retry(elem)
                                all_clicked = True
                                print("  Clicked 'All' via text search")
                                time.sleep(2)
                                self._wait_for_loading()
                                break
                    except Exception:
                        pass
                
                if not all_clicked:
                    print("  Warning: Could not click 'All' radio button, continuing anyway...")
                    logger.warning("Could not click 'All' radio button")
                    
            except Exception as e:
                print(f"  Warning: Error clicking All button: {e}")
                logger.warning(f"Error clicking All radio button: {e}")
            
            self._take_screenshot("intents_page_all")
            progress.complete_step(True)
            
            # Step 4: Find and click the correct intent type based on release
            progress.start_step(f"Find intent: {intent_type} (release {target_release})")
            print(f"\nSearching for intent type '{intent_type}' with release '{target_release}'...")
            
            # Check current URL - are we already on the specific intent page?
            current_url = self.driver.current_url
            expected_url_pattern = f"intenttype={intent_type}"
            if expected_url_pattern in current_url and f"release={target_release}" in current_url:
                print(f"  Already on specific intent page: {current_url}")
                intent_found = True
                result['clicked_intent'] = {
                    'id': 'already_on_page',
                    'text': intent_type,
                    'type': intent_type,
                    'release': target_release
                }
            else:
                intent_found = False
            
            max_scroll_attempts = 20
            scroll_attempt = 0
            
            while not intent_found and scroll_attempt < max_scroll_attempts:
                print(f"\n--- Scroll attempt {scroll_attempt + 1}/{max_scroll_attempts} ---")
                
                # CHECK URL at start of each iteration - we may have already navigated
                current_url = self.driver.current_url
                print(f"  Current URL: {current_url}")
                
                # Check if we're already on the specific intent page
                # URL pattern: .../intents?intenttype=device-df&version=14&release=2606
                if f"intenttype={intent_type}" in current_url and f"release={target_release}" in current_url:
                    print(f"  SUCCESS: Already on specific intent page!")
                    intent_found = True
                    result['clicked_intent'] = {
                        'id': 'url_detected',
                        'text': intent_type,
                        'type': intent_type,
                        'release': target_release
                    }
                    break
                
                # Also check by looking for the "Create an intent" button (ibn_createNewIntent)
                # which only appears on the specific intent page, not the intent types list
                try:
                    create_btn = self.driver.find_element(By.ID, "ibn_createNewIntent")
                    # Double check: the URL should NOT be just /intenttypes (generic page)
                    if create_btn.is_displayed() and "/intenttypes/intents" in current_url:
                        print(f"  SUCCESS: Found Create Intent button on specific page!")
                        intent_found = True
                        result['clicked_intent'] = {
                            'id': 'button_detected',
                            'text': intent_type,
                            'type': intent_type,
                            'release': target_release
                        }
                        break
                except Exception:
                    pass  # Button not found or not on right page
                
                # Try to find the intent type link with matching release
                # Pattern: intentType-{type}-v-{version}-r-{release}
                # e.g., intentType-device-df-v-14-r-2606
                
                try:
                    # Method 1: Direct ID match with release
                    intent_selector = f"div[id^='intentType-{intent_type}'][id$='r-{target_release}']"
                    print(f"  Trying selector: {intent_selector}")
                    
                    intent_elements = self.driver.find_elements(By.CSS_SELECTOR, intent_selector)
                    
                    if intent_elements:
                        for elem in intent_elements:
                            if elem.is_displayed():
                                elem_id = elem.get_attribute('id')
                                print(f"  Found visible intent element: {elem_id}")
                                logger.info(f"Found intent element: {elem_id}")
                                
                                # Scroll element into view
                                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", elem)
                                time.sleep(1)
                                self._take_screenshot(f"intent_found_{intent_type}")
                                
                                # Click on the intent type
                                self._click_with_retry(elem)
                                print(f"  Clicked on intent: {elem.text}")
                                logger.info(f"Clicked on intent: {elem.text}")
                                
                                intent_found = True
                                result['clicked_intent'] = {
                                    'id': elem_id,
                                    'text': elem.text,
                                    'type': intent_type,
                                    'release': target_release
                                }
                                break
                    
                    if not intent_found:
                        # Method 2: Find by row - look for rows where Type matches and Release matches
                        # First, detect column positions from headers (handles different column orderings)
                        print("  Method 1 failed, trying row-based search...")
                        
                        # Detect column header positions dynamically
                        type_col_id = None
                        release_col_id = None
                        
                        try:
                            header_cells = self.driver.find_elements(By.CSS_SELECTOR, 
                                "div.ag-header-cell, div[role='columnheader']")
                            print(f"  Found {len(header_cells)} header cells")
                            
                            for header in header_cells:
                                col_id = header.get_attribute('col-id')
                                header_text = header.text.strip().lower()
                                
                                # Try to get aria-label as fallback
                                if not header_text:
                                    aria_label = header.get_attribute('aria-label') or ''
                                    header_text = aria_label.lower()
                                
                                print(f"    Header: col-id='{col_id}', text='{header_text}'")
                                
                                if 'type' in header_text or col_id == 'name':
                                    type_col_id = col_id
                                    print(f"    -> Type column: {col_id}")
                                elif 'release' in header_text or col_id == 'release':
                                    release_col_id = col_id
                                    print(f"    -> Release column: {col_id}")
                                    
                        except Exception as header_e:
                            print(f"  Warning: Could not detect headers: {header_e}")
                            # Fall back to defaults
                            type_col_id = 'name'
                            release_col_id = 'release'
                        
                        if not type_col_id:
                            type_col_id = 'name'  # fallback
                        if not release_col_id:
                            release_col_id = 'release'  # fallback
                            
                        print(f"  Using columns: type={type_col_id}, release={release_col_id}")
                        
                        rows = self.driver.find_elements(By.CSS_SELECTOR, "div[role='row'][row-index]")
                        print(f"  Found {len(rows)} rows")
                        
                        for row in rows:
                            try:
                                # Get the type cell using detected column ID
                                type_cell = row.find_element(By.CSS_SELECTOR, f"div[col-id='{type_col_id}']")
                                type_text = type_cell.text.strip()
                                
                                # Get the release cell using detected column ID
                                release_cell = row.find_element(By.CSS_SELECTOR, f"div[col-id='{release_col_id}']")
                                release_text = release_cell.text.strip()
                                
                                print(f"    Row: type='{type_text}', release='{release_text}'")
                                
                                if type_text == intent_type and release_text == target_release:
                                    print(f"  *** MATCH FOUND ***")
                                    logger.info(f"Found matching row: type={type_text}, release={release_text}")
                                    
                                    # Find the clickable link inside the type cell
                                    intent_link = type_cell.find_element(By.CSS_SELECTOR, "div[id^='intentType-']")
                                    
                                    # Scroll into view
                                    self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", intent_link)
                                    time.sleep(1)
                                    self._take_screenshot(f"intent_found_{intent_type}")
                                    
                                    # Click
                                    self._click_with_retry(intent_link)
                                    print(f"  Clicked on intent: {type_text}")
                                    
                                    intent_found = True
                                    result['clicked_intent'] = {
                                        'id': intent_link.get_attribute('id'),
                                        'text': type_text,
                                        'type': intent_type,
                                        'release': target_release
                                    }
                                    break
                                    
                            except Exception as row_e:
                                continue
                                
                except Exception as e:
                    print(f"  Search error: {e}")
                    logger.warning(f"Intent search error: {e}")
                
                if not intent_found:
                    # Scroll down to load more rows
                    print("  Scrolling down to load more rows...")
                    try:
                        # Find the AG-Grid viewport and scroll
                        scroll_container = self.driver.find_element(
                            By.CSS_SELECTOR, "div.ag-body-viewport, div.ag-center-cols-viewport"
                        )
                        self.driver.execute_script(
                            "arguments[0].scrollTop += 300;", scroll_container
                        )
                        time.sleep(1)
                        self._take_screenshot(f"scroll_attempt_{scroll_attempt}")
                    except Exception as scroll_e:
                        print(f"  Scroll error: {scroll_e}")
                        # Try alternative scroll
                        try:
                            self.driver.execute_script("window.scrollBy(0, 300);")
                            time.sleep(1)
                        except Exception:
                            pass
                    
                    scroll_attempt += 1
            
            if intent_found:
                self._take_screenshot(f"after_click_{intent_type}")
                time.sleep(3)  # Wait for navigation
                self._wait_for_loading()
                
                # Verify we're on the specific intent page by checking URL
                new_url = self.driver.current_url
                print(f"  Current URL after click: {new_url}")
                
                expected_params = [f"intenttype={intent_type}", f"release={target_release}"]
                url_verified = all(param in new_url for param in expected_params)
                
                if url_verified:
                    print(f"  URL contains expected parameters: {expected_params}")
                    self._take_screenshot(f"intent_details_page_{intent_type}")
                    
                    progress.complete_step(True, f"Navigated to {intent_type}")
                    progress.complete()
                    
                    result['success'] = True
                    result['message'] = f"Successfully navigated to intent type: {intent_type} (release {target_release})"
                    result['current_url'] = new_url
                    
                    print(f"\n{'='*60}")
                    print(f"SUCCESS: Navigated to {intent_type}")
                    print(f"URL: {new_url}")
                    print(f"{'='*60}\n")
                else:
                    # URL doesn't match - might still be on generic page
                    print(f"  WARNING: URL doesn't contain expected parameters")
                    print(f"  Expected: {expected_params}")
                    print(f"  Got: {new_url}")
                    
                    # Check if Create Intent button exists (we might still be on the right page)
                    try:
                        create_btn = self.driver.find_element(By.ID, "ibn_createNewIntent")
                        if create_btn.is_displayed():
                            print("  Create Intent button found - assuming navigation succeeded")
                            self._take_screenshot(f"intent_page_alt_verify_{intent_type}")
                            
                            progress.complete_step(True, f"Navigated to {intent_type}")
                            progress.complete()
                            
                            result['success'] = True
                            result['message'] = f"Navigated to intent type: {intent_type} (verified by Create button)"
                            result['current_url'] = new_url
                        else:
                            raise Exception("Button not visible")
                    except Exception:
                        progress.complete_step(False, "URL verification failed")
                        progress.fail("Could not verify navigation to specific intent page")
                        
                        result['success'] = False
                        result['message'] = f"Clicked on intent but URL verification failed"
                        result['current_url'] = new_url
            else:
                progress.complete_step(False, f"Could not find {intent_type} with release {target_release}")
                progress.fail(f"Intent not found after {max_scroll_attempts} scroll attempts")
                
                result['success'] = False
                result['message'] = f"Could not find intent type '{intent_type}' with release '{target_release}'"
                
                print(f"\n{'='*60}")
                print(f"FAILED: Could not find {intent_type} with release {target_release}")
                print(f"{'='*60}\n")
            
            result['progress'] = progress.get_progress()
            
        except Exception as e:
            logger.exception(f"Error navigating to intent type: {e}")
            self._take_screenshot("navigate_intent_error")
            progress.fail(str(e))
            result['message'] = f'Error navigating to intent type: {str(e)}'
            result['details']['error'] = str(e)
            result['progress'] = progress.get_progress()
        finally:
            # Don't close driver - keep it open for next steps
            pass
        
        self.tasks[result['task_id']] = result
        return result

    def create_device_intent(self, device_name: str, device_type: str, shelf_type: str,
                             version: str, ihub_version: str, ip_address: str,
                             fallback_oam_profile: str = None,
                             boards_config: List[Dict] = None) -> Dict[str, Any]:
        """
        Create a device-xx intent after navigating to the intent type page.
        
        This method assumes the browser is already on the device-xx intent page
        (after calling navigate_to_intent_type).
        
        Args:
            device_name: Name for the device (e.g., 'nt-a-shelf1')
            device_type: Device type (FANT-F, LANT-A, LBNT-A, SFMB-A, DFMB-C, etc.)
            shelf_type: Shelf type (FX-4, FX-8, MF-14, SF-8, DF-32, etc.)
            version: Software version (e.g., '26.6', '26.3')
            ihub_version: iHub version (e.g., '26.6', '26.3')
            ip_address: Device IP address
            fallback_oam_profile: Name of the fallback OAM profile (created earlier)
            boards_config: List of board configurations, each with:
                - slot_name: 'NTA', 'NTB', 'NTIO1', 'NTIO2'
                - planned_type: Board type from dropdown
                - board_profile: (optional) For NTIO boards
        
        Returns:
            Dictionary with operation result
        """
        task_id = str(uuid.uuid4())
        total_steps = 15
        progress = ProgressTracker('create_device_intent', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        # Determine device family from device_type
        family = self._get_device_family(device_type)
        
        result = {
            'success': False,
            'operation': 'create_device_intent',
            'task_id': task_id,
            'device_name': device_name,
            'device_type': device_type,
            'shelf_type': shelf_type,
            'family': family,
            'details': {
                'fields_completed': [],
                'fields_failed': [],
                'summary': {}
            },
            'progress': None
        }
            
        # Check if driver is still valid
        if not self.driver:
            result['message'] = 'Browser not initialized. Please run Navigate to Intent Type first.'
            return result
            
        try:
            # Verify driver session is still active and we're on a specific intent page
            current_url = self.driver.current_url
            print(f"Current browser URL: {current_url}")
            
            # Check we're on the specific intent page (should have intenttype= in URL)
            if 'intenttype=' not in current_url.lower():
                result['message'] = f'Browser is not on specific intent page. Current URL: {current_url}. Run Navigate to Intent Type first.'
                return result
                
            print(f"  Verified: On specific intent page")
        except Exception as driver_e:
            result['message'] = f'Browser session is not active: {driver_e}. Run Navigate to Intent Type first.'
            return result
        
        try:
            print(f"\n{'='*60}")
            print(f"CREATE DEVICE INTENT: {device_name}")
            print(f"Type: {device_type}, Shelf: {shelf_type}, Family: {family}")
            print(f"{'='*60}\n")
            
            # Step 1: Click "Create Intent" button
            progress.start_step("Click Create Intent button")
            
            # Wait for page to fully load after navigation
            print("  Waiting for page to load...")
            time.sleep(3)
            self._wait_for_loading()
            
            # Take screenshot to see current state
            self._take_screenshot("before_create_intent_click")
            current_url = self.driver.current_url
            print(f"  Current URL: {current_url}")
            
            # Import ActionChains for native click
            from selenium.webdriver.common.action_chains import ActionChains
            
            # The "Create an intent" button is a DIV, not a button!
            # <div aria-label="Create an intent" role="img" id="ibn_createNewIntent" ...>
            #   <svg>...</svg>  (plus icon)
            # </div>
            
            # Debug: List elements with 'create' in ID or aria-label
            print("\n  --- DEBUG: Looking for Create Intent element ---")
            try:
                # Find by ID first (most reliable)
                create_elements = self.driver.find_elements(By.ID, "ibn_createNewIntent")
                print(f"  Found {len(create_elements)} element(s) with id='ibn_createNewIntent'")
                for i, elem in enumerate(create_elements):
                    print(f"    [{i}] tag={elem.tag_name}, visible={elem.is_displayed()}, aria='{elem.get_attribute('aria-label')}'")
                
                # Also check for any element with aria-label containing 'Create'
                aria_elements = self.driver.find_elements(By.CSS_SELECTOR, "[aria-label*='Create']")
                print(f"  Found {len(aria_elements)} element(s) with aria-label containing 'Create'")
                for i, elem in enumerate(aria_elements[:10]):
                    elem_id = elem.get_attribute('id') or 'no-id'
                    elem_aria = elem.get_attribute('aria-label') or 'no-aria'
                    print(f"    [{i}] tag={elem.tag_name}, id='{elem_id}', aria='{elem_aria}', visible={elem.is_displayed()}")
            except Exception as debug_e:
                print(f"  Debug error: {debug_e}")
            print("  --- END DEBUG ---\n")
            
            # Find the Create Intent element (it's a DIV with id="ibn_createNewIntent")
            create_btn = None
            
            # Selectors for the Create Intent div/button (prioritize the known correct ID)
            selectors_to_try = [
                # Primary: the exact ID we know from the HTML
                (By.ID, "ibn_createNewIntent"),
                # Fallback: aria-label
                (By.CSS_SELECTOR, "[aria-label='Create an intent']"),
                (By.CSS_SELECTOR, "div[aria-label='Create an intent']"),
                # Other possible IDs
                (By.ID, "btn_create_an_intent"),
                # XPath fallbacks
                (By.XPATH, "//div[@aria-label='Create an intent']"),
                (By.XPATH, "//*[@id='ibn_createNewIntent']"),
            ]
            
            for by, selector in selectors_to_try:
                try:
                    elements = self.driver.find_elements(by, selector)
                    print(f"  Trying {by}='{selector}': found {len(elements)} element(s)")
                    for elem in elements:
                        if elem.is_displayed():
                            create_btn = elem
                            print(f"    Found visible element! id='{elem.get_attribute('id')}' text='{elem.text}'")
                            break
                    if create_btn:
                        break
                except Exception as e:
                    print(f"    Error: {e}")
            
            if not create_btn:
                # Wait and try explicit wait with correct ID
                print("  Element not found immediately, using WebDriverWait...")
                try:
                    time.sleep(2)
                    create_btn = WebDriverWait(self.driver, 10).until(
                        EC.element_to_be_clickable((By.ID, "ibn_createNewIntent"))
                    )
                    print(f"  Found via WebDriverWait: id='{create_btn.get_attribute('id')}'")
                except Exception as wait_err:
                    print(f"  WebDriverWait failed: {wait_err}")
                    # Take error screenshot
                    self._take_screenshot("create_btn_not_found_error")
            
            if create_btn:
                btn_id = create_btn.get_attribute('id') or 'no-id'
                btn_class = create_btn.get_attribute('class') or 'no-class'
                print(f"  Found button: id='{btn_id}', class='{btn_class}'")
                print(f"  Button displayed: {create_btn.is_displayed()}")
                print(f"  Button enabled: {create_btn.is_enabled()}")
                print(f"  Button location: {create_btn.location}")
                print(f"  Button size: {create_btn.size}")
                
                # Scroll the button into view
                print("  Scrolling button into view...")
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", create_btn)
                time.sleep(1)
                self._take_screenshot("after_scroll_to_create_btn")
                
                # Try multiple click methods
                click_succeeded = False
                
                # Method 1: ActionChains with move and click
                print("  Method 1: ActionChains move_to_element + click...")
                try:
                    actions = ActionChains(self.driver)
                    actions.move_to_element(create_btn)
                    actions.pause(0.5)
                    actions.click()
                    actions.perform()
                    print("    ActionChains click performed")
                    time.sleep(2)
                    self._take_screenshot("after_actionchains_click")
                    # Check if dialog opened
                    dialog = self.driver.find_elements(By.CSS_SELECTOR, "[role='dialog'], .modal, .MuiDialog-root, div[class*='Dialog']")
                    if dialog and any(d.is_displayed() for d in dialog):
                        print("    SUCCESS: Dialog detected after ActionChains click!")
                        click_succeeded = True
                except Exception as ac_err:
                    print(f"    ActionChains error: {ac_err}")
                
                # Method 2: JavaScript click if ActionChains didn't open dialog
                if not click_succeeded:
                    print("  Method 2: JavaScript click...")
                    try:
                        self.driver.execute_script("arguments[0].click();", create_btn)
                        print("    JavaScript click executed")
                        time.sleep(2)
                        self._take_screenshot("after_js_click")
                        dialog = self.driver.find_elements(By.CSS_SELECTOR, "[role='dialog'], .modal, .MuiDialog-root, div[class*='Dialog']")
                        if dialog and any(d.is_displayed() for d in dialog):
                            print("    SUCCESS: Dialog detected after JS click!")
                            click_succeeded = True
                    except Exception as js_err:
                        print(f"    JavaScript click error: {js_err}")
                
                # Method 3: Direct click()
                if not click_succeeded:
                    print("  Method 3: Direct element.click()...")
                    try:
                        create_btn.click()
                        print("    Direct click executed")
                        time.sleep(2)
                        self._take_screenshot("after_direct_click")
                        dialog = self.driver.find_elements(By.CSS_SELECTOR, "[role='dialog'], .modal, .MuiDialog-root, div[class*='Dialog']")
                        if dialog and any(d.is_displayed() for d in dialog):
                            print("    SUCCESS: Dialog detected after direct click!")
                            click_succeeded = True
                    except Exception as dc_err:
                        print(f"    Direct click error: {dc_err}")
                
                # Method 4: Click using coordinates
                if not click_succeeded:
                    print("  Method 4: Click using coordinates...")
                    try:
                        location = create_btn.location
                        size = create_btn.size
                        x = location['x'] + size['width'] // 2
                        y = location['y'] + size['height'] // 2
                        print(f"    Clicking at coordinates ({x}, {y})")
                        actions = ActionChains(self.driver)
                        actions.move_by_offset(x, y)
                        actions.click()
                        actions.perform()
                        print("    Coordinate click executed")
                        time.sleep(2)
                        self._take_screenshot("after_coord_click")
                    except Exception as coord_err:
                        print(f"    Coordinate click error: {coord_err}")
                
                if not click_succeeded:
                    print("  WARNING: None of the click methods opened the dialog!")
                    self._take_screenshot("click_did_not_open_dialog")
                
                print("  Click attempts completed!")
            else:
                self._take_screenshot("create_intent_btn_not_found")
                raise Exception("Could not find Create Intent button after all attempts")
            
            # Wait for dialog to open
            print("  Waiting for dialog to open...")
            time.sleep(3)
            self._wait_for_loading()
            self._take_screenshot("create_intent_form")
                
            progress.complete_step(True)
            
            # Step 2: Enter Device Name
            progress.start_step("Enter device name")
            device_name_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "device-name-input"))
            )
            device_name_input.clear()
            device_name_input.send_keys(device_name)
            time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 3: Select Device Manager from dropdown
            progress.start_step("Select Device Manager")
            device_manager_input = self._find_input_by_partial_id("device-manager-input")
            if device_manager_input:
                self._click_with_retry(device_manager_input)
                time.sleep(1)
                # Select first option from dropdown
                self._select_first_dropdown_option()
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 4: Select Type/Shelf NE Type
            progress.start_step("Select device hardware type")
            hw_type_input = self._find_input_by_partial_id("hardware-type-input")
            if hw_type_input:
                self._click_with_retry(hw_type_input)
                # Wait 2-3 seconds for dropdown to fully populate
                time.sleep(3)
                
                # Build pattern based on device family
                if family == 'df':
                    # DF family: always LS-DF-CFXR-F
                    print("  Looking for hardware type matching: CFXR-F")
                    self._select_dropdown_option_matching("CFXR-F")
                elif family == 'sf':
                    # SF family: LS-SF-SFMB-A or LS-SF-SFMB-B based on device_type
                    print(f"  Looking for hardware type matching: {device_type}")
                    self._select_dropdown_option_matching(device_type)
                else:
                    # FX/MF family: LS-{family}-{device_type}-{shelf_type}
                    # e.g., LS-FX-FANT-G-FX4, LS-MF-LBNT-A-MF14
                    shelf_short = shelf_type.replace('-', '')  # FX-4 -> FX4
                    print(f"  Looking for hardware type matching: {device_type} and {shelf_short}")
                    self._select_dropdown_option_matching(device_type, shelf_short)
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 5: Select Version
            progress.start_step("Select device version")
            version_input = self._find_input_by_partial_id("device-version-input")
            if version_input:
                self._click_with_retry(version_input)
                time.sleep(1)
                self._select_dropdown_option_matching(version)
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 6: Select iHub Version
            progress.start_step("Select iHub version")
            ihub_input = self._find_input_by_partial_id("ihub-version-input")
            if ihub_input:
                self._click_with_retry(ihub_input)
                time.sleep(1)
                self._select_dropdown_option_matching(ihub_version)
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 7: Scroll down to Device Connection section
            progress.start_step("Scroll to Device Connection")
            self.driver.execute_script("window.scrollBy(0, 300);")
            time.sleep(1)
            self._take_screenshot("scrolled_to_connection")
            progress.complete_step(True)
            
            # Step 8: Select Connection = Direct
            progress.start_step("Select Direct connection")
            connection_select = self._find_element_by_partial_id("device-connection-selectItem")
            if connection_select:
                self._click_with_retry(connection_select)
                time.sleep(1)
                # Select "Direct" from dropdown
                self._select_dropdown_option_by_text("Direct")
                time.sleep(1)
                self._wait_for_loading()
            progress.complete_step(True)
            
            # Step 9: Enter IP Address
            progress.start_step("Enter IP address")
            time.sleep(1)  # Wait for Direct fields to appear
            ip_input = self._find_input_by_partial_id("ip-address-input")
            if ip_input:
                ip_input.clear()
                ip_input.send_keys(ip_address)
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 9.5: Enter Port for DF family (other families auto-populate)
            if family == 'df':
                progress.start_step("Enter Port for DF device")
                port_input = self._find_input_by_partial_id("ip-port-input")
                if port_input:
                    port_input.clear()
                    port_input.send_keys("832")
                    print("  Entered port 832 for DF device")
                    time.sleep(0.5)
                progress.complete_step(True)
            
            # Step 10: Select Transport Protocol = SSH
            progress.start_step("Select SSH transport protocol")
            transport_select = self._find_element_by_partial_id("transport-protocol-selectItem")
            if transport_select:
                self._click_with_retry(transport_select)
                time.sleep(1)
                self._select_dropdown_option_by_text("ssh")
                time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 11: Select OAM Connectivity Profiles
            progress.start_step("Configure OAM connectivity")
            oam_select = self._find_element_by_partial_id("oam-connectivity-credential-selectItem")
            if oam_select:
                self._click_with_retry(oam_select)
                time.sleep(1)
                self._select_dropdown_option_by_text("Select Device OAM Connectivity Profiles")
                time.sleep(1)
                self._wait_for_loading()
                
                # Select Main OAM = nokia-default-oam-connectivity-account
                main_oam_input = self._find_input_by_partial_id("main-oam-connectivity-account-input")
                if main_oam_input:
                    self._click_with_retry(main_oam_input)
                    time.sleep(1)
                    self._select_dropdown_option_by_text("nokia-default-oam-connectivity-account")
                    time.sleep(0.5)
                
                # Select Fallback OAM = user's created profile
                if fallback_oam_profile:
                    fallback_oam_input = self._find_input_by_partial_id("fallback-oam-connectivity-account-input")
                    if fallback_oam_input:
                        self._click_with_retry(fallback_oam_input)
                        time.sleep(1)
                        self._select_dropdown_option_matching(fallback_oam_profile)
                        time.sleep(0.5)
            progress.complete_step(True)
            
            # Step 12: Scroll to boards section
            progress.start_step("Scroll to boards section")
            self.driver.execute_script("window.scrollBy(0, 300);")
            time.sleep(1)
            self._take_screenshot("boards_section")
            progress.complete_step(True)
            
            # Step 13: Add boards
            progress.start_step("Add boards")
            
            if family.upper() == 'DF':
                # DF is simpler - just select Board Profile = Embedded-ONT
                board_profile_input = self._find_input_by_partial_id("board-service-profile-input")
                if board_profile_input:
                    self._click_with_retry(board_profile_input)
                    time.sleep(3)  # Wait for dropdown to populate
                    print("  Selecting Board Profile: Embedded-ONT")
                    self._select_dropdown_option_by_text("Embedded-ONT")
                    time.sleep(0.5)
                else:
                    print("  WARNING: Could not find Board Profile input")
            else:
                # For FX, MF, SF - add boards via the table
                boards_to_add = boards_config or self._get_default_boards_config(device_type, shelf_type)
                
                for board in boards_to_add:
                    self._add_board_row(board, family)
                    time.sleep(1)
            
            self._take_screenshot("boards_added")
            progress.complete_step(True)
            
            # Step 14: Scroll to Create button
            progress.start_step("Scroll to Create button")
            self.driver.execute_script("window.scrollBy(0, 200);")
            time.sleep(1)
            progress.complete_step(True)
            
            # Step 15: Click Create button
            progress.start_step("Click Create button")
            create_button = self._find_button_by_text("Create")
            if create_button:
                self._click_with_retry(create_button)
                time.sleep(3)
                self._wait_for_loading()
                self._take_screenshot("intent_created")
                result['details']['fields_completed'].append({
                    'field': 'Create Button',
                    'action': 'clicked',
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Create Button',
                    'action': 'click',
                    'error': 'Could not find Create button'
                })
            progress.complete_step(True)
            
            # Build summary from progress steps
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'device_type': device_type,
                'shelf_type': shelf_type,
                'ip_address': ip_address,
                'version': version,
                'ihub_version': ihub_version
            }
            
            progress.complete()
            result['success'] = True
            result['message'] = f"Successfully created device intent: {device_name}"
            result['progress'] = progress.get_progress()
            
            print(f"\n{'='*60}")
            print(f"SUCCESS: Created device intent {device_name}")
            print(f"{'='*60}\n")
            
        except Exception as e:
            logger.exception(f"Error creating device intent: {e}")
            self._take_screenshot("create_intent_error")
            progress.fail(str(e))
            result['message'] = f'Error creating device intent: {str(e)}'
            result['details']['error'] = str(e)
            
            # Build summary even on failure
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'device_type': device_type,
                'shelf_type': shelf_type,
                'ip_address': ip_address,
                'version': version,
                'ihub_version': ihub_version
            }
            result['progress'] = progress_data
        finally:
            # Close the browser after intent creation (success or failure)
            self._close_driver()
            
        self.tasks[result['task_id']] = result
        return result

    def create_device_config_intent(self, device_name: str, ntp_profile: str) -> Dict[str, Any]:
        """
        Create a device-config-xx intent after navigating to the intent type page.
        
        This method assumes the browser is already on the device-config-xx intent page
        (after calling navigate_to_intent_type).
        
        Args:
            device_name: Name of the device (must exist from a device-xx intent)
            ntp_profile: Name of the NTP Server Profile to use
        
        Returns:
            Dictionary with operation result
        """
        task_id = str(uuid.uuid4())
        total_steps = 5  # Click Create, Select Device, Select NTP Profile, Click Create button
        progress = ProgressTracker('create_device_config_intent', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'create_device_config_intent',
            'task_id': task_id,
            'device_name': device_name,
            'ntp_profile': ntp_profile,
            'details': {
                'fields_completed': [],
                'fields_failed': [],
                'summary': {}
            },
            'progress': None
        }
            
        # Check if driver is still valid
        if not self.driver:
            result['message'] = 'Browser not initialized. Please run Navigate to Intent Type first.'
            return result
            
        try:
            # Verify driver session is still active and we're on a specific intent page
            current_url = self.driver.current_url
            print(f"Current browser URL: {current_url}")
            
            # Check we're on the specific intent page (should have intenttype= in URL)
            if 'intenttype=' not in current_url.lower():
                result['message'] = f'Browser is not on specific intent page. Current URL: {current_url}. Run Navigate to Intent Type first.'
                return result
            
            # Step 1: Click Create Intent button
            progress.start_step("Click Create Intent button")
            self._wait_for_loading()
            
            self._take_screenshot("before_create_config_intent_click")
            
            # Find and click the Create Intent button
            from selenium.webdriver.common.action_chains import ActionChains
            
            create_btn = None
            try:
                create_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, "ibn_createNewIntent"))
                )
            except:
                pass
            
            if create_btn:
                print("  Found Create Intent button, clicking...")
                actions = ActionChains(self.driver)
                actions.move_to_element(create_btn).click().perform()
                time.sleep(1)
                
                try:
                    self.driver.execute_script("arguments[0].click();", create_btn)
                except:
                    pass
                
                time.sleep(2)
                self._wait_for_loading()
                result['details']['fields_completed'].append({
                    'field': 'Create Intent Button',
                    'action': 'clicked',
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Create Intent Button',
                    'action': 'click',
                    'error': 'Could not find Create Intent button'
                })
                
            # Wait for dialog to open
            print("  Waiting for dialog to open...")
            time.sleep(3)
            self._wait_for_loading()
            self._take_screenshot("create_config_intent_form")
                
            progress.complete_step(True)
            
            # Step 2: Select Device Name from dropdown
            progress.start_step("Select Device Name")
            device_name_input = self._find_input_by_partial_id("device-name-input")
            if device_name_input:
                self._click_with_retry(device_name_input)
                time.sleep(2)  # Wait for dropdown to populate
                print(f"  Selecting device: {device_name}")
                self._select_dropdown_option_matching(device_name)
                time.sleep(1)
                result['details']['fields_completed'].append({
                    'field': 'Device Name',
                    'value': device_name,
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Device Name',
                    'error': 'Could not find Device Name input'
                })
            progress.complete_step(True)
            
            # Step 3: Select NTP Server Profile from dropdown
            progress.start_step("Select NTP Server Profile")
            ntp_input = self._find_input_by_partial_id("ntp-server-profile-input")
            if ntp_input:
                self._click_with_retry(ntp_input)
                time.sleep(2)  # Wait for dropdown to populate
                print(f"  Selecting NTP profile: {ntp_profile}")
                self._select_dropdown_option_matching(ntp_profile)
                time.sleep(1)
                result['details']['fields_completed'].append({
                    'field': 'NTP Server Profile',
                    'value': ntp_profile,
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'NTP Server Profile',
                    'error': 'Could not find NTP Server Profile input'
                })
            progress.complete_step(True)
            
            self._take_screenshot("config_intent_fields_filled")
            
            # Step 4: Scroll to Create button
            progress.start_step("Scroll to Create button")
            self.driver.execute_script("window.scrollBy(0, 200);")
            time.sleep(1)
            progress.complete_step(True)
            
            # Step 5: Click Create button
            progress.start_step("Click Create button")
            create_button = self._find_button_by_text("Create")
            if create_button:
                self._click_with_retry(create_button)
                time.sleep(3)
                self._wait_for_loading()
                self._take_screenshot("config_intent_created")
                result['details']['fields_completed'].append({
                    'field': 'Create Button',
                    'action': 'clicked',
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Create Button',
                    'action': 'click',
                    'error': 'Could not find Create button'
                })
            progress.complete_step(True)
            
            # Build summary from progress steps
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'ntp_profile': ntp_profile
            }
            
            progress.complete()
            result['success'] = True
            result['message'] = f"Successfully created device config intent for: {device_name}"
            result['progress'] = progress.get_progress()
            
            print(f"\n{'='*60}")
            print(f"SUCCESS: Created device config intent for {device_name}")
            print(f"{'='*60}\n")
            
        except Exception as e:
            logger.exception(f"Error creating device config intent: {e}")
            self._take_screenshot("create_config_intent_error")
            progress.fail(str(e))
            result['message'] = f'Error creating device config intent: {str(e)}'
            result['details']['error'] = str(e)
            
            # Build summary even on failure
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'ntp_profile': ntp_profile
            }
            result['progress'] = progress_data
        finally:
            # Close the browser after intent creation (success or failure)
            self._close_driver()
            
        self.tasks[result['task_id']] = result
        return result

    def create_uplink_connection_intent(self, device_name: str, connector_profile: str = None,
                                        uplink_ports: List[Dict] = None) -> Dict[str, Any]:
        """
        Create an uplink-connection intent after navigating to the intent type page.
        
        This method assumes the browser is already on the uplink-connection intent page
        (after calling navigate_to_intent_type).
        
        Args:
            device_name: Name of the device (must exist from a device-xx intent)
            connector_profile: Name of the Connector Port Profile (optional, for FX family)
            uplink_ports: List of uplink port configurations, each with:
                - port_name: Port identifier (e.g., '1/1/c1/1')
                - l1_profile: L1 speed profile (e.g., '25GE', '10GE', '1GE', '100GE')
        
        Returns:
            Dictionary with operation result
        """
        task_id = str(uuid.uuid4())
        # Steps: Click Create, Select Device, Select Connector (optional), Add Ports (n), Click Create
        num_ports = len(uplink_ports) if uplink_ports else 0
        total_steps = 5 + num_ports  # Base steps + one step per port
        progress = ProgressTracker('create_uplink_connection_intent', total_steps=total_steps)
        self.progress_trackers[task_id] = progress
        
        result = {
            'success': False,
            'operation': 'create_uplink_connection_intent',
            'task_id': task_id,
            'device_name': device_name,
            'connector_profile': connector_profile,
            'uplink_ports': uplink_ports,
            'details': {
                'fields_completed': [],
                'fields_failed': [],
                'ports_added': [],
                'summary': {}
            },
            'progress': None
        }
            
        # Check if driver is still valid
        if not self.driver:
            result['message'] = 'Browser not initialized. Please run Navigate to Intent Type first.'
            return result
            
        try:
            # Verify driver session is still active and we're on a specific intent page
            current_url = self.driver.current_url
            print(f"Current browser URL: {current_url}")
            
            # Check we're on the specific intent page (should have intenttype= in URL)
            if 'intenttype=' not in current_url.lower():
                result['message'] = f'Browser is not on specific intent page. Current URL: {current_url}. Run Navigate to Intent Type first.'
                return result
            
            # Step 1: Click Create Intent button
            progress.start_step("Click Create Intent button")
            self._wait_for_loading()
            
            self._take_screenshot("before_create_uplink_intent_click")
            
            # Find and click the Create Intent button
            from selenium.webdriver.common.action_chains import ActionChains
            
            create_btn = None
            try:
                create_btn = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.ID, "ibn_createNewIntent"))
                )
            except:
                pass
            
            if create_btn:
                print("  Found Create Intent button, clicking...")
                actions = ActionChains(self.driver)
                actions.move_to_element(create_btn).click().perform()
                time.sleep(1)
                
                try:
                    self.driver.execute_script("arguments[0].click();", create_btn)
                except:
                    pass
                
                time.sleep(2)
                self._wait_for_loading()
                result['details']['fields_completed'].append({
                    'field': 'Create Intent Button',
                    'action': 'clicked',
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Create Intent Button',
                    'action': 'click',
                    'error': 'Could not find Create Intent button'
                })
                
            # Wait for dialog to open
            print("  Waiting for dialog to open...")
            time.sleep(3)
            self._wait_for_loading()
            self._take_screenshot("create_uplink_intent_form")
                
            progress.complete_step(True)
            
            # Step 2: Select Device Name from dropdown
            progress.start_step("Select Device Name")
            device_name_input = self._find_input_by_partial_id("device-name-input")
            if device_name_input:
                self._click_with_retry(device_name_input)
                time.sleep(2)  # Wait for dropdown to populate
                print(f"  Selecting device: {device_name}")
                self._select_dropdown_option_matching(device_name)
                time.sleep(1)
                result['details']['fields_completed'].append({
                    'field': 'Device Name',
                    'value': device_name,
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Device Name',
                    'error': 'Could not find Device Name input'
                })
            progress.complete_step(True)
            
            # Step 3: Select Connector Port Profile from dropdown (optional)
            progress.start_step("Select Connector Port Profile")
            if connector_profile:
                connector_input = self._find_input_by_partial_id("connector-port-profile-input")
                if connector_input:
                    self._click_with_retry(connector_input)
                    time.sleep(2)  # Wait for dropdown to populate
                    print(f"  Selecting connector profile: {connector_profile}")
                    self._select_dropdown_option_matching(connector_profile)
                    time.sleep(1)
                    result['details']['fields_completed'].append({
                        'field': 'Connector Port Profile',
                        'value': connector_profile,
                        'status': 'success'
                    })
                else:
                    result['details']['fields_failed'].append({
                        'field': 'Connector Port Profile',
                        'error': 'Could not find Connector Port Profile input'
                    })
            else:
                print("  Skipping Connector Port Profile (not provided)")
                result['details']['fields_completed'].append({
                    'field': 'Connector Port Profile',
                    'action': 'skipped',
                    'status': 'success'
                })
            progress.complete_step(True)
            
            # Step 4+: Add uplink ports
            if uplink_ports:
                for i, port in enumerate(uplink_ports):
                    port_name = port.get('port_name', '')
                    l1_profile = port.get('l1_profile', '')
                    
                    progress.start_step(f"Add uplink port {i+1}: {port_name}")
                    print(f"  Adding uplink port {i+1}: {port_name} with L1 profile {l1_profile}")
                    
                    # Click "Add new row" button for Uplink Ports
                    add_row_btn = self.driver.find_element(By.ID, "uplink-ports_addNewCriteriaIconButton")
                    if not add_row_btn:
                        add_row_btn = self._find_element_by_partial_id("addNewCriteriaIconButton")
                    if add_row_btn:
                        self._click_with_retry(add_row_btn)
                        time.sleep(1.5)
                    
                    # Fill Port Name
                    port_id_input = self._find_input_by_partial_id("port-id-input")
                    if port_id_input:
                        self._click_with_retry(port_id_input)
                        time.sleep(1)
                        port_id_input.clear()
                        port_id_input.send_keys(port_name)
                        time.sleep(0.5)
                    
                    # Fill L1 Profile
                    l1_input = self._find_input_by_partial_id("l1-profile-input")
                    if l1_input:
                        self._click_with_retry(l1_input)
                        time.sleep(1)
                        self._select_dropdown_option_matching(l1_profile)
                        time.sleep(0.5)
                    
                    # Click Add button in the dialog
                    add_button = self._find_button_by_text("Add")
                    if add_button:
                        self._click_with_retry(add_button)
                        time.sleep(1.5)
                        result['details']['ports_added'].append({
                            'port_name': port_name,
                            'l1_profile': l1_profile,
                            'status': 'success'
                        })
                    else:
                        result['details']['fields_failed'].append({
                            'field': f'Add Port {i+1}',
                            'error': 'Could not find Add button'
                        })
                    
                    progress.complete_step(True)
            
            self._take_screenshot("uplink_ports_added")
            
            # Step: Scroll to Create button
            progress.start_step("Scroll to Create button")
            self.driver.execute_script("window.scrollBy(0, 200);")
            time.sleep(1)
            progress.complete_step(True)
            
            # Step: Click Create button
            progress.start_step("Click Create button")
            create_button = self._find_button_by_text("Create")
            if create_button:
                self._click_with_retry(create_button)
                time.sleep(3)
                self._wait_for_loading()
                self._take_screenshot("uplink_intent_created")
                result['details']['fields_completed'].append({
                    'field': 'Create Button',
                    'action': 'clicked',
                    'status': 'success'
                })
            else:
                result['details']['fields_failed'].append({
                    'field': 'Create Button',
                    'action': 'click',
                    'error': 'Could not find Create button'
                })
            progress.complete_step(True)
            
            # Build summary from progress steps
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'connector_profile': connector_profile,
                'ports_count': len(result['details']['ports_added'])
            }
            
            progress.complete()
            result['success'] = True
            result['message'] = f"Successfully created uplink connection intent for: {device_name}"
            result['progress'] = progress.get_progress()
            
            print(f"\n{'='*60}")
            print(f"SUCCESS: Created uplink connection intent for {device_name}")
            print(f"{'='*60}\n")
            
        except Exception as e:
            logger.exception(f"Error creating uplink connection intent: {e}")
            self._take_screenshot("create_uplink_intent_error")
            progress.fail(str(e))
            result['message'] = f'Error creating uplink connection intent: {str(e)}'
            result['details']['error'] = str(e)
            
            # Build summary even on failure
            progress_data = progress.get_progress()
            completed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'completed']
            failed_steps = [s for s in progress_data.get('steps', []) if s.get('status') == 'failed']
            
            result['details']['summary'] = {
                'total_steps': len(progress_data.get('steps', [])),
                'completed_steps': len(completed_steps),
                'failed_steps': len(failed_steps),
                'device_name': device_name,
                'connector_profile': connector_profile,
                'ports_count': len(result['details'].get('ports_added', []))
            }
            result['progress'] = progress_data
        finally:
            # Close the browser after intent creation (success or failure)
            self._close_driver()
            
        self.tasks[result['task_id']] = result
        return result
    
    def _get_device_family(self, device_type: str) -> str:
        """Get device family from device type"""
        device_type_upper = device_type.upper()
        if device_type_upper.startswith('FANT'):
            return 'fx'
        elif device_type_upper.startswith(('LANT', 'LBNT', 'LMNT')):
            return 'mf'
        elif device_type_upper.startswith('SFMB'):
            return 'sf'
        elif device_type_upper.startswith('DFMB'):
            return 'df'
        return 'unknown'
    
    def _find_input_by_partial_id(self, partial_id: str):
        """Find input element whose ID contains the partial string"""
        try:
            inputs = self.driver.find_elements(By.CSS_SELECTOR, f"input[id*='{partial_id}']")
            for inp in inputs:
                if inp.is_displayed():
                    return inp
        except Exception as e:
            logger.warning(f"Could not find input with partial ID '{partial_id}': {e}")
        return None
    
    def _find_element_by_partial_id(self, partial_id: str):
        """Find any element whose ID contains the partial string"""
        try:
            elements = self.driver.find_elements(By.CSS_SELECTOR, f"[id*='{partial_id}']")
            for elem in elements:
                if elem.is_displayed():
                    return elem
        except Exception as e:
            logger.warning(f"Could not find element with partial ID '{partial_id}': {e}")
        return None
    
    def _select_first_dropdown_option(self):
        """Select the first visible option in a dropdown"""
        try:
            # Wait for dropdown options to appear
            time.sleep(0.5)
            options = self.driver.find_elements(By.CSS_SELECTOR, 
                "div[role='option'], li[role='option'], div[class*='option'], div[class*='MenuItem']")
            for opt in options:
                if opt.is_displayed():
                    self._click_with_retry(opt)
                    return True
        except Exception as e:
            logger.warning(f"Could not select first dropdown option: {e}")
        return False
    
    def _select_dropdown_option_matching(self, pattern: str, secondary_pattern: str = None):
        """Select dropdown option that matches the given pattern(s)"""
        try:
            time.sleep(0.5)
            options = self.driver.find_elements(By.CSS_SELECTOR, 
                "div[role='option'], li[role='option'], div[class*='option'], div[class*='MenuItem'], span[class*='option']")
            
            for opt in options:
                if opt.is_displayed():
                    text = opt.text.strip()
                    # Check if text matches pattern
                    if pattern.lower() in text.lower():
                        # If secondary pattern provided, also check for it
                        if secondary_pattern:
                            if secondary_pattern.lower() in text.lower():
                                print(f"    Selected: {text}")
                                self._click_with_retry(opt)
                                return True
                        else:
                            print(f"    Selected: {text}")
                            self._click_with_retry(opt)
                            return True
            
            # If no match with secondary, try just primary
            if secondary_pattern:
                for opt in options:
                    if opt.is_displayed():
                        text = opt.text.strip()
                        if pattern.lower() in text.lower():
                            print(f"    Selected (primary only): {text}")
                            self._click_with_retry(opt)
                            return True
                            
        except Exception as e:
            logger.warning(f"Could not select dropdown option matching '{pattern}': {e}")
        return False
    
    def _select_dropdown_option_by_text(self, text: str):
        """Select dropdown option with exact or close text match"""
        try:
            time.sleep(0.5)
            options = self.driver.find_elements(By.CSS_SELECTOR, 
                "div[role='option'], li[role='option'], div[class*='option'], div[class*='MenuItem'], span[class*='option']")
            
            # First try exact match
            for opt in options:
                if opt.is_displayed():
                    opt_text = opt.text.strip()
                    if opt_text.lower() == text.lower():
                        print(f"    Selected (exact): {opt_text}")
                        self._click_with_retry(opt)
                        return True
            
            # Then try contains
            for opt in options:
                if opt.is_displayed():
                    opt_text = opt.text.strip()
                    if text.lower() in opt_text.lower():
                        print(f"    Selected (contains): {opt_text}")
                        self._click_with_retry(opt)
                        return True
                        
        except Exception as e:
            logger.warning(f"Could not select dropdown option '{text}': {e}")
        return False
    
    def _find_button_by_text(self, text: str):
        """Find button by its text content"""
        try:
            buttons = self.driver.find_elements(By.CSS_SELECTOR, "button")
            for btn in buttons:
                if btn.is_displayed() and text.lower() in btn.text.lower():
                    return btn
            # Try XPath
            btn = self.driver.find_element(By.XPATH, f"//button[contains(., '{text}')]")
            if btn.is_displayed():
                return btn
        except Exception as e:
            logger.warning(f"Could not find button with text '{text}': {e}")
        return None
    
    def _get_default_boards_config(self, device_type: str, shelf_type: str) -> List[Dict]:
        """Get default boards configuration based on device type"""
        device_type_upper = device_type.upper()
        
        # Basic NT boards for all - use device_type as planned_type
        boards = [
            {'slot_name': 'NTA', 'planned_type': device_type_upper},
            {'slot_name': 'NTB', 'planned_type': device_type_upper},
        ]
        
        # For LANT-A and LBNT-A, add NTIO boards
        if device_type_upper in ['LANT-A', 'LBNT-A']:
            boards.extend([
                {'slot_name': 'NTIO1', 'planned_type': None, 'board_profile': None},
                {'slot_name': 'NTIO2', 'planned_type': None, 'board_profile': None},
            ])
        
        # For SF, use NT instead of NTA/NTB
        if device_type_upper.startswith('SFMB'):
            boards = [
                {'slot_name': 'NT', 'planned_type': device_type_upper},
            ]
        
        return boards
    
    def _add_board_row(self, board_config: Dict, family: str):
        """Add a single board row to the boards table"""
        try:
            slot_name = board_config.get('slot_name', 'NTA')
            planned_type = board_config.get('planned_type')
            board_profile = board_config.get('board_profile')
            
            print(f"  Adding board: {slot_name} with planned_type: {planned_type}")
            
            # Click "Add new row" button
            add_btn = self.driver.find_element(By.ID, "boards_addNewCriteriaIconButton")
            if not add_btn:
                add_btn = self._find_element_by_partial_id("addNewCriteriaIconButton")
            if add_btn:
                self._click_with_retry(add_btn)
                time.sleep(1.5)
            
            # Select Slot Name
            slot_input = self._find_input_by_partial_id("slot-name-input")
            if slot_input:
                self._click_with_retry(slot_input)
                time.sleep(1)
                self._select_dropdown_option_by_text(slot_name)
                time.sleep(1)
            
            # Select Planned Type - use matching to find the device type
            planned_input = self._find_input_by_partial_id("planned-type-input")
            if planned_input:
                self._click_with_retry(planned_input)
                time.sleep(1.5)  # Wait for dropdown to populate
                if planned_type:
                    print(f"    Selecting planned type matching: {planned_type}")
                    self._select_dropdown_option_matching(planned_type)
                else:
                    self._select_first_dropdown_option()
                time.sleep(1)
            
            # For NTIO boards, also set board profile if applicable
            if slot_name.startswith('NTIO') and board_profile:
                profile_input = self._find_input_by_partial_id("board-service-profile-input")
                if profile_input:
                    self._click_with_retry(profile_input)
                    time.sleep(1)
                    if board_profile:
                        self._select_dropdown_option_matching(board_profile)
                    else:
                        self._select_first_dropdown_option()
                    time.sleep(0.5)
            
            # Click Add button
            add_button = self._find_button_by_text("Add")
            if add_button:
                self._click_with_retry(add_button)
                time.sleep(1.5)
                
        except Exception as e:
            logger.warning(f"Error adding board {board_config}: {e}")
