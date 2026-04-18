"""
Altiplano Screen Discovery Script
Captures screenshots and logs of the Altiplano AAC UI for automation development
"""

import os
import time
import json
from datetime import datetime

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.service import Service as ChromeService
    from selenium.common.exceptions import TimeoutException, NoSuchElementException
    from webdriver_manager.chrome import ChromeDriverManager
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    print("ERROR: Selenium not installed. Run: pip install selenium webdriver-manager")

# Configuration
ALTIPLANO_URL = "https://10.131.211.24/nokia-altiplano-ac/"
SCREENSHOT_DIR = "./debug_outputs/altiplano_screens"
USERNAME = "admin"  # Change as needed
PASSWORD = ""       # Will be prompted or set

def setup_driver():
    """Setup Chrome WebDriver with visible browser (not headless) for debugging"""
    options = ChromeOptions()
    # NOT headless - we want to see the browser
    options.add_argument('--ignore-certificate-errors')
    options.add_argument('--ignore-ssl-errors')
    options.add_argument('--allow-insecure-localhost')
    options.add_argument('--start-maximized')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    
    # Accept insecure certs
    options.set_capability('acceptInsecureCerts', True)
    
    service = ChromeService(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.implicitly_wait(10)
    
    return driver

def save_screenshot(driver, name):
    """Save a screenshot with timestamp"""
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(SCREENSHOT_DIR, f"{timestamp}_{name}.png")
    driver.save_screenshot(filepath)
    print(f"Screenshot saved: {filepath}")
    return filepath

def save_page_source(driver, name):
    """Save page source HTML for analysis"""
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(SCREENSHOT_DIR, f"{timestamp}_{name}.html")
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(driver.page_source)
    print(f"Page source saved: {filepath}")
    return filepath

def analyze_page_elements(driver):
    """Analyze and log interactive elements on the page"""
    elements = {
        'buttons': [],
        'inputs': [],
        'links': [],
        'selectables': [],
        'menus': []
    }
    
    # Find buttons
    for btn in driver.find_elements(By.TAG_NAME, 'button'):
        try:
            elements['buttons'].append({
                'text': btn.text[:50] if btn.text else '',
                'id': btn.get_attribute('id'),
                'class': btn.get_attribute('class'),
                'visible': btn.is_displayed(),
                'enabled': btn.is_enabled()
            })
        except:
            pass
    
    # Find inputs
    for inp in driver.find_elements(By.TAG_NAME, 'input'):
        try:
            elements['inputs'].append({
                'type': inp.get_attribute('type'),
                'name': inp.get_attribute('name'),
                'id': inp.get_attribute('id'),
                'placeholder': inp.get_attribute('placeholder'),
                'visible': inp.is_displayed()
            })
        except:
            pass
    
    # Find links
    for link in driver.find_elements(By.TAG_NAME, 'a'):
        try:
            text = link.text[:50] if link.text else ''
            href = link.get_attribute('href') or ''
            if text or 'proceed' in href.lower() or 'advanced' in href.lower():
                elements['links'].append({
                    'text': text,
                    'href': href[:100] if href else '',
                    'id': link.get_attribute('id'),
                    'visible': link.is_displayed()
                })
        except:
            pass
    
    # Find spans and divs that might be clickable (menus)
    for el in driver.find_elements(By.CSS_SELECTOR, '[role="button"], [role="menuitem"], [role="tab"], .menu-item, .nav-item'):
        try:
            elements['menus'].append({
                'tag': el.tag_name,
                'text': el.text[:50] if el.text else '',
                'role': el.get_attribute('role'),
                'class': el.get_attribute('class'),
                'visible': el.is_displayed()
            })
        except:
            pass
    
    return elements

def explore_altiplano(username=None, password=None, auto_close=False):
    """
    Open Altiplano and capture screenshots at each stage
    
    Args:
        username: AAC username (optional)
        password: AAC password (optional)
        auto_close: If True, auto-close browser after 5 seconds
    """
    if not SELENIUM_AVAILABLE:
        return {"error": "Selenium not available"}
    
    driver = None
    debug_log = {
        'url': ALTIPLANO_URL,
        'timestamp': datetime.now().isoformat(),
        'steps': [],
        'screenshots': [],
        'errors': []
    }
    
    try:
        print(f"\n{'='*60}")
        print(f"ALTIPLANO SCREEN DISCOVERY")
        print(f"URL: {ALTIPLANO_URL}")
        print(f"{'='*60}\n")
        
        # Step 1: Initialize browser
        print("Step 1: Initializing Chrome browser...")
        driver = setup_driver()
        debug_log['steps'].append("Browser initialized")
        
        # Step 2: Navigate to Altiplano
        print(f"Step 2: Navigating to {ALTIPLANO_URL}...")
        driver.get(ALTIPLANO_URL)
        time.sleep(3)
        
        # Capture initial page
        ss = save_screenshot(driver, "01_initial_page")
        debug_log['screenshots'].append(ss)
        save_page_source(driver, "01_initial_page")
        
        elements = analyze_page_elements(driver)
        debug_log['steps'].append({
            'name': 'Initial page loaded',
            'title': driver.title,
            'url': driver.current_url,
            'elements': elements
        })
        print(f"   Page title: {driver.title}")
        print(f"   Found: {len(elements['buttons'])} buttons, {len(elements['links'])} links, {len(elements['inputs'])} inputs")
        
        # Step 3: Check for SSL warning page
        print("\nStep 3: Checking for SSL certificate warning...")
        page_source = driver.page_source.lower()
        
        if 'advanced' in page_source or 'proceed' in page_source or 'privacy' in page_source or 'not private' in page_source:
            print("   SSL warning detected! Looking for 'Advanced' button...")
            
            # Try to find and click Advanced
            advanced_selectors = [
                (By.ID, 'details-button'),
                (By.ID, 'advancedButton'),
                (By.XPATH, "//button[contains(text(), 'Advanced')]"),
                (By.XPATH, "//button[contains(text(), 'advanced')]"),
                (By.XPATH, "//*[contains(text(), 'Advanced')]"),
            ]
            
            for selector_type, selector in advanced_selectors:
                try:
                    btn = driver.find_element(selector_type, selector)
                    if btn.is_displayed():
                        print(f"   Found Advanced button: {selector}")
                        btn.click()
                        time.sleep(2)
                        ss = save_screenshot(driver, "02_after_advanced")
                        debug_log['screenshots'].append(ss)
                        save_page_source(driver, "02_after_advanced")
                        break
                except:
                    pass
            
            # Try to find and click Proceed
            print("   Looking for 'Proceed' link...")
            proceed_selectors = [
                (By.ID, 'proceed-link'),
                (By.XPATH, "//a[contains(@id, 'proceed')]"),
                (By.XPATH, "//a[contains(text(), 'Proceed')]"),
                (By.XPATH, "//*[contains(text(), 'Proceed to')]"),
                (By.LINK_TEXT, "Proceed to 10.131.211.24 (unsafe)"),
            ]
            
            for selector_type, selector in proceed_selectors:
                try:
                    link = driver.find_element(selector_type, selector)
                    if link.is_displayed():
                        print(f"   Found Proceed link: {selector}")
                        link.click()
                        time.sleep(3)
                        ss = save_screenshot(driver, "03_after_proceed")
                        debug_log['screenshots'].append(ss)
                        save_page_source(driver, "03_after_proceed")
                        break
                except:
                    pass
        
        # Step 4: Capture login page or landing page
        print("\nStep 4: Capturing current page state...")
        ss = save_screenshot(driver, "04_login_or_landing")
        debug_log['screenshots'].append(ss)
        save_page_source(driver, "04_login_or_landing")
        
        elements = analyze_page_elements(driver)
        debug_log['steps'].append({
            'name': 'After SSL handling',
            'title': driver.title,
            'url': driver.current_url,
            'elements': elements
        })
        print(f"   Page title: {driver.title}")
        print(f"   Found: {len(elements['buttons'])} buttons, {len(elements['links'])} links, {len(elements['inputs'])} inputs")
        
        # Look for Start button
        print("\nStep 5: Looking for 'Start' button...")
        start_selectors = [
            (By.XPATH, "//button[contains(text(), 'Start')]"),
            (By.XPATH, "//button[contains(text(), 'START')]"),
            (By.XPATH, "//*[contains(@class, 'start')]"),
            (By.CSS_SELECTOR, "button.start-button"),
        ]
        
        for selector_type, selector in start_selectors:
            try:
                btn = driver.find_element(selector_type, selector)
                if btn.is_displayed():
                    print(f"   Found Start button: {selector}")
                    btn.click()
                    time.sleep(3)
                    ss = save_screenshot(driver, "05_after_start")
                    debug_log['screenshots'].append(ss)
                    save_page_source(driver, "05_after_start")
                    break
            except:
                pass
        
        # Step 6: Check for login form
        print("\nStep 6: Checking for login form...")
        elements = analyze_page_elements(driver)
        
        username_found = False
        password_found = False
        
        for inp in elements['inputs']:
            if inp['type'] == 'text' or inp['type'] == 'email' or 'user' in str(inp).lower():
                username_found = True
            if inp['type'] == 'password':
                password_found = True
        
        if username_found and password_found:
            print("   Login form detected!")
            debug_log['steps'].append('Login form detected')
            
            if username and password:
                print(f"   Attempting login with username: {username}...")
                
                # Try to fill username
                username_selectors = [
                    (By.ID, 'username'),
                    (By.NAME, 'username'),
                    (By.ID, 'user'),
                    (By.NAME, 'user'),
                    (By.CSS_SELECTOR, 'input[type="text"]'),
                    (By.XPATH, "//input[@type='text']"),
                ]
                
                for selector_type, selector in username_selectors:
                    try:
                        inp = driver.find_element(selector_type, selector)
                        if inp.is_displayed():
                            inp.clear()
                            inp.send_keys(username)
                            print(f"   Entered username using: {selector}")
                            break
                    except:
                        pass
                
                # Try to fill password
                password_selectors = [
                    (By.ID, 'password'),
                    (By.NAME, 'password'),
                    (By.CSS_SELECTOR, 'input[type="password"]'),
                ]
                
                for selector_type, selector in password_selectors:
                    try:
                        inp = driver.find_element(selector_type, selector)
                        if inp.is_displayed():
                            inp.clear()
                            inp.send_keys(password)
                            print(f"   Entered password using: {selector}")
                            break
                    except:
                        pass
                
                ss = save_screenshot(driver, "06_credentials_entered")
                debug_log['screenshots'].append(ss)
                
                # Try to click login/submit
                submit_selectors = [
                    (By.XPATH, "//button[@type='submit']"),
                    (By.XPATH, "//button[contains(text(), 'Login')]"),
                    (By.XPATH, "//button[contains(text(), 'Sign')]"),
                    (By.CSS_SELECTOR, "button[type='submit']"),
                    (By.CSS_SELECTOR, ".login-button"),
                ]
                
                for selector_type, selector in submit_selectors:
                    try:
                        btn = driver.find_element(selector_type, selector)
                        if btn.is_displayed():
                            btn.click()
                            print(f"   Clicked submit using: {selector}")
                            time.sleep(5)
                            break
                    except:
                        pass
                
                ss = save_screenshot(driver, "07_after_login")
                debug_log['screenshots'].append(ss)
                save_page_source(driver, "07_after_login")
                
                elements = analyze_page_elements(driver)
                debug_log['steps'].append({
                    'name': 'After login attempt',
                    'title': driver.title,
                    'url': driver.current_url,
                    'elements': elements
                })
        else:
            print("   No standard login form found")
        
        # Step 7: Look for main navigation
        print("\nStep 7: Scanning for main navigation elements...")
        nav_keywords = ['system admin', 'profile manager', 'ibn', 'provisioning', 'software', 'management']
        
        for keyword in nav_keywords:
            try:
                elements_found = driver.find_elements(By.XPATH, f"//*[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{keyword}')]")
                for el in elements_found[:3]:  # Limit to first 3
                    if el.is_displayed():
                        print(f"   Found navigation element: '{el.text[:40]}' (tag: {el.tag_name})")
            except:
                pass
        
        # Final screenshot
        ss = save_screenshot(driver, "08_final_state")
        debug_log['screenshots'].append(ss)
        save_page_source(driver, "08_final_state")
        
        print(f"\n{'='*60}")
        print("DISCOVERY COMPLETE")
        print(f"Screenshots saved to: {os.path.abspath(SCREENSHOT_DIR)}")
        print(f"{'='*60}\n")
        
    except Exception as e:
        print(f"\nERROR: {e}")
        debug_log['errors'].append(str(e))
        if driver:
            save_screenshot(driver, "error_state")
            save_page_source(driver, "error_state")
    
    finally:
        # Save debug log
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        log_path = os.path.join(SCREENSHOT_DIR, f"debug_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        with open(log_path, 'w') as f:
            json.dump(debug_log, f, indent=2, default=str)
        print(f"Debug log saved: {log_path}")
        
        if driver:
            if auto_close:
                print("\nAuto-closing browser in 5 seconds...")
                time.sleep(5)
            else:
                try:
                    input("\nPress Enter to close the browser...")
                except:
                    pass
            driver.quit()
    
    return debug_log


def explore_altiplano_auto():
    """Non-interactive version for automation testing"""
    return explore_altiplano(username=None, password=None, auto_close=True)


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == '--auto':
        # Non-interactive mode
        print("\n" + "="*60)
        print("ALTIPLANO SCREEN DISCOVERY TOOL (AUTO MODE)")
        print("="*60)
        explore_altiplano_auto()
    else:
        # Interactive mode
        print("\n" + "="*60)
        print("ALTIPLANO SCREEN DISCOVERY TOOL")
        print("="*60)
        
        # Get credentials
        username = input(f"Enter username [{USERNAME}]: ").strip() or USERNAME
        password = input("Enter password (leave blank to skip login): ").strip()
        
        # Run exploration
        explore_altiplano(username=username, password=password if password else None)
