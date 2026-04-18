/**
 * IGNITE - Device Turn-up Assistant
 * Frontend Application
 */

// API Base URL - use the same origin as the page, or fallback to port 5001 if opened as file
const API_BASE = window.location.protocol === 'file:' 
    ? 'http://localhost:5001/api' 
    : `${window.location.origin}/api`;

// Application State
const state = {
    currentSection: 'dashboard',
    serverStatus: 'checking',
    config: null,
    workflowRunning: false
};

// ============================================================================
// Initialization
// ============================================================================

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initNavigation();
    initForms();
    initTabs();
    initActionCards();
    initCTOTopologySelector();
    initSidebarResponsive();
    checkServerStatus();
    loadSettings();
    
    // Check server status periodically
    setInterval(checkServerStatus, 30000);
});

// ============================================================================
// Theme Toggle (Dark Mode)
// ============================================================================

function initTheme() {
    const themeToggle = document.getElementById('theme-toggle');
    
    // Check for saved theme preference or default to light
    const savedTheme = localStorage.getItem('ignite-theme') || 'light';
    document.documentElement.setAttribute('data-theme', savedTheme);
    
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }
}

function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme');
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
    
    document.documentElement.setAttribute('data-theme', newTheme);
    localStorage.setItem('ignite-theme', newTheme);
    
    // Optional: Add animation class
    document.body.classList.add('theme-transition');
    setTimeout(() => {
        document.body.classList.remove('theme-transition');
    }, 300);
}

// ============================================================================
// Sidebar Responsive Handling
// ============================================================================

function initSidebarResponsive() {
    const sidebar = document.querySelector('.sidebar');
    
    function updateSidebarState() {
        // Add collapsed class when sidebar is in compact mode
        if (window.innerWidth <= 1200) {
            sidebar.classList.add('sidebar-collapsed');
        } else {
            sidebar.classList.remove('sidebar-collapsed');
        }
    }
    
    // Run on load and resize
    updateSidebarState();
    window.addEventListener('resize', updateSidebarState);
}

// ============================================================================
// Navigation
// ============================================================================

function initNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const section = item.dataset.section;
            navigateTo(section);
        });
    });
}

function navigateTo(sectionId) {
    // Update nav items
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.section === sectionId);
    });
    
    // Update sections
    document.querySelectorAll('.section').forEach(section => {
        section.classList.toggle('active', section.id === sectionId);
    });
    
    // Update page title
    const titles = {
        'dashboard': 'Dashboard',
        'home': 'Home',
        'prechecks': 'Device Prechecks',
        'factory-image': 'Factory Image Download',
        'cto-config': 'CTO Configuration',
        'altiplano': 'Altiplano Operations',
        'artifacts': 'Artifact Downloads',
        'workflow': 'Full Turn-up Workflow',
        'jobs': 'Job History',
        'settings': 'Settings'
    };
    document.getElementById('page-title').textContent = titles[sectionId] || sectionId;
    
    state.currentSection = sectionId;
}

// Alias for navigateTo (used in onclick handlers)
function showSection(sectionId) {
    navigateTo(sectionId);
}

// ============================================================================
// Action Cards
// ============================================================================

function initActionCards() {
    const actionCards = document.querySelectorAll('.action-card');
    
    actionCards.forEach(card => {
        card.addEventListener('click', () => {
            const action = card.dataset.action;
            navigateTo(action);
        });
    });
}

// ============================================================================
// Tabs
// ============================================================================

function initTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.dataset.tab;
            
            // Update buttons
            btn.parentElement.querySelectorAll('.tab-btn').forEach(b => {
                b.classList.toggle('active', b === btn);
            });
            
            // Update content
            const container = btn.closest('.section-card');
            container.querySelectorAll('.tab-content').forEach(content => {
                content.classList.toggle('active', content.id === `${tabId}-tab`);
            });
        });
    });
    
    // Profile checkbox toggle
    const createProfileCheckbox = document.getElementById('create-profile');
    if (createProfileCheckbox) {
        createProfileCheckbox.addEventListener('change', () => {
            document.getElementById('profile-fields').classList.toggle('hidden', !createProfileCheckbox.checked);
        });
    }
    
    // Topology selection
    const topologySelect = document.getElementById('cto-topology');
    if (topologySelect) {
        topologySelect.addEventListener('change', updateTopologyParams);
    }
}

function updateTopologyParams() {
    const topology = document.getElementById('cto-topology').value;
    const paramsContainer = document.getElementById('topology-params');
    const fieldsContainer = document.getElementById('topology-param-fields');
    
    const topologyParams = {
        standalone: [
            { id: 'system_name', label: 'System Name', placeholder: 'IHUB-001' },
            { id: 'mgmt_ip', label: 'Management IP', placeholder: '192.168.1.1' }
        ],
        ring: [
            { id: 'system_name', label: 'System Name', placeholder: 'IHUB-RING-001' },
            { id: 'ring_id', label: 'Ring ID', placeholder: '1', type: 'number' },
            { id: 'ring_port0', label: 'Ring Port 0', placeholder: '1/1/1' },
            { id: 'ring_port1', label: 'Ring Port 1', placeholder: '1/1/2' }
        ],
        mesh: [
            { id: 'system_name', label: 'System Name', placeholder: 'IHUB-MESH-001' }
        ],
        dual_homing: [
            { id: 'system_name', label: 'System Name', placeholder: 'IHUB-DH-001' },
            { id: 'primary_uplink', label: 'Primary Uplink', placeholder: '1/1/1' },
            { id: 'secondary_uplink', label: 'Secondary Uplink', placeholder: '1/1/2' }
        ],
        lag_hierarchy: [
            { id: 'system_name', label: 'System Name', placeholder: 'IHUB-LAG-001' },
            { id: 'lag_id', label: 'LAG ID', placeholder: '1', type: 'number' },
            { id: 'member_ports', label: 'Member Ports', placeholder: '1/1/1,1/1/2' }
        ]
    };
    
    if (topology && topologyParams[topology]) {
        fieldsContainer.innerHTML = topologyParams[topology].map(param => `
            <div class="form-group">
                <label for="tp-${param.id}">${param.label}</label>
                <input type="${param.type || 'text'}" id="tp-${param.id}" placeholder="${param.placeholder}">
            </div>
        `).join('');
        paramsContainer.classList.remove('hidden');
    } else {
        paramsContainer.classList.add('hidden');
    }
}

// ============================================================================
// Forms
// ============================================================================

function initForms() {
    // Precheck form
    document.getElementById('precheck-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await runFullPrechecks();
    });
    
    // Image check form
    document.getElementById('image-check-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await checkCurrentImage();
    });
    
    // Image workflow button
    document.getElementById('run-image-workflow-btn')?.addEventListener('click', async () => {
        await runImageWorkflow();
    });
    
    // Skip to Altiplano button
    document.getElementById('skip-to-altiplano-btn')?.addEventListener('click', () => {
        skipToAltiplano();
    });
    
    // Source image choice radio buttons
    document.querySelectorAll('input[name="source-image-choice"]').forEach(radio => {
        radio.addEventListener('change', () => {
            const sourceUrlGroup = document.getElementById('source-image-url-group');
            if (radio.value === 'download' && radio.checked) {
                sourceUrlGroup.classList.remove('hidden');
            } else {
                sourceUrlGroup.classList.add('hidden');
            }
        });
    });
    
    // Target image choice radio buttons
    document.querySelectorAll('input[name="target-image-choice"]').forEach(radio => {
        radio.addEventListener('change', () => {
            const softwareFields = document.getElementById('software-download-fields');
            if (radio.value === 'download' && radio.checked) {
                softwareFields.classList.remove('hidden');
                // Check available ports when showing software fields
                checkSoftwarePorts();
            } else {
                softwareFields.classList.add('hidden');
            }
        });
    });
    
    // Altiplano management toggle
    const altiplanoToggle = document.getElementById('use-altiplano-toggle');
    if (altiplanoToggle) {
        altiplanoToggle.addEventListener('change', () => {
            const altiplanoInfo = document.getElementById('altiplano-upgrade-info');
            const manualTarget = document.getElementById('manual-target-software');
            const toggleStatus = document.getElementById('altiplano-toggle-status');
            const softwareDownloadFields = document.getElementById('software-download-fields');
            const skipRadio = document.querySelector('input[name="target-image-choice"][value="skip"]');
            
            if (altiplanoToggle.checked) {
                // Using Altiplano - hide manual software options and reset state
                altiplanoInfo.classList.remove('hidden');
                manualTarget.classList.add('hidden');
                softwareDownloadFields.classList.add('hidden');
                toggleStatus.textContent = 'Yes';
                toggleStatus.classList.remove('no');
                // Reset radio to "skip" option
                if (skipRadio) skipRadio.checked = true;
            } else {
                // Not using Altiplano - show manual software options
                altiplanoInfo.classList.add('hidden');
                manualTarget.classList.remove('hidden');
                toggleStatus.textContent = 'No';
                toggleStatus.classList.add('no');
            }
        });
    }
    
    // Check ports button
    document.getElementById('check-ports-btn')?.addEventListener('click', () => {
        checkSoftwarePorts();
    });
    
    // Factory image form (legacy support)
    document.getElementById('factory-image-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await downloadFactoryImage();
    });
    
    // CTO form
    document.getElementById('cto-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await applyCTOConfig();
    });
    
    // Artifacts form
    document.getElementById('artifacts-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await downloadArtifacts();
    });
    
    // Intents form (Profile Creation)
    document.getElementById('intents-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await createIntentProfile();
    });
    
    // Intent Creation form (Combined: Navigate + Create)
    document.getElementById('intent-creation-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await createIntentFull();
    });
    
    // Upgrade form
    document.getElementById('upgrade-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await performSoftwareUpgrade();
    });
    
    // Workflow form
    document.getElementById('workflow-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await executeWorkflow();
    });
    
    // Settings form
    document.getElementById('settings-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveSettings();
    });
    
    // ========== Artifact Download Forms ==========
    
    // Device type change -> update shelf type options
    document.getElementById('ext-device-type')?.addEventListener('change', updateShelfTypeOptions);
    
    // Get URLs button
    document.getElementById('ext-get-urls-btn')?.addEventListener('click', async () => {
        await getArtifactUrls();
    });
    
    // Combined Download Artifacts form
    document.getElementById('download-artifacts-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await downloadAllArtifacts();
    });
    
    // Load blueprint versions button (derives shelf family from device type)
    document.getElementById('bp-load-versions-btn')?.addEventListener('click', async () => {
        await loadBlueprintVersions();
    });
    
    // ========== Import to Altiplano Forms (Split UI) ==========
    
    // Refresh extensions list
    document.getElementById('refresh-extensions-btn')?.addEventListener('click', async () => {
        await refreshDownloadedArtifacts();
    });
    
    // Refresh software list
    document.getElementById('refresh-software-btn')?.addEventListener('click', async () => {
        await refreshDownloadedArtifacts();
    });
    
    // Legacy refresh button (for backward compatibility)
    document.getElementById('refresh-artifacts-btn')?.addEventListener('click', async () => {
        await refreshDownloadedArtifacts();
    });
    
    // Import extensions & blueprints button
    document.getElementById('import-extensions-btn')?.addEventListener('click', async () => {
        await importExtensionsToAltiplano();
    });
    
    // Import software packages button
    document.getElementById('import-software-btn')?.addEventListener('click', async () => {
        await importSoftwareToAltiplano();
    });
    
    // Legacy import form (for backward compatibility)
    document.getElementById('import-altiplano-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await importToAltiplano();
    });
}

// ============================================================================
// API Functions
// ============================================================================

async function apiCall(endpoint, method = 'GET', data = null) {
    const options = {
        method,
        headers: {
            'Content-Type': 'application/json'
        }
    };
    
    if (data) {
        options.body = JSON.stringify(data);
    }
    
    try {
        const response = await fetch(`${API_BASE}${endpoint}`, options);
        const result = await response.json();
        return result;
    } catch (error) {
        console.error('API Error:', error);
        throw error;
    }
}

async function checkServerStatus() {
    const statusEl = document.getElementById('server-status');
    
    try {
        const result = await apiCall('/health');
        
        if (result.status === 'healthy') {
            statusEl.className = 'status-indicator connected';
            statusEl.querySelector('span:last-child').textContent = 'Connected';
            state.serverStatus = 'connected';
        }
    } catch (error) {
        statusEl.className = 'status-indicator error';
        statusEl.querySelector('span:last-child').textContent = 'Disconnected';
        state.serverStatus = 'disconnected';
    }
}

// ============================================================================
// Precheck Operations
// ============================================================================

async function runReachabilityCheck() {
    const deviceIp = document.getElementById('precheck-device-ip').value;
    
    if (!deviceIp) {
        showToast('Please enter a device IP address', 'error');
        return;
    }
    
    showLoading('Checking device reachability...');
    
    try {
        const result = await apiCall('/prechecks/reachability', 'POST', {
            device_ip: deviceIp
        });
        
        showResults('precheck-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to check reachability', 'error');
    }
}

async function runFullPrechecks() {
    const data = {
        device_ip: document.getElementById('precheck-device-ip').value,
        username: document.getElementById('precheck-username').value,
        password: document.getElementById('precheck-password').value,
        port: parseInt(document.getElementById('precheck-port').value) || 22
    };
    
    // Add GICI configuration if enabled
    const giciEnabled = document.getElementById('gici-enabled')?.checked;
    if (giciEnabled) {
        data.gici_config = {
            enabled: true,
            console_type: document.getElementById('gici-console-type')?.value || 'telnet',
            gici_type: document.getElementById('gici-type')?.value || 'nt-a-core1',
            terminal_server_ip: document.getElementById('gici-server-ip')?.value || '',
            terminal_server_port: parseInt(document.getElementById('gici-server-port')?.value) || 23,
            line_number: parseInt(document.getElementById('gici-line-number')?.value) || 2,
            terminal_server_username: document.getElementById('gici-ts-username')?.value || 'admin',
            terminal_server_password: document.getElementById('gici-ts-password')?.value || 'FNBBNchenn@!'
        };
    }
    
    showLoading('Running full prechecks...' + (giciEnabled ? ' (GICI fallback enabled)' : ''));
    
    try {
        const result = await apiCall('/prechecks/full', 'POST', data);
        
        showResults('precheck-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to run prechecks', 'error');
    }
}

// ============================================================================
// Factory Image Operations
// ============================================================================

async function checkCurrentImage() {
    const data = {
        device_ip: document.getElementById('fi-device-ip').value,
        username: document.getElementById('fi-username').value || 'admin',
        password: document.getElementById('fi-password').value || 'admin',
        port: parseInt(document.getElementById('fi-port').value) || 922
    };
    
    if (!data.device_ip) {
        showToast('Please enter a device IP address', 'error');
        return;
    }
    
    showLoading('Checking current image via IHUB (port ' + data.port + ')...');
    
    try {
        const result = await apiCall('/image/check', 'POST', data);
        
        hideLoading();
        
        const statusPanel = document.getElementById('current-image-status');
        statusPanel.classList.remove('hidden');
        
        if (result.success) {
            const imageInfo = result.image_info;
            
            document.getElementById('image-builder').textContent = imageInfo.builder || 'Unknown';
            document.getElementById('image-build-date').textContent = imageInfo.build_date || 'Unknown';
            document.getElementById('active-image-path').textContent = imageInfo.active_image_path || 'N/A';
            
            const bbStatus = document.getElementById('bb-status');
            const bbWarning = document.getElementById('bb-warning');
            
            if (result.is_bb) {
                bbStatus.textContent = 'BB (Black Build)';
                bbStatus.className = 'value badge badge-warning';
                bbWarning.classList.remove('hidden');
                showToast('BB (Black Build) image detected - built by ' + imageInfo.builder, 'warning');
            } else {
                bbStatus.textContent = 'MS (Mainstream)';
                bbStatus.className = 'value badge badge-success';
                bbWarning.classList.add('hidden');
                showToast('Mainstream image - built by bmc on ' + imageInfo.build_date, 'success');
            }
            
            // Store current image info in state
            state.currentImage = imageInfo;
        } else {
            document.getElementById('image-builder').textContent = 'Error';
            document.getElementById('image-build-date').textContent = '--';
            document.getElementById('bb-status').textContent = 'Unknown';
            document.getElementById('bb-status').className = 'value badge';
            showToast(result.error || 'Failed to check image', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to check current image: ' + error, 'error');
    }
}

async function runImageWorkflow() {
    const deviceIp = document.getElementById('fi-device-ip').value;
    
    if (!deviceIp) {
        showToast('Please enter a device IP address', 'error');
        return;
    }
    
    const sourceChoice = document.querySelector('input[name="source-image-choice"]:checked')?.value || 'current';
    const targetChoice = document.querySelector('input[name="target-image-choice"]:checked')?.value || 'skip';
    
    // If user selected software download via NETCONF/CLI
    if (targetChoice === 'download') {
        await runSoftwareDownload();
        return;
    }
    
    // Otherwise use the legacy image workflow
    const data = {
        device_ip: deviceIp,
        port: parseInt(document.getElementById('fi-port').value) || 922,
        username: document.getElementById('fi-username').value || 'admin',
        password: document.getElementById('fi-password').value || 'admin',
        use_current_as_source: sourceChoice === 'current',
        source_image_url: sourceChoice === 'download' ? document.getElementById('fi-source-url').value : '',
        skip_image_operation: targetChoice === 'skip'
    };
    
    if (targetChoice === 'skip') {
        showToast('No software operation selected. Proceeding to next step.', 'info');
        skipToAltiplano();
        return;
    }
    
    showLoading('Running image workflow... This may take several minutes.');
    
    try {
        const result = await apiCall('/image/workflow', 'POST', data);
        
        hideLoading();
        showImageWorkflowResults(result);
        
        if (result.success) {
            showToast('Image workflow completed successfully', 'success');
        } else {
            showToast(result.error || 'Image workflow failed', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to run image workflow: ' + error, 'error');
    }
}

async function runImageWorkflowAsync() {
    const deviceIp = document.getElementById('fi-device-ip').value;
    
    if (!deviceIp) {
        showToast('Please enter a device IP address', 'error');
        return;
    }
    
    const sourceChoice = document.querySelector('input[name="source-image-choice"]:checked')?.value || 'current';
    const targetChoice = document.querySelector('input[name="target-image-choice"]:checked')?.value || 'skip';
    
    const data = {
        device_ip: deviceIp,
        port: parseInt(document.getElementById('fi-port').value) || 922,
        username: document.getElementById('fi-username').value || 'admin',
        password: document.getElementById('fi-password').value || 'admin',
        use_current_as_source: sourceChoice === 'current',
        source_image_url: sourceChoice === 'download' ? document.getElementById('fi-source-url').value : '',
        target_image_url: targetChoice !== 'skip' ? document.getElementById('fi-target-url').value : '',
        ftp_username: document.getElementById('fi-ftp-username').value || 'anonymous',
        ftp_password: document.getElementById('fi-ftp-password').value || '',
        skip_image_operation: targetChoice === 'skip'
    };
    
    showLoading('Submitting image workflow job...');
    
    try {
        const result = await apiCall('/image/workflow/async', 'POST', data);
        
        hideLoading();
        
        if (result.success) {
            showToast('Image workflow job submitted. Job ID: ' + result.job_id, 'success');
            // Could start polling for status here
        } else {
            showToast(result.error || 'Failed to submit job', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to submit image workflow job: ' + error, 'error');
    }
}

function showImageWorkflowResults(result) {
    const resultsPanel = document.getElementById('factory-image-results');
    const resultsContent = resultsPanel.querySelector('.results-content');
    
    resultsPanel.classList.remove('hidden');
    
    let html = '<div class="workflow-results">';
    
    // Summary
    html += `<div class="result-summary ${result.success ? 'success' : 'error'}">`;
    html += `<i class="fas ${result.success ? 'fa-check-circle' : 'fa-times-circle'}"></i>`;
    html += `<span>${result.success ? 'Workflow Completed Successfully' : 'Workflow Failed'}</span>`;
    html += '</div>';
    
    // Image info
    if (result.current_image) {
        html += '<div class="result-section">';
        html += '<h4>Current Image</h4>';
        html += `<p>Version: <strong>${result.current_image.version || 'Unknown'}</strong></p>`;
        if (result.is_bb) {
            html += '<p class="warning"><i class="fas fa-exclamation-triangle"></i> BB Image Detected</p>';
        }
        html += '</div>';
    }
    
    // Source/Target info
    if (result.source_image) {
        html += `<p>Source Image: <strong>${result.source_image}</strong></p>`;
    }
    if (result.target_image) {
        html += `<p>Target Image: <strong>${result.target_image}</strong></p>`;
    }
    
    // Steps
    if (result.steps && result.steps.length > 0) {
        html += '<div class="result-section">';
        html += '<h4>Steps Completed</h4>';
        html += '<ul class="step-list">';
        result.steps.forEach(step => {
            const icon = step.status === 'success' ? 'fa-check' : 
                         step.status === 'failed' ? 'fa-times' :
                         step.status === 'warning' ? 'fa-exclamation' : 'fa-clock';
            const statusClass = step.status === 'success' ? 'success' :
                                step.status === 'failed' ? 'error' :
                                step.status === 'warning' ? 'warning' : 'pending';
            html += `<li class="${statusClass}"><i class="fas ${icon}"></i> ${step.step}: ${step.message}</li>`;
        });
        html += '</ul>';
        html += '</div>';
    }
    
    // Error
    if (result.error) {
        html += `<div class="result-error"><strong>Error:</strong> ${result.error}</div>`;
    }
    
    html += '</div>';
    
    resultsContent.innerHTML = html;
}

function skipToAltiplano() {
    // Navigate to Altiplano section
    const altiplanoNav = document.querySelector('.nav-item[data-section="altiplano"]');
    if (altiplanoNav) {
        altiplanoNav.click();
    }
    showToast('Image operations skipped. Proceeding to Altiplano onboarding.', 'info');
}

// Legacy function for backwards compatibility
async function downloadFactoryImage() {
    await runImageWorkflow();
}

// ============================================================================
// Software Download Operations (NETCONF/CLI)
// ============================================================================

async function checkSoftwarePorts() {
    const deviceIp = document.getElementById('fi-device-ip').value;
    
    if (!deviceIp) {
        document.getElementById('sw-connection-method').textContent = 'Enter device IP first';
        return;
    }
    
    document.getElementById('sw-connection-method').textContent = 'Checking...';
    
    try {
        const result = await apiCall('/software/ports', 'POST', { device_ip: deviceIp });
        
        if (result.success) {
            const ports = result.ports;
            let methodText = '';
            
            if (ports.netconf_832 && ports.cli_940) {
                methodText = 'NETCONF (832) ✓ | CLI (940) ✓ - Will use NETCONF';
            } else if (ports.netconf_832) {
                methodText = 'NETCONF (832) ✓ | CLI (940) ✗ - Will use NETCONF';
            } else if (ports.cli_940) {
                methodText = 'NETCONF (832) ✗ | CLI (940) ✓ - Will use CLI Macros';
            } else {
                methodText = 'No ports available! Check device connectivity.';
            }
            
            document.getElementById('sw-connection-method').textContent = methodText;
            state.softwarePorts = ports;
        } else {
            document.getElementById('sw-connection-method').textContent = 'Port check failed: ' + result.error;
        }
    } catch (error) {
        document.getElementById('sw-connection-method').textContent = 'Error checking ports';
    }
}

async function runSoftwareDownload() {
    const deviceIp = document.getElementById('fi-device-ip').value;
    const buildUrl = document.getElementById('sw-build-url').value;
    const swName = document.getElementById('sw-name').value;
    
    if (!deviceIp || !buildUrl || !swName) {
        showToast('Device IP, Build URL, and Software Name are required', 'error');
        return;
    }
    
    // Gather credentials from new fields
    const netconfUsername = document.getElementById('netconf-username')?.value || 'admin';
    const netconfPassword = document.getElementById('netconf-password')?.value || 'admin';
    const netconfPassword2 = document.getElementById('netconf-password2')?.value || '';
    const cliUsername = document.getElementById('cli-username')?.value || 'cli_user';
    const cliPassword = document.getElementById('cli-password')?.value || 'cli_user';
    const cliPassword2 = document.getElementById('cli-password2')?.value || '';
    
    const data = {
        device_ip: deviceIp,
        build_url: buildUrl,
        sw_name: swName,
        default_datastore: document.getElementById('sw-default-datastore').value === 'true',
        verify_enable: document.getElementById('sw-verify-enable').value === 'true',
        prefer_netconf: true,
        // NETCONF credentials (Port 832 - shelf-ne)
        netconf_username: netconfUsername,
        netconf_password: netconfPassword,
        netconf_password2: netconfPassword2,
        // CLI credentials (Port 940 - techsupport)
        cli_username: cliUsername,
        cli_password: cliPassword,
        cli_password2: cliPassword2
    };
    
    // Use async endpoint - runs in background
    try {
        const result = await apiCall('/software/download/async', 'POST', data);
        
        if (result.success && result.job_id) {
            const jobId = result.job_id;
            
            // Show notification that job is running in background
            showBackgroundJobNotification(jobId, swName, deviceIp);
            showToast(`Software download started in background (Job ID: ${jobId.substring(0, 8)}...)`, 'success');
            
            // Start polling for completion
            pollSoftwareJobStatus(jobId, swName);
        } else {
            showToast(result.error || 'Failed to start software download', 'error');
        }
    } catch (error) {
        showToast('Failed to start software workflow: ' + error, 'error');
    }
}

// Track active software jobs
state.activeSwJobs = state.activeSwJobs || {};

function showBackgroundJobNotification(jobId, swName, deviceIp) {
    // Create or update background jobs panel
    let jobsPanel = document.getElementById('background-jobs-panel');
    
    if (!jobsPanel) {
        jobsPanel = document.createElement('div');
        jobsPanel.id = 'background-jobs-panel';
        jobsPanel.className = 'background-jobs-panel';
        jobsPanel.innerHTML = `
            <div class="jobs-header">
                <i class="fas fa-tasks"></i>
                <span>Background Jobs</span>
                <button class="btn-minimize" onclick="toggleJobsPanel()">
                    <i class="fas fa-chevron-down"></i>
                </button>
            </div>
            <div class="jobs-list" id="background-jobs-list"></div>
        `;
        document.body.appendChild(jobsPanel);
    }
    
    jobsPanel.classList.remove('hidden');
    
    const jobsList = document.getElementById('background-jobs-list');
    const jobElement = document.createElement('div');
    jobElement.id = `job-${jobId}`;
    jobElement.className = 'job-item running';
    jobElement.innerHTML = `
        <div class="job-info">
            <span class="job-name">${swName}</span>
            <span class="job-device">${deviceIp}</span>
        </div>
        <div class="job-status">
            <i class="fas fa-spinner fa-spin"></i>
            <span class="job-progress">Downloading...</span>
        </div>
    `;
    jobsList.appendChild(jobElement);
    
    state.activeSwJobs[jobId] = { swName, deviceIp, startTime: Date.now() };
}

function toggleJobsPanel() {
    const panel = document.getElementById('background-jobs-panel');
    if (panel) {
        panel.classList.toggle('minimized');
        const icon = panel.querySelector('.btn-minimize i');
        if (icon) {
            icon.className = panel.classList.contains('minimized') 
                ? 'fas fa-chevron-up' 
                : 'fas fa-chevron-down';
        }
    }
}

/**
 * Generic job status polling function that returns a promise with the result
 * @param {string} jobId - The job ID to poll
 * @param {number} pollInterval - Interval between polls in ms (default: 3000)
 * @param {number} maxPolls - Maximum number of poll attempts (default: 200 = ~10 minutes)
 * @returns {Promise<Object>} - Resolves with job result or rejects on error/timeout
 */
async function pollJobStatus(jobId, pollInterval = 3000, maxPolls = 200) {
    return new Promise((resolve, reject) => {
        let pollCount = 0;
        
        const poll = async () => {
            pollCount++;
            
            try {
                const result = await apiCall(`/jobs/${jobId}`, 'GET');
                
                if (result.job) {
                    const job = result.job;
                    
                    if (job.status === 'completed') {
                        // Return the job result
                        resolve({
                            success: job.result?.success ?? true,
                            ...job.result,
                            job_id: jobId
                        });
                        return;
                    } else if (job.status === 'failed') {
                        // Return failure
                        resolve({
                            success: false,
                            message: job.error || job.result?.message || 'Job failed',
                            error: job.error,
                            ...job.result,
                            job_id: jobId
                        });
                        return;
                    } else if (job.status === 'running' && pollCount < maxPolls) {
                        // Continue polling
                        setTimeout(poll, pollInterval);
                    } else {
                        // Timeout
                        resolve({
                            success: false,
                            message: 'Job timed out',
                            job_id: jobId
                        });
                    }
                } else {
                    // No job found
                    if (pollCount < maxPolls) {
                        setTimeout(poll, pollInterval);
                    } else {
                        resolve({
                            success: false,
                            message: 'Job not found',
                            job_id: jobId
                        });
                    }
                }
            } catch (error) {
                console.error('Poll error:', error);
                if (pollCount < maxPolls) {
                    setTimeout(poll, pollInterval);
                } else {
                    reject(error);
                }
            }
        };
        
        // Start polling
        poll();
    });
}

async function pollSoftwareJobStatus(jobId, swName) {
    const pollInterval = 5000; // 5 seconds
    const maxPolls = 360; // 30 minutes max
    let pollCount = 0;
    
    const poll = async () => {
        pollCount++;
        
        try {
            const result = await apiCall(`/jobs/${jobId}`, 'GET');
            
            if (result.job) {
                const job = result.job;
                const jobElement = document.getElementById(`job-${jobId}`);
                
                if (jobElement) {
                    const progressSpan = jobElement.querySelector('.job-progress');
                    if (progressSpan) {
                        progressSpan.textContent = `${job.progress || 0}% - ${job.message || 'Processing...'}`;
                    }
                }
                
                if (job.status === 'completed') {
                    // Job completed - show popup notification
                    showJobCompletionPopup(jobId, swName, job.result, true);
                    updateJobElementStatus(jobId, 'completed');
                    delete state.activeSwJobs[jobId];
                    return;
                } else if (job.status === 'failed') {
                    // Job failed - show popup notification
                    showJobCompletionPopup(jobId, swName, job.result, false, job.error);
                    updateJobElementStatus(jobId, 'failed');
                    delete state.activeSwJobs[jobId];
                    return;
                } else if (job.status === 'running' && pollCount < maxPolls) {
                    // Continue polling
                    setTimeout(poll, pollInterval);
                } else {
                    // Timeout
                    showToast(`Software job timed out after 30 minutes`, 'warning');
                    updateJobElementStatus(jobId, 'timeout');
                }
            }
        } catch (error) {
            console.error('Poll error:', error);
            if (pollCount < maxPolls) {
                setTimeout(poll, pollInterval);
            }
        }
    };
    
    // Start polling
    setTimeout(poll, pollInterval);
}

function updateJobElementStatus(jobId, status) {
    const jobElement = document.getElementById(`job-${jobId}`);
    if (jobElement) {
        jobElement.className = `job-item ${status}`;
        const icon = jobElement.querySelector('.job-status i');
        const progressSpan = jobElement.querySelector('.job-progress');
        
        if (status === 'completed') {
            icon.className = 'fas fa-check-circle';
            progressSpan.textContent = 'Completed';
        } else if (status === 'failed') {
            icon.className = 'fas fa-times-circle';
            progressSpan.textContent = 'Failed';
        } else if (status === 'timeout') {
            icon.className = 'fas fa-clock';
            progressSpan.textContent = 'Timeout';
        }
    }
}

function showJobCompletionPopup(jobId, swName, result, success, error = null) {
    // Create modal popup
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.id = `modal-${jobId}`;
    
    const statusClass = success ? 'success' : 'error';
    const statusIcon = success ? 'fa-check-circle' : 'fa-times-circle';
    const statusText = success ? 'Software Workflow Completed' : 'Software Workflow Failed';
    
    let stepsHtml = '';
    if (result && result.steps) {
        stepsHtml = '<div class="modal-steps">';
        result.steps.forEach((step, index) => {
            const stepIcon = step.success ? 'fa-check' : 'fa-times';
            const stepClass = step.success ? 'success' : 'error';
            stepsHtml += `
                <div class="modal-step ${stepClass}">
                    <i class="fas ${stepIcon}"></i>
                    <strong>${step.operation}:</strong> ${step.message || step.error || 'N/A'}
                </div>
            `;
            // Add console output if available
            if (step.raw_response) {
                const responseId = `modal-response-${jobId}-${index}`;
                stepsHtml += `
                    <button class="btn-small btn-outline" onclick="toggleRawResponse('${responseId}')">
                        <i class="fas fa-terminal"></i> Show Console Output
                    </button>
                    <pre id="${responseId}" class="raw-response hidden">${escapeHtml(step.raw_response)}</pre>
                `;
            }
        });
        stepsHtml += '</div>';
    }
    
    const errorHtml = error ? `<div class="modal-error"><strong>Error:</strong> ${error}</div>` : '';
    
    modal.innerHTML = `
        <div class="modal-content">
            <div class="modal-header ${statusClass}">
                <i class="fas ${statusIcon}"></i>
                <h3>${statusText}</h3>
            </div>
            <div class="modal-body">
                <p><strong>Software:</strong> ${swName}</p>
                <p><strong>Method:</strong> ${result?.method_used?.toUpperCase() || 'N/A'}</p>
                ${stepsHtml}
                ${errorHtml}
            </div>
            <div class="modal-footer">
                <button class="btn btn-primary" onclick="closeJobModal('${jobId}')">
                    <i class="fas fa-times"></i> Close
                </button>
                <button class="btn btn-secondary" onclick="showResultsInMainPanel('${jobId}')">
                    <i class="fas fa-external-link-alt"></i> View in Panel
                </button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // Store result for viewing in main panel
    state.completedJobResults = state.completedJobResults || {};
    state.completedJobResults[jobId] = result;
    
    // Play notification sound (if available)
    playNotificationSound();
    
    // Show browser notification if permitted
    showBrowserNotification(statusText, `Software: ${swName}`, success);
}

function closeJobModal(jobId) {
    const modal = document.getElementById(`modal-${jobId}`);
    if (modal) {
        modal.remove();
    }
}

function showResultsInMainPanel(jobId) {
    closeJobModal(jobId);
    const result = state.completedJobResults?.[jobId];
    if (result) {
        showSoftwareWorkflowResults(result);
        // Scroll to factory image section
        showSection('factory-image');
    }
}

function playNotificationSound() {
    try {
        // Create a simple beep sound using Web Audio API
        const audioContext = new (window.AudioContext || window.webkitAudioContext)();
        const oscillator = audioContext.createOscillator();
        const gainNode = audioContext.createGain();
        
        oscillator.connect(gainNode);
        gainNode.connect(audioContext.destination);
        
        oscillator.frequency.value = 800;
        oscillator.type = 'sine';
        gainNode.gain.value = 0.1;
        
        oscillator.start();
        setTimeout(() => oscillator.stop(), 200);
    } catch (e) {
        // Audio not available, ignore
    }
}

function showBrowserNotification(title, body, success) {
    if ('Notification' in window && Notification.permission === 'granted') {
        new Notification(title, {
            body: body,
            icon: 'favicon.svg',
            tag: 'ignite-job'
        });
    } else if ('Notification' in window && Notification.permission !== 'denied') {
        Notification.requestPermission();
    }
}

function showSoftwareWorkflowResults(result) {
    const resultsPanel = document.getElementById('factory-image-results');
    const resultsContent = resultsPanel.querySelector('.results-content');
    
    resultsPanel.classList.remove('hidden');
    
    let html = '<div class="workflow-results">';
    
    // Summary
    html += `<div class="result-summary ${result.success ? 'success' : 'error'}">`;
    html += `<i class="fas ${result.success ? 'fa-check-circle' : 'fa-times-circle'}"></i>`;
    html += `<span>${result.success ? 'Software Workflow Completed' : 'Software Workflow Failed'}</span>`;
    html += '</div>';
    
    // Method used
    if (result.method_used) {
        html += `<p>Method: <strong>${result.method_used.toUpperCase()}</strong> ` +
                `(${result.method_used === 'netconf' ? 'Port 832' : 'Port 940'})</p>`;
    }
    
    // Config info
    if (result.config) {
        html += '<div class="result-section">';
        html += '<h4>Configuration</h4>';
        html += `<p>Software: <strong>${result.config.sw_name}</strong></p>`;
        html += `<p>URL: <code>${result.config.build_url}</code></p>`;
        html += `<p>Default Datastore: ${result.config.default_datastore ? 'Yes' : 'No'}</p>`;
        html += '</div>';
    }
    
    // Steps
    if (result.steps && result.steps.length > 0) {
        html += '<div class="result-section">';
        html += '<h4>Steps</h4>';
        html += '<ul class="step-list">';
        result.steps.forEach((step, index) => {
            const icon = step.success ? 'fa-check' : 'fa-times';
            const statusClass = step.success ? 'success' : 'error';
            html += `<li class="${statusClass}">`;
            html += `<i class="fas ${icon}"></i> `;
            html += `<strong>${step.operation}:</strong> ${step.message}`;
            if (step.error) {
                html += `<br><span class="step-error">Error: ${step.error}</span>`;
            }
            // Show raw response for debugging (collapsible)
            if (step.raw_response) {
                const responseId = `raw-response-${index}`;
                html += `<br><button class="btn-small btn-outline" onclick="toggleRawResponse('${responseId}')">`;
                html += '<i class="fas fa-terminal"></i> Show Console Output</button>';
                html += `<pre id="${responseId}" class="raw-response hidden">${escapeHtml(step.raw_response)}</pre>`;
            }
            html += '</li>';
        });
        html += '</ul>';
        html += '</div>';
    }
    
    // Error
    if (result.error) {
        html += `<div class="result-error"><strong>Error:</strong> ${result.error}</div>`;
    }
    
    html += '</div>';
    
    resultsContent.innerHTML = html;
}

// ============================================================================
// CTO Configuration Operations
// ============================================================================

// Topology descriptions
const TOPOLOGY_DESCRIPTIONS = {
    'oob_mgmt': 'Out-of-Band management - device managed directly via OOB port (1/2/1). No interconnection ports needed.',
    'inband_uplink_port': 'Inband management via single uplink port. Primary DUT connects to Secondary DUT via one port.',
    'inband_uplink_lag': 'Inband management via LAG bundle. Primary DUT connects to Secondary DUT via Link Aggregation.',
    'inband_rstp': 'Inband management with RSTP (Rapid Spanning Tree Protocol) for mesh topology loop prevention.',
    'inband_mstp': 'Inband management with MSTP (Multiple Spanning Tree Protocol) for mesh topology with per-VLAN trees.',
    'inband_erps': 'Inband management with ERPS (Ethernet Ring Protection Switching) for ring topology protection.'
};

// Topology requires second port
const TOPOLOGIES_WITH_DUAL_PORTS = ['inband_uplink_lag', 'inband_rstp', 'inband_mstp', 'inband_erps'];

function initCTOTopologySelector() {
    const topologySelect = document.getElementById('cto-topology');
    if (!topologySelect) return;
    
    topologySelect.addEventListener('change', () => {
        const topology = topologySelect.value;
        updateCTOFormSections(topology);
    });
    
    // Preview button
    document.getElementById('cto-preview-btn')?.addEventListener('click', previewCTOCommands);
    
    // Dry run button
    document.getElementById('cto-dry-run-btn')?.addEventListener('click', () => {
        applyCTOConfig(true);
    });
}

function updateCTOFormSections(topology) {
    // Show/hide description
    const descBox = document.getElementById('topology-description');
    const descText = document.getElementById('topology-desc-text');
    if (topology && TOPOLOGY_DESCRIPTIONS[topology]) {
        descText.textContent = TOPOLOGY_DESCRIPTIONS[topology];
        descBox.classList.remove('hidden');
    } else {
        descBox.classList.add('hidden');
    }
    
    // Show/hide main params fieldset
    const paramsFieldset = document.getElementById('topology-params-fieldset');
    const previewSection = document.getElementById('cto-preview-section');
    
    if (!topology) {
        paramsFieldset.classList.add('hidden');
        previewSection?.classList.add('hidden');
        return;
    }
    
    paramsFieldset.classList.remove('hidden');
    previewSection?.classList.remove('hidden');
    
    // Port config section
    const portSection = document.getElementById('port-config-section');
    const secondPortRow = document.getElementById('second-port-row');
    
    if (topology === 'oob_mgmt') {
        portSection.classList.add('hidden');
    } else {
        portSection.classList.remove('hidden');
        // Show second port row for dual-port topologies
        if (TOPOLOGIES_WITH_DUAL_PORTS.includes(topology)) {
            secondPortRow.classList.remove('hidden');
        } else {
            secondPortRow.classList.add('hidden');
        }
    }
    
    // LAG config section
    const lagSection = document.getElementById('lag-config-section');
    lagSection.classList.toggle('hidden', topology !== 'inband_uplink_lag');
    
    // STP config section
    const stpSection = document.getElementById('stp-config-section');
    const mstpParams = document.getElementById('mstp-params');
    
    if (topology === 'inband_rstp' || topology === 'inband_mstp') {
        stpSection.classList.remove('hidden');
        mstpParams.classList.toggle('hidden', topology !== 'inband_mstp');
    } else {
        stpSection.classList.add('hidden');
    }
    
    // ERPS config section
    const erpsSection = document.getElementById('erps-config-section');
    erpsSection.classList.toggle('hidden', topology !== 'inband_erps');
    
    // Update interface name default based on topology
    const ifNameInput = document.getElementById('cto-mgmt-interface-name');
    if (ifNameInput) {
        ifNameInput.value = topology === 'oob_mgmt' ? 'outband-mgmt-itf' : 'inband-mgmt-itf';
    }
}

function getCTOParameters() {
    const topology = document.getElementById('cto-topology').value;
    
    // Base parameters
    const params = {
        device_ip: document.getElementById('cto-device-ip').value,
        username: document.getElementById('cto-username').value,
        password: document.getElementById('cto-password').value,
        port: parseInt(document.getElementById('cto-port').value) || 22,
        topology_type: topology
    };
    
    // Custom config based on topology
    const customConfig = {
        // Management interface
        mgmt_interface_name: document.getElementById('cto-mgmt-interface-name').value,
        mgmt_interface_ip: document.getElementById('cto-mgmt-ip').value,
        prefix_length: document.getElementById('cto-prefix-length').value,
        mgmt_vlan_id: document.getElementById('cto-mgmt-vlan').value,
        mgmt_service_name: document.getElementById('cto-mgmt-service-name').value,
        // Routing
        static_route: document.getElementById('cto-static-route').value,
        interface_gateway_ip: document.getElementById('cto-gateway-ip').value
    };
    
    // Port config (not for OOB)
    if (topology !== 'oob_mgmt') {
        customConfig.interconnection_connector_port_1 = document.getElementById('cto-connector-port-1').value;
        customConfig.interconnection_port_1 = document.getElementById('cto-port-1').value;
        customConfig.connector_breakout = document.getElementById('cto-breakout').value;
        
        // Dual port topologies
        if (TOPOLOGIES_WITH_DUAL_PORTS.includes(topology)) {
            customConfig.interconnection_connector_port_2 = document.getElementById('cto-connector-port-2').value;
            customConfig.interconnection_port_2 = document.getElementById('cto-port-2').value;
        }
    }
    
    // LAG config
    if (topology === 'inband_uplink_lag') {
        customConfig.lag_id = document.getElementById('cto-lag-id').value;
    }
    
    // STP/RSTP/MSTP config
    if (topology === 'inband_rstp' || topology === 'inband_mstp') {
        customConfig.control_vpls_service_name = document.getElementById('cto-control-vpls-name').value;
        customConfig.control_vpls_service_id = document.getElementById('cto-control-vpls-id').value;
        
        if (topology === 'inband_mstp') {
            customConfig.mst_instance = document.getElementById('cto-mst-instance').value;
            customConfig.mst_path_cost = document.getElementById('cto-mst-path-cost').value;
            customConfig.mst_port_priority = document.getElementById('cto-mst-priority').value;
        }
    }
    
    // ERPS config
    if (topology === 'inband_erps') {
        customConfig.eth_ring_id = document.getElementById('cto-eth-ring-id').value;
        customConfig.rpl_node = document.getElementById('cto-rpl-node').value;
        customConfig.raps_vlan_id = document.getElementById('cto-raps-vlan').value;
        customConfig.control_vpls_service_name = document.getElementById('cto-control-vpls-name-erps').value;
        customConfig.mep_id_path_a = document.getElementById('cto-mep-id-a').value;
        customConfig.mep_id_path_b = document.getElementById('cto-mep-id-b').value;
        customConfig.remote_mep_path_a = document.getElementById('cto-remote-mep-a').value;
        customConfig.remote_mep_path_b = document.getElementById('cto-remote-mep-b').value;
    }
    
    params.custom_config = customConfig;
    return params;
}

async function previewCTOCommands() {
    const params = getCTOParameters();
    
    if (!params.topology_type) {
        showToast('Please select a topology first', 'error');
        return;
    }
    
    showLoading('Loading configuration preview...');
    
    try {
        const result = await apiCall('/cli/cto-preview', 'POST', params);
        
        const previewContainer = document.getElementById('cto-preview-container');
        const previewEl = document.getElementById('cto-preview-commands');
        if (result.success && result.commands) {
            previewEl.value = result.commands.join('\n');
            previewContainer.classList.remove('hidden');
        } else {
            previewEl.value = result.message || 'Failed to generate preview';
            previewContainer.classList.remove('hidden');
        }
        
        hideLoading();
    } catch (error) {
        hideLoading();
        showToast('Failed to preview commands', 'error');
    }
}

async function applyCTOConfig(dryRun = false) {
    const params = getCTOParameters();
    params.dry_run = dryRun;
    
    // Check if user has edited commands in preview
    const previewEl = document.getElementById('cto-preview-commands');
    const previewContainer = document.getElementById('cto-preview-container');
    if (previewEl && previewContainer && !previewContainer.classList.contains('hidden')) {
        const editedCommands = previewEl.value.trim();
        if (editedCommands) {
            // Send the edited commands to the backend
            params.edited_commands = editedCommands.split('\n').filter(cmd => cmd.trim());
        }
    }
    
    showLoading(dryRun ? 'Generating configuration preview...' : 'Applying CTO configuration...');
    
    try {
        const result = await apiCall('/cli/apply-cto', 'POST', params);
        
        showResults('cto-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to apply CTO configuration', 'error');
    }
}

// ============================================================================
// Altiplano Operations
// ============================================================================

async function downloadArtifacts() {
    const data = {
        altiplano_url: document.getElementById('alt-url').value,
        username: document.getElementById('alt-username').value,
        password: document.getElementById('alt-password').value,
        device_type: document.getElementById('alt-device-type').value,
        target_version: document.getElementById('alt-version').value,
        artifact_path: document.getElementById('alt-artifact-path').value
    };
    
    showLoading('Downloading artifacts from Altiplano...');
    
    try {
        const result = await apiCall('/altiplano/download-artifacts', 'POST', data);
        
        showResults('altiplano-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to download artifacts', 'error');
    }
}

/**
 * Toggle profile section visibility and enable/disable fields
 */
function toggleProfileSection(profileType) {
    const configDiv = document.getElementById(`${profileType}-profile-config`);
    const checkbox = document.getElementById(`create-${profileType}-profile`);
    
    if (configDiv) {
        if (checkbox && checkbox.checked) {
            configDiv.style.opacity = '1';
            configDiv.style.pointerEvents = 'auto';
        } else {
            configDiv.style.opacity = '0.5';
            configDiv.style.pointerEvents = 'none';
        }
    }
}

// ========================================
// Intent Creation Functions
// ========================================

/**
 * Toggle between Intent Creation and Profile Creation modes
 */
function toggleIntentProfileMode() {
    const mode = document.getElementById('intent-profile-mode').value;
    const intentSection = document.getElementById('intent-creation-section');
    const profileSection = document.getElementById('profile-creation-section');
    const modeDescription = document.getElementById('mode-description');
    
    if (mode === 'intents') {
        intentSection.style.display = 'block';
        profileSection.style.display = 'none';
        modeDescription.textContent = 'Navigate to intent types and create entries';
    } else {
        intentSection.style.display = 'none';
        profileSection.style.display = 'block';
        modeDescription.textContent = 'Create NTP, OAM, and Connector Port profiles';
    }
}

/**
 * Device type to family mapping
 */
function getDeviceFamilyFromType(deviceType) {
    const familyMap = {
        // FX Family
        'FANT-F': 'fx', 'FANT-G': 'fx', 'FANT-H': 'fx', 'FANT-M': 'fx',
        // MF Family
        'LANT-A': 'mf', 'LBNT-A': 'mf', 
        'LMNT-A': 'mf', 'LMNT-B': 'mf', 'LMNT-C': 'mf', 'LMNT-D': 'mf',
        // SF Family
        'SFMB-A': 'sf', 'SFMB-B': 'sf',
        // DF Family
        'DFMB-C': 'df'
    };
    return familyMap[deviceType] || null;
}

/**
 * Update shelf type options based on selected device type (for intent creation)
 * Uses the same DEVICE_SHELF_MAPPING as Profile creation
 */
function updateIntentShelfOptions() {
    const deviceType = document.getElementById('intent-device-type').value;
    const shelfSelect = document.getElementById('intent-shelf-type');
    
    shelfSelect.innerHTML = '<option value="">Select shelf type...</option>';
    
    // Use the same DEVICE_SHELF_MAPPING constant defined for profiles
    if (deviceType && DEVICE_SHELF_MAPPING && DEVICE_SHELF_MAPPING[deviceType]) {
        DEVICE_SHELF_MAPPING[deviceType].forEach(shelf => {
            const option = document.createElement('option');
            option.value = shelf;
            option.textContent = shelf;
            shelfSelect.appendChild(option);
        });
        
        // Auto-select if only one option
        if (DEVICE_SHELF_MAPPING[deviceType].length === 1) {
            shelfSelect.value = DEVICE_SHELF_MAPPING[deviceType][0];
        }
    }
}

/**
 * Update the intent type dropdown based on selected device type
 */
function updateIntentTypeFromDevice() {
    const deviceType = document.getElementById('intent-device-type').value;
    const intentTypeSelect = document.getElementById('intent-type-select');
    
    intentTypeSelect.innerHTML = '<option value="">Select intent type...</option>';
    
    if (!deviceType) return;
    
    // Derive family from device type
    const family = getDeviceFamilyFromType(deviceType);
    
    if (!family) {
        intentTypeSelect.innerHTML = '<option value="">Unknown device family</option>';
        return;
    }
    
    // Generate intent types based on family
    const intentTypes = [
        { value: `device-${family}`, label: `device-${family}` },
        { value: `device-config-${family}`, label: `device-config-${family}` },
        { value: 'uplink-connection', label: 'uplink-connection' }
    ];
    
    intentTypes.forEach(type => {
        const option = document.createElement('option');
        option.value = type.value;
        option.textContent = type.label;
        intentTypeSelect.appendChild(option);
    });
}

// Keep old function name for backward compatibility
function updateIntentTypeOptions() {
    updateIntentTypeFromDevice();
}

/**
 * Show/hide dynamic fields based on selected intent type
 */
function updateDeviceIntentFields() {
    const intentType = document.getElementById('intent-type-select').value;
    const submitBtn = document.getElementById('intent-submit-btn');
    const submitHint = document.getElementById('intent-submit-hint');
    
    // Hide all dynamic field sections
    document.getElementById('device-intent-fields').style.display = 'none';
    document.getElementById('device-config-fields').style.display = 'none';
    document.getElementById('uplink-connection-fields').style.display = 'none';
    
    if (!intentType) {
        submitBtn.disabled = true;
        submitHint.textContent = 'Select an intent type to enable';
        submitHint.style.display = 'inline';
        return;
    }
    
    // Show appropriate fields based on intent type
    if (intentType.startsWith('device-') && !intentType.includes('config')) {
        // device-sf, device-mf, device-fx, device-df
        document.getElementById('device-intent-fields').style.display = 'block';
        submitBtn.disabled = false;
        submitHint.style.display = 'none';
    } else if (intentType.includes('device-config')) {
        // device-config-xx
        document.getElementById('device-config-fields').style.display = 'block';
        submitBtn.disabled = false;
        submitHint.style.display = 'none';
    } else if (intentType === 'uplink-connection') {
        document.getElementById('uplink-connection-fields').style.display = 'block';
        submitBtn.disabled = false;
        submitHint.style.display = 'none';
    }
}

/**
 * Add a new uplink port row to the form
 */
function addUplinkPortRow() {
    const container = document.getElementById('uplink-ports-container');
    const rowCount = container.querySelectorAll('.uplink-port-row').length;
    
    const newRow = document.createElement('div');
    newRow.className = 'uplink-port-row';
    newRow.setAttribute('data-port-index', rowCount);
    newRow.style.cssText = 'display: flex; gap: 10px; align-items: flex-end; margin-bottom: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 6px;';
    
    newRow.innerHTML = `
        <div class="form-group" style="flex: 1; margin-bottom: 0;">
            <label style="font-size: 12px;">Port Name *</label>
            <input type="text" class="uplink-port-name" placeholder="e.g., 1/1/c1/1">
        </div>
        <div class="form-group" style="flex: 1; margin-bottom: 0;">
            <label style="font-size: 12px;">L1 Profile (Speed) *</label>
            <select class="uplink-l1-profile">
                <option value="">Select L1 Profile...</option>
                <option value="25GE">25GE</option>
                <option value="10GE">10GE</option>
                <option value="1GE">1GE</option>
                <option value="100GE">100GE</option>
                <option value="40GE">40GE</option>
            </select>
        </div>
        <button type="button" class="btn btn-danger btn-sm" onclick="removeUplinkPortRow(this)" style="height: 38px;">
            <i class="fas fa-trash"></i>
        </button>
    `;
    
    container.appendChild(newRow);
}

/**
 * Remove an uplink port row from the form
 */
function removeUplinkPortRow(button) {
    const container = document.getElementById('uplink-ports-container');
    const rows = container.querySelectorAll('.uplink-port-row');
    
    // Don't remove if it's the last row
    if (rows.length <= 1) {
        showToast('At least one uplink port is required', 'warning');
        return;
    }
    
    button.closest('.uplink-port-row').remove();
}

/**
 * Get all uplink ports from the form
 */
function getUplinkPorts() {
    const container = document.getElementById('uplink-ports-container');
    const rows = container.querySelectorAll('.uplink-port-row');
    const ports = [];
    
    rows.forEach((row) => {
        const portName = row.querySelector('.uplink-port-name').value.trim();
        const l1Profile = row.querySelector('.uplink-l1-profile').value;
        
        if (portName && l1Profile) {
            ports.push({
                port_name: portName,
                l1_profile: l1Profile
            });
        }
    });
    
    return ports;
}

/**
 * Combined intent creation: Navigate to intent type, then create the intent
 */
async function createIntentFull() {
    const altiplanoUrl = document.getElementById('intent-create-alt-url').value;
    const username = document.getElementById('intent-create-username').value;
    const password = document.getElementById('intent-create-password').value;
    const intentType = document.getElementById('intent-type-select').value;
    const targetRelease = document.getElementById('intent-target-release').value;
    const headless = document.getElementById('intent-headless').checked;
    const deviceType = document.getElementById('intent-device-type').value;
    const shelfType = document.getElementById('intent-shelf-type').value;
    
    // Validate common fields
    if (!altiplanoUrl || !username || !password || !intentType || !targetRelease) {
        showToast('Please fill in all required fields', 'error');
        return;
    }
    
    // For device-xx intents (not config), validate device-specific fields
    let deviceName, ipAddress, version, ihubVersion, fallbackOam;
    if (intentType.startsWith('device-') && !intentType.includes('config')) {
        deviceName = document.getElementById('device-intent-name').value;
        ipAddress = document.getElementById('device-intent-ip').value;
        version = document.getElementById('device-intent-version').value;
        ihubVersion = document.getElementById('device-intent-ihub-version').value;
        fallbackOam = document.getElementById('device-intent-fallback-oam').value;
        
        if (!deviceName || !ipAddress || !version || !ihubVersion) {
            showToast('Please fill in all required device intent fields', 'error');
            return;
        }
        if (!deviceType || !shelfType) {
            showToast('Please select Device Type and Shelf Type', 'error');
            return;
        }
    }
    
    // For device-config-xx intents, validate config-specific fields
    let configDeviceName, ntpProfile;
    if (intentType.includes('config')) {
        configDeviceName = document.getElementById('device-config-device-name').value;
        ntpProfile = document.getElementById('device-config-ntp-profile').value;
        
        if (!configDeviceName || !ntpProfile) {
            showToast('Please fill in Device Name and NTP Server Profile', 'error');
            return;
        }
    }
    
    // For uplink-connection intents, validate uplink-specific fields
    let uplinkDeviceName, connectorProfile, uplinkPorts;
    if (intentType === 'uplink-connection') {
        uplinkDeviceName = document.getElementById('uplink-device-name').value;
        connectorProfile = document.getElementById('uplink-connector-profile').value;
        uplinkPorts = getUplinkPorts();
        
        if (!uplinkDeviceName) {
            showToast('Please fill in Device Name', 'error');
            return;
        }
        if (uplinkPorts.length === 0) {
            showToast('Please add at least one uplink port with Port Name and L1 Profile', 'error');
            return;
        }
    }
    
    // Show progress panel
    const progressPanel = document.getElementById('intent-progress-panel');
    const progressBar = document.getElementById('intent-progress-bar');
    const progressText = document.getElementById('intent-progress-text');
    const progressTitle = document.getElementById('intent-progress-title');
    const resultBox = document.getElementById('intent-result');
    const resultsTable = document.getElementById('intent-results-table');
    const detailsSection = document.getElementById('intent-details-section');
    
    progressPanel.classList.remove('hidden');
    resultBox.style.display = 'none';
    if (resultsTable) resultsTable.style.display = 'none';  // Hide previous results table
    if (detailsSection) detailsSection.style.display = 'none';  // Hide previous details
    progressBar.style.width = '10%';
    progressTitle.textContent = 'Step 1: Navigating to Intent Type...';
    progressText.textContent = `Navigating to ${intentType} (release ${targetRelease})...`;
    
    try {
        // Step 1: Navigate to intent type
        const navResponse = await fetch(`${API_BASE}/altiplano/navigate-intent`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                altiplano_url: altiplanoUrl,
                username: username,
                password: password,
                intent_type: intentType,
                target_release: targetRelease,
                headless: headless,
                async: true
            })
        });
        
        const navData = await navResponse.json();
        
        if (navData.async && navData.job_id) {
            progressText.textContent = `Job ${navData.job_id}: Navigating...`;
            
            // Poll for navigation completion
            const navResult = await pollJobStatus(navData.job_id);
            
            if (!navResult.success) {
                throw new Error(navResult.message || 'Failed to navigate to intent type');
            }
            
            progressBar.style.width = '50%';
            progressText.textContent = 'Navigation successful!';
        } else if (!navData.success) {
            throw new Error(navData.error || navData.message || 'Failed to navigate');
        }
        
        // For device-xx intents (not config), proceed to create the device intent
        if (intentType.startsWith('device-') && !intentType.includes('config')) {
            progressTitle.textContent = 'Step 2: Creating Device Intent...';
            progressText.textContent = `Creating device intent: ${deviceName}...`;
            progressBar.style.width = '55%';
            
            // Step 2: Create the device intent
            const createResponse = await fetch(`${API_BASE}/altiplano/create-device-intent`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    device_name: deviceName,
                    device_type: deviceType,
                    shelf_type: shelfType,
                    version: version,
                    ihub_version: ihubVersion,
                    ip_address: ipAddress,
                    fallback_oam_profile: fallbackOam || null,
                    async: true
                })
            });
            
            const createData = await createResponse.json();
            let createResult = null;
            
            if (createData.async && createData.job_id) {
                progressText.textContent = `Job ${createData.job_id}: Creating intent...`;
                
                // Poll for creation completion
                createResult = await pollJobStatus(createData.job_id);
                
                // Always display results table, even on failure
                displayIntentStepsTable(createResult);
                displayIntentDetails(createResult);
                
                if (!createResult.success) {
                    throw new Error(createResult.message || 'Failed to create device intent');
                }
            } else if (!createData.success) {
                throw new Error(createData.error || createData.message || 'Failed to create intent');
            }
            
            // Success!
            progressBar.style.width = '100%';
            progressPanel.classList.add('hidden');
            
            // Build summary info from result
            const summary = createResult?.details?.summary || {};
            const completedSteps = summary.completed_steps || 0;
            const totalSteps = summary.total_steps || 0;
            
            resultBox.style.display = 'block';
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Intent Created Successfully!</h4>
                    <p>Device: <strong>${deviceName}</strong></p>
                    <p>Type: ${deviceType} (${shelfType})</p>
                    <p>IP: ${ipAddress}</p>
                    <p>Version: ${version}, iHub: ${ihubVersion}</p>
                    <p style="margin-top: 10px; color: var(--text-muted);">
                        Intent type: <strong>${intentType}</strong> | Release: <strong>${targetRelease}</strong>
                    </p>
                    <p style="margin-top: 5px; color: var(--success);">
                        <i class="fas fa-tasks"></i> ${completedSteps}/${totalSteps} steps completed successfully
                    </p>
                </div>
            `;
            showToast(`Successfully created device intent: ${deviceName}`, 'success');
        } else if (intentType.includes('config')) {
            // For device-config-xx intents
            progressTitle.textContent = 'Step 2: Creating Device Config Intent...';
            progressText.textContent = `Creating device config intent for: ${configDeviceName}...`;
            progressBar.style.width = '55%';
            
            // Step 2: Create the device config intent
            const createResponse = await fetch(`${API_BASE}/altiplano/create-device-config-intent`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    device_name: configDeviceName,
                    ntp_profile: ntpProfile,
                    async: true
                })
            });
            
            const createData = await createResponse.json();
            let createResult = null;
            
            if (createData.async && createData.job_id) {
                progressText.textContent = `Job ${createData.job_id}: Creating config intent...`;
                
                // Poll for creation completion
                createResult = await pollJobStatus(createData.job_id);
                
                // Always display results table, even on failure
                displayIntentStepsTable(createResult);
                displayIntentDetails(createResult);
                
                if (!createResult.success) {
                    throw new Error(createResult.message || 'Failed to create device config intent');
                }
            } else if (!createData.success) {
                throw new Error(createData.error || createData.message || 'Failed to create config intent');
            }
            
            // Success!
            progressBar.style.width = '100%';
            progressPanel.classList.add('hidden');
            
            // Build summary info from result
            const summary = createResult?.details?.summary || {};
            const completedSteps = summary.completed_steps || 0;
            const totalSteps = summary.total_steps || 0;
            
            resultBox.style.display = 'block';
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Device Config Intent Created Successfully!</h4>
                    <p>Device: <strong>${configDeviceName}</strong></p>
                    <p>NTP Profile: <strong>${ntpProfile}</strong></p>
                    <p style="margin-top: 10px; color: var(--text-muted);">
                        Intent type: <strong>${intentType}</strong> | Release: <strong>${targetRelease}</strong>
                    </p>
                    <p style="margin-top: 5px; color: var(--success);">
                        <i class="fas fa-tasks"></i> ${completedSteps}/${totalSteps} steps completed successfully
                    </p>
                </div>
            `;
            showToast(`Successfully created device config intent for: ${configDeviceName}`, 'success');
        } else if (intentType === 'uplink-connection') {
            // For uplink-connection intents
            progressTitle.textContent = 'Step 2: Creating Uplink Connection Intent...';
            progressText.textContent = `Creating uplink connection for: ${uplinkDeviceName}...`;
            progressBar.style.width = '55%';
            
            // Step 2: Create the uplink connection intent
            const createResponse = await fetch(`${API_BASE}/altiplano/create-uplink-connection-intent`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    device_name: uplinkDeviceName,
                    connector_profile: connectorProfile || null,
                    uplink_ports: uplinkPorts,
                    async: true
                })
            });
            
            const createData = await createResponse.json();
            let createResult = null;
            
            if (createData.async && createData.job_id) {
                progressText.textContent = `Job ${createData.job_id}: Creating uplink connection...`;
                
                // Poll for creation completion
                createResult = await pollJobStatus(createData.job_id);
                
                // Always display results table, even on failure
                displayIntentStepsTable(createResult);
                displayIntentDetails(createResult);
                
                if (!createResult.success) {
                    throw new Error(createResult.message || 'Failed to create uplink connection intent');
                }
            } else if (!createData.success) {
                throw new Error(createData.error || createData.message || 'Failed to create uplink connection intent');
            }
            
            // Success!
            progressBar.style.width = '100%';
            progressPanel.classList.add('hidden');
            
            // Build summary info from result
            const summary = createResult?.details?.summary || {};
            const completedSteps = summary.completed_steps || 0;
            const totalSteps = summary.total_steps || 0;
            
            resultBox.style.display = 'block';
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Uplink Connection Intent Created Successfully!</h4>
                    <p>Device: <strong>${uplinkDeviceName}</strong></p>
                    ${connectorProfile ? `<p>Connector Profile: <strong>${connectorProfile}</strong></p>` : ''}
                    <p>Uplink Ports: <strong>${uplinkPorts.length}</strong> port(s) configured</p>
                    <p style="margin-top: 10px; color: var(--text-muted);">
                        Intent type: <strong>${intentType}</strong> | Release: <strong>${targetRelease}</strong>
                    </p>
                    <p style="margin-top: 5px; color: var(--success);">
                        <i class="fas fa-tasks"></i> ${completedSteps}/${totalSteps} steps completed successfully
                    </p>
                </div>
            `;
            showToast(`Successfully created uplink connection for: ${uplinkDeviceName}`, 'success');
        } else {
            // For other intent types, just show navigation success (placeholder)
            progressBar.style.width = '100%';
            progressPanel.classList.add('hidden');
            
            resultBox.style.display = 'block';
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Navigation Successful!</h4>
                    <p>Navigated to intent type: <strong>${intentType}</strong></p>
                    <p>Release: <strong>${targetRelease}</strong></p>
                    <p style="margin-top: 10px; color: var(--warning-color);">
                        <i class="fas fa-info-circle"></i> Intent creation for this type is coming soon.
                    </p>
                </div>
            `;
            showToast(`Navigated to ${intentType}`, 'success');
        }
        
    } catch (error) {
        console.error('Intent creation error:', error);
        progressPanel.classList.add('hidden');
        
        resultBox.style.display = 'block';
        resultBox.innerHTML = `
            <div class="error-message">
                <i class="fas fa-exclamation-circle"></i>
                <h4>Error</h4>
                <p>${error.message}</p>
            </div>
        `;
        showToast('Error: ' + error.message, 'error');
    }
}

/**
 * Display intent creation steps in a table
 */
function displayIntentStepsTable(result) {
    const tableContainer = document.getElementById('intent-results-table');
    const tbody = document.getElementById('intent-steps-tbody');
    
    if (!tableContainer || !tbody) return;
    
    // Clear previous content
    tbody.innerHTML = '';
    
    // Get steps from progress data
    const progress = result.progress;
    if (!progress || !progress.steps || progress.steps.length === 0) {
        tableContainer.style.display = 'none';
        return;
    }
    
    // Build table rows
    progress.steps.forEach((step, idx) => {
        const row = document.createElement('tr');
        const statusIcon = step.status === 'completed' 
            ? '<i class="fas fa-check-circle" style="color: var(--success);"></i>' 
            : step.status === 'failed' 
                ? '<i class="fas fa-times-circle" style="color: var(--danger);"></i>'
                : '<i class="fas fa-spinner fa-spin" style="color: var(--warning-color);"></i>';
        
        const statusText = step.status === 'completed' ? 'Success' : step.status === 'failed' ? 'Failed' : 'In Progress';
        const message = step.message || step.error || '-';
        
        row.innerHTML = `
            <td style="padding: 10px; border-bottom: 1px solid var(--border);">${idx + 1}</td>
            <td style="padding: 10px; border-bottom: 1px solid var(--border);">${step.name}</td>
            <td style="padding: 10px; text-align: center; border-bottom: 1px solid var(--border);">${statusIcon} ${statusText}</td>
            <td style="padding: 10px; border-bottom: 1px solid var(--border); color: ${step.status === 'failed' ? 'var(--danger)' : 'var(--text-muted)'};">${message}</td>
        `;
        tbody.appendChild(row);
    });
    
    // Update header with summary
    const completedCount = progress.steps.filter(s => s.status === 'completed').length;
    const failedCount = progress.steps.filter(s => s.status === 'failed').length;
    const totalCount = progress.steps.length;
    
    const headerH4 = tableContainer.querySelector('h4');
    if (headerH4) {
        const summaryColor = failedCount > 0 ? 'var(--danger)' : 'var(--success)';
        headerH4.innerHTML = `
            <i class="fas fa-list-check"></i> Intent Creation Steps 
            <span style="margin-left: 10px; font-size: 14px; color: ${summaryColor};">
                (${completedCount}/${totalCount} completed${failedCount > 0 ? `, ${failedCount} failed` : ''})
            </span>
        `;
    }
    
    tableContainer.style.display = 'block';
}

/**
 * Display intent creation details in collapsible JSON format
 */
function displayIntentDetails(result) {
    const detailsSection = document.getElementById('intent-details-section');
    const detailsJson = document.getElementById('intent-details-json');
    
    if (!detailsSection || !detailsJson || !result.details) return;
    
    // Format the details for display
    const displayDetails = {
        summary: result.details.summary || {},
        fields_completed: result.details.fields_completed || [],
        fields_failed: result.details.fields_failed || [],
        operation: result.operation,
        success: result.success,
        message: result.message
    };
    
    detailsJson.textContent = JSON.stringify(displayDetails, null, 2);
    detailsSection.style.display = 'block';
}

/**
 * Toggle intent details visibility
 */
function toggleIntentDetails() {
    const content = document.getElementById('intent-details-content');
    const icon = document.getElementById('intent-details-toggle-icon');
    
    if (!content || !icon) return;
    
    if (content.style.display === 'none') {
        content.style.display = 'block';
        icon.className = 'fas fa-chevron-up';
    } else {
        content.style.display = 'none';
        icon.className = 'fas fa-chevron-down';
    }
}

/**
 * Navigate to the selected intent type in Altiplano (legacy function)
 * Now calls the combined createIntentFull function
 */
async function navigateToIntentType() {
    // This is now handled by createIntentFull(), but keep for backward compatibility
    // For navigation-only use case, we can still call the API directly
    const altiplanoUrl = document.getElementById('intent-create-alt-url').value;
    const username = document.getElementById('intent-create-username').value;
    const password = document.getElementById('intent-create-password').value;
    const intentType = document.getElementById('intent-type-select').value;
    const targetRelease = document.getElementById('intent-target-release').value;
    const headless = document.getElementById('intent-headless').checked;
    
    if (!altiplanoUrl || !username || !password || !intentType || !targetRelease) {
        showToast('Please fill in all required fields', 'error');
        return;
    }
    
    const resultBox = document.getElementById('intent-result');
    resultBox.style.display = 'block';
    resultBox.innerHTML = `
        <div class="loading">
            <div class="spinner"></div>
            <p>Navigating to intent type <strong>${intentType}</strong> (release ${targetRelease})...</p>
        </div>
    `;
    
    try {
        const response = await fetch(`${API_BASE}/altiplano/navigate-intent`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                altiplano_url: altiplanoUrl,
                username: username,
                password: password,
                intent_type: intentType,
                target_release: targetRelease,
                headless: headless,
                async: true
            })
        });
        
        const data = await response.json();
        
        if (data.async && data.job_id) {
            // Poll for job completion
            resultBox.innerHTML = `
                <div class="loading">
                    <div class="spinner"></div>
                    <p>Job started: ${data.job_id}</p>
                    <p>Navigating to intent <strong>${intentType}</strong>...</p>
                </div>
            `;
            
            const result = await pollJobStatus(data.job_id);
            
            if (result.success) {
                resultBox.innerHTML = `
                    <div class="success-message">
                        <i class="fas fa-check-circle"></i>
                        <h4>Navigation Successful!</h4>
                        <p>Navigated to intent type: <strong>${intentType}</strong></p>
                        <p>Release: <strong>${targetRelease}</strong></p>
                        ${result.clicked_intent ? `<p>Clicked: <code>${result.clicked_intent.id}</code></p>` : ''}
                        <p style="margin-top: 10px; color: var(--text-muted);">You can now create a device intent entry using the form below.</p>
                    </div>
                `;
                showToast(`Successfully navigated to ${intentType}`, 'success');
                
                // Show the device intent creation form if this is a device-xx intent
                if (intentType.startsWith('device-') && !intentType.includes('config')) {
                    showDeviceIntentForm();
                }
            } else {
                resultBox.innerHTML = `
                    <div class="error-message">
                        <i class="fas fa-exclamation-circle"></i>
                        <h4>Navigation Failed</h4>
                        <p>${result.message || 'Could not find the intent type'}</p>
                    </div>
                `;
                showToast('Failed to navigate to intent type', 'error');
            }
        } else if (data.success) {
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Navigation Successful!</h4>
                    <p>${data.message}</p>
                </div>
            `;
            showToast(`Successfully navigated to ${intentType}`, 'success');
            
            // Show the device intent creation form if this is a device-xx intent
            if (intentType.startsWith('device-') && !intentType.includes('config')) {
                showDeviceIntentForm();
            }
        } else {
            throw new Error(data.error || data.message || 'Unknown error');
        }
        
    } catch (error) {
        console.error('Navigate to intent error:', error);
        resultBox.innerHTML = `
            <div class="error-message">
                <i class="fas fa-exclamation-circle"></i>
                <h4>Error</h4>
                <p>${error.message}</p>
            </div>
        `;
        showToast('Error: ' + error.message, 'error');
    }
}

/**
 * Show the device intent creation form after successful navigation
 */
function showDeviceIntentForm() {
    const formSection = document.getElementById('device-intent-form-section');
    if (formSection) {
        formSection.style.display = 'block';
        formSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
        
        // Pre-fill version based on target release selected
        const targetRelease = document.getElementById('intent-target-release').value;
        if (targetRelease) {
            // Convert 2606 -> 26.6, 2603 -> 26.3, etc.
            const year = targetRelease.substring(0, 2);
            const month = targetRelease.substring(2);
            const version = `${year}.${parseInt(month)}`;
            
            const versionSelect = document.getElementById('device-intent-version');
            const ihubVersionSelect = document.getElementById('device-intent-ihub-version');
            
            if (versionSelect) {
                // Try to select matching version
                for (let opt of versionSelect.options) {
                    if (opt.value === version) {
                        versionSelect.value = version;
                        break;
                    }
                }
            }
            if (ihubVersionSelect) {
                for (let opt of ihubVersionSelect.options) {
                    if (opt.value === version) {
                        ihubVersionSelect.value = version;
                        break;
                    }
                }
            }
        }
    }
}

/**
 * Create a device intent entry
 */
async function createDeviceIntent() {
    const deviceName = document.getElementById('device-intent-name').value;
    const ipAddress = document.getElementById('device-intent-ip').value;
    const version = document.getElementById('device-intent-version').value;
    const ihubVersion = document.getElementById('device-intent-ihub-version').value;
    const fallbackOam = document.getElementById('device-intent-fallback-oam').value;
    
    // Get device type and shelf type from the navigation form
    const deviceType = document.getElementById('intent-device-type').value;
    const shelfType = document.getElementById('intent-shelf-type').value;
    
    if (!deviceName || !ipAddress || !version || !ihubVersion) {
        showToast('Please fill in all required fields', 'error');
        return;
    }
    
    if (!deviceType || !shelfType) {
        showToast('Device Type and Shelf Type must be selected in the navigation form above', 'error');
        return;
    }
    
    const resultBox = document.getElementById('create-device-intent-result');
    resultBox.style.display = 'block';
    resultBox.innerHTML = `
        <div class="loading">
            <div class="spinner"></div>
            <p>Creating device intent: <strong>${deviceName}</strong>...</p>
        </div>
    `;
    
    try {
        const response = await fetch(`${API_BASE}/altiplano/create-device-intent`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                device_name: deviceName,
                device_type: deviceType,
                shelf_type: shelfType,
                version: version,
                ihub_version: ihubVersion,
                ip_address: ipAddress,
                fallback_oam_profile: fallbackOam || null,
                async: true
            })
        });
        
        const data = await response.json();
        
        if (data.async && data.job_id) {
            resultBox.innerHTML = `
                <div class="loading">
                    <div class="spinner"></div>
                    <p>Job started: ${data.job_id}</p>
                    <p>Creating device intent <strong>${deviceName}</strong>...</p>
                </div>
            `;
            
            const result = await pollJobStatus(data.job_id);
            
            if (result.success) {
                resultBox.innerHTML = `
                    <div class="success-message">
                        <i class="fas fa-check-circle"></i>
                        <h4>Device Intent Created!</h4>
                        <p>Successfully created device intent: <strong>${deviceName}</strong></p>
                        <p>Device Type: ${deviceType}, Shelf: ${shelfType}</p>
                        <p>IP: ${ipAddress}</p>
                    </div>
                `;
                showToast(`Successfully created device intent: ${deviceName}`, 'success');
            } else {
                resultBox.innerHTML = `
                    <div class="error-message">
                        <i class="fas fa-exclamation-circle"></i>
                        <h4>Creation Failed</h4>
                        <p>${result.message || 'Failed to create device intent'}</p>
                    </div>
                `;
                showToast('Failed to create device intent', 'error');
            }
        } else if (data.success) {
            resultBox.innerHTML = `
                <div class="success-message">
                    <i class="fas fa-check-circle"></i>
                    <h4>Device Intent Created!</h4>
                    <p>${data.message}</p>
                </div>
            `;
            showToast(`Successfully created device intent: ${deviceName}`, 'success');
        } else {
            throw new Error(data.error || data.message || 'Unknown error');
        }
        
    } catch (error) {
        console.error('Create device intent error:', error);
        resultBox.innerHTML = `
            <div class="error-message">
                <i class="fas fa-exclamation-circle"></i>
                <h4>Error</h4>
                <p>${error.message}</p>
            </div>
        `;
        showToast('Error: ' + error.message, 'error');
    }
}

// ========================================
// Profile Creation Functions
// ========================================

async function createIntentProfile() {
    const deviceType = document.getElementById('profile-device-type').value;
    const shelfType = document.getElementById('profile-shelf-type').value;
    
    if (!deviceType || !shelfType) {
        showToast('Please select device type and shelf type', 'error');
        return;
    }
    
    // Check which profiles are enabled
    const createNtpProfile = document.getElementById('create-ntp-profile').checked;
    const createConnectorProfile = document.getElementById('create-connector-profile').checked;
    const createOamProfile = document.getElementById('create-oam-profile').checked;
    
    if (!createNtpProfile && !createConnectorProfile && !createOamProfile) {
        showToast('Please enable at least one profile to create', 'error');
        return;
    }
    
    // Validate NTP if enabled
    if (createNtpProfile) {
        const ntpAddress = document.getElementById('ntp-server-address').value;
        if (!ntpAddress) {
            showToast('NTP Server Address is required', 'error');
            return;
        }
    }
    
    // Validate OAM if enabled  
    if (createOamProfile) {
        const oamUsername = document.getElementById('oam-username').value;
        const oamPassword = document.getElementById('oam-password').value;
        if (!oamUsername || !oamPassword) {
            showToast('OAM Username and Password are required', 'error');
            return;
        }
    }
    
    // Build profile config based on enabled profiles
    const profileConfig = {
        create_ntp: createNtpProfile,
        create_connector: createConnectorProfile,
        create_oam: createOamProfile
    };
    
    // NTP Server Profile config
    if (createNtpProfile) {
        profileConfig.ntp_server = {
            ntp_server_address: document.getElementById('ntp-server-address').value,
            port: parseInt(document.getElementById('ntp-server-port').value) || 123
        };
    }
    
    // Connector Port Profile config
    if (createConnectorProfile) {
        // Gather port configurations from the dynamic rows
        const portConfigs = [];
        const portConfigRows = document.querySelectorAll('#qsfp-port-configs .port-config-row');
        let validationError = null;
        
        portConfigRows.forEach((row, index) => {
            const portSelect = row.querySelector('.qsfp-port-select');
            const breakoutSelect = row.querySelector('.qsfp-breakout-select');
            const rsfecSelect = row.querySelector('.qsfp-rsfec-select');
            const tcaSelect = row.querySelector('.qsfp-tca-select');
            
            const portValue = portSelect ? portSelect.value : '';
            const breakoutValue = breakoutSelect ? breakoutSelect.value : '';
            
            // Skip rows where neither port nor breakout is selected (empty rows)
            if (!portValue && !breakoutValue) {
                return;
            }
            
            // Validate: if any field is filled, both Port and Breakout are required
            if (!portValue) {
                validationError = `Row ${index + 1}: Port is required`;
                return;
            }
            if (!breakoutValue) {
                validationError = `Row ${index + 1}: Breakout Mode is required for port ${portValue}`;
                return;
            }
            
            portConfigs.push({
                port: portValue,
                breakout_mode: breakoutValue,
                rs_fec_mode: rsfecSelect ? rsfecSelect.value : null,
                tca_monitoring: tcaSelect ? tcaSelect.value : null
            });
        });
        
        if (validationError) {
            showToast(validationError, 'error');
            return;
        }
        
        if (portConfigs.length === 0) {
            showToast('Please configure at least one QSFP port', 'error');
            return;
        }
        
        const connectorProfileType = DEVICE_CONNECTOR_PROFILE_TYPE[deviceType] || '';
        
        profileConfig.connector_port = {
            profile_type: connectorProfileType,
            port_configs: portConfigs
        };
    }
    
    // OAM Connectivity Profile config
    if (createOamProfile) {
        profileConfig.oam_connectivity = {
            name: document.getElementById('oam-profile-name').value || 'nokia-fallback',
            oam_username: document.getElementById('oam-username').value,
            oam_password: document.getElementById('oam-password').value
        };
    }
    
    const data = {
        altiplano_url: document.getElementById('intent-alt-url').value,
        username: document.getElementById('intent-username').value,
        password: document.getElementById('intent-password').value,
        device_type: deviceType,
        shelf_type: shelfType,
        profile_config: profileConfig,
        headless: document.getElementById('profile-headless').checked
    };
    
    // Build loading message
    const enabledProfiles = [];
    if (createNtpProfile) enabledProfiles.push('NTP');
    if (createConnectorProfile) enabledProfiles.push('Connector Port');
    if (createOamProfile) enabledProfiles.push('OAM');
    
    showLoading(`Creating ${enabledProfiles.join(', ')} profile(s)...`);
    
    try {
        const result = await apiCall('/altiplano/create-profiles', 'POST', data);
        
        showResults('altiplano-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to create profiles', 'error');
    }
}

/**
 * Update profile shelf type dropdown based on selected device type
 */
// Device type to QSFP ports mapping
const DEVICE_QSFP_PORTS = {
    'DFMB-C': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-a:qsfp:3', 'nt-a:qsfp:4'],
    'LANT-A': ['ntio-1:qsfp:1', 'ntio-1:qsfp:2', 'ntio-2:qsfp:1', 'ntio-2:qsfp:2'],
    'LBNT-A': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-b:qsfp:1', 'nt-b:qsfp:2', 
               'ntio-1:qsfp:1', 'ntio-1:qsfp:2', 'ntio-1:qsfp:3', 'ntio-1:qsfp:4',
               'ntio-2:qsfp:1', 'ntio-2:qsfp:2', 'ntio-2:qsfp:3', 'ntio-2:qsfp:4'],
    'LMNT-B': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-b:qsfp:1', 'nt-b:qsfp:2'],
    'LMNT-D': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-b:qsfp:1', 'nt-b:qsfp:2'],
    'SFMB-A': ['nt-a:qsfp:1', 'nt-a:qsfp:2'],
    'SFMB-B': ['nt-a:qsfp:1', 'nt-a:qsfp:2'],
    // FX family - FANT-F and FANT-G have no QSFP ports
    'FANT-F': [],
    'FANT-G': [],
    'FANT-H': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-b:qsfp:1', 'nt-b:qsfp:2'],
    'FANT-M': ['nt-a:qsfp:1', 'nt-a:qsfp:2', 'nt-b:qsfp:1', 'nt-b:qsfp:2',
               'ntio-1:qsfp:1', 'ntio-1:qsfp:2', 'ntio-1:qsfp:3', 'ntio-1:qsfp:4',
               'ntio-1:qsfp:5', 'ntio-1:qsfp:6', 'ntio-1:qsfp:7', 'ntio-1:qsfp:8']
};

// Device type to Connector Port Profile type mapping
const DEVICE_CONNECTOR_PROFILE_TYPE = {
    'DFMB-C': 'LS-DF-DFMB-C',
    'SFMB-A': 'LS-SF',
    'SFMB-B': 'LS-SF',
    'LANT-A': 'LS-MF-LANT-A',
    'LBNT-A': 'LS-MF-LBNT-A',
    'LMNT-B': 'LS-MF-LMNT-B_D',
    'LMNT-D': 'LS-MF-LMNT-B_D',
    'FANT-F': 'LS-FX',
    'FANT-G': 'LS-FX',
    'FANT-H': 'LS-FX',
    'FANT-M': 'LS-FX'
};

/**
 * Update QSFP ports configuration area based on selected device type
 */
function updateQsfpPortsList(deviceType) {
    const portsConfigDiv = document.getElementById('qsfp-port-configs');
    const addPortBtn = document.getElementById('add-qsfp-port-btn');
    
    if (!portsConfigDiv) return;
    
    portsConfigDiv.innerHTML = '';
    
    const ports = DEVICE_QSFP_PORTS[deviceType] || [];
    
    if (ports.length === 0) {
        portsConfigDiv.innerHTML = '<p style="color: var(--text-muted); font-style: italic;">No QSFP ports for this device type</p>';
        if (addPortBtn) addPortBtn.style.display = 'none';
        return;
    }
    
    // Show the add button
    if (addPortBtn) addPortBtn.style.display = 'inline-flex';
    
    // Add an initial port configuration row
    addQsfpPortConfig();
}

/**
 * Get list of currently selected ports in all config rows
 */
function getSelectedQsfpPorts() {
    const selectedPorts = [];
    const portSelects = document.querySelectorAll('#qsfp-port-configs .qsfp-port-select');
    portSelects.forEach(select => {
        if (select.value) {
            selectedPorts.push(select.value);
        }
    });
    return selectedPorts;
}

/**
 * Refresh all port dropdowns to exclude already-selected ports
 */
function refreshQsfpPortDropdowns() {
    const deviceType = document.getElementById('profile-device-type').value;
    const allPorts = DEVICE_QSFP_PORTS[deviceType] || [];
    const portSelects = document.querySelectorAll('#qsfp-port-configs .qsfp-port-select');
    
    // Get all currently selected values
    const selectedValues = [];
    portSelects.forEach(select => {
        if (select.value) selectedValues.push(select.value);
    });
    
    // Update each dropdown
    portSelects.forEach(select => {
        const currentValue = select.value;
        select.innerHTML = '<option value="">Select port...</option>';
        
        allPorts.forEach(port => {
            // Include port if: it's the current selection OR it's not selected elsewhere
            if (port === currentValue || !selectedValues.includes(port)) {
                const option = document.createElement('option');
                option.value = port;
                option.textContent = port;
                if (port === currentValue) option.selected = true;
                select.appendChild(option);
            }
        });
    });
}

/**
 * Add a new QSFP port configuration row
 */
function addQsfpPortConfig() {
    const portsConfigDiv = document.getElementById('qsfp-port-configs');
    const deviceType = document.getElementById('profile-device-type').value;
    const allPorts = DEVICE_QSFP_PORTS[deviceType] || [];
    
    if (allPorts.length === 0) return;
    
    // Get currently selected ports to exclude them
    const selectedPorts = getSelectedQsfpPorts();
    const availablePorts = allPorts.filter(port => !selectedPorts.includes(port));
    
    if (availablePorts.length === 0) {
        showToast('All ports have been configured', 'warning');
        return;
    }
    
    // Generate unique ID for this config row
    const configId = Date.now();
    
    const configRow = document.createElement('div');
    configRow.className = 'port-config-row';
    configRow.id = `port-config-${configId}`;
    configRow.style.cssText = 'display: flex; gap: 10px; align-items: center; margin-bottom: 10px; padding: 10px; background: var(--bg-secondary); border-radius: 6px; flex-wrap: wrap;';
    
    // Port dropdown - only show available ports
    let portOptionsHtml = '<option value="">Select port...</option>';
    availablePorts.forEach(port => {
        portOptionsHtml += `<option value="${port}">${port}</option>`;
    });
    
    configRow.innerHTML = `
        <div style="flex: 1; min-width: 140px;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">Port <span style="color: var(--error);">*</span></label>
            <select class="qsfp-port-select" style="width: 100%;" onchange="refreshQsfpPortDropdowns()" required>
                ${portOptionsHtml}
            </select>
        </div>
        <div style="flex: 1; min-width: 120px;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">Breakout Mode <span style="color: var(--error);">*</span></label>
            <select class="qsfp-breakout-select" style="width: 100%;" required>
                <option value="">Select...</option>
                <option value="none">None</option>
                <option value="c4-10g">c4-10g</option>
                <option value="c4-25g">c4-25g</option>
                <option value="c1-40g">c1-40g</option>
                <option value="c1-100g">c1-100g</option>
            </select>
        </div>
        <div style="flex: 1; min-width: 120px;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">RS FEC Mode</label>
            <select class="qsfp-rsfec-select" style="width: 100%;">
                <option value=""></option>
                <option value="cl91-514-528">cl91-514-528</option>
                <option value="cl108">cl108</option>
            </select>
        </div>
        <div style="flex: 1; min-width: 100px;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">TCA Monitoring</label>
            <select class="qsfp-tca-select" style="width: 100%;">
                <option value=""></option>
                <option value="Yes">Yes</option>
                <option value="No">No</option>
            </select>
        </div>
        <button type="button" class="btn btn-icon" style="margin-top: 18px; padding: 6px 10px; color: var(--error);" onclick="removeQsfpPortConfig('${configId}')" title="Remove">
            <i class="fas fa-times"></i>
        </button>
    `;
    
    portsConfigDiv.appendChild(configRow);
}

/**
 * Remove a QSFP port configuration row
 */
function removeQsfpPortConfig(configId) {
    const configRow = document.getElementById(`port-config-${configId}`);
    if (configRow) {
        configRow.remove();
        // Refresh dropdowns to make the removed port available again
        refreshQsfpPortDropdowns();
    }
}

function updateProfileShelfOptions() {
    const deviceType = document.getElementById('profile-device-type').value;
    const shelfSelect = document.getElementById('profile-shelf-type');
    
    // Clear current options
    shelfSelect.innerHTML = '<option value="">Select shelf type...</option>';
    
    if (deviceType && DEVICE_SHELF_MAPPING[deviceType]) {
        DEVICE_SHELF_MAPPING[deviceType].forEach(shelf => {
            const option = document.createElement('option');
            option.value = shelf;
            option.textContent = shelf;
            shelfSelect.appendChild(option);
        });
        
        // Auto-select if only one option
        if (DEVICE_SHELF_MAPPING[deviceType].length === 1) {
            shelfSelect.value = DEVICE_SHELF_MAPPING[deviceType][0];
        }
    }
    
    // Update QSFP ports list based on device type
    updateQsfpPortsList(deviceType);
}

async function performSoftwareUpgrade() {
    const data = {
        altiplano_url: document.getElementById('upgrade-alt-url').value,
        username: document.getElementById('upgrade-username').value,
        password: document.getElementById('upgrade-password').value,
        device_id: document.getElementById('upgrade-device-id').value,
        target_version: document.getElementById('upgrade-version').value,
        upgrade_options: {
            backup_config: document.getElementById('backup-config').checked,
            reboot_after: document.getElementById('reboot-after').checked
        }
    };
    
    showLoading('Starting software upgrade via Altiplano...');
    
    try {
        const result = await apiCall('/altiplano/software-upgrade', 'POST', data);
        
        showResults('altiplano-results', result);
        hideLoading();
        showToast(result.message, result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to start software upgrade', 'error');
    }
}

// ============================================================================
// Artifact Download Operations (Nokia Artifactory)
// ============================================================================

// Device type to shelf type mapping
const DEVICE_SHELF_MAPPING = {
    'FANT-F': ['FX-4', 'FX-8', 'FX-16'],
    'FANT-G': ['FX-4', 'FX-8', 'FX-16'],
    'FANT-H': ['FX-4', 'FX-8', 'FX-16'],
    'FANT-M': ['FX-4', 'FX-8', 'FX-16'],
    'LANT-A': ['MF-14'],
    'LBNT-A': ['MF-8', 'MF-14'],
    'LMNT-A': ['MF-2'],
    'LMNT-B': ['MF-2'],
    'LMNT-C': ['MF-2'],
    'LMNT-D': ['MF-2'],
    'SFMB-A': ['SF-8'],
    'SFMB-B': ['SF-8'],
    'DFMB-C': ['DF-32']
};

/**
 * Update shelf type dropdown based on selected device type
 */
function updateShelfTypeOptions() {
    const deviceType = document.getElementById('ext-device-type').value;
    const shelfSelect = document.getElementById('ext-shelf-type');
    
    // Clear current options
    shelfSelect.innerHTML = '<option value="">Select shelf type...</option>';
    
    if (deviceType && DEVICE_SHELF_MAPPING[deviceType]) {
        DEVICE_SHELF_MAPPING[deviceType].forEach(shelf => {
            const option = document.createElement('option');
            option.value = shelf;
            option.textContent = shelf;
            shelfSelect.appendChild(option);
        });
        
        // Auto-select if only one option
        if (DEVICE_SHELF_MAPPING[deviceType].length === 1) {
            shelfSelect.value = DEVICE_SHELF_MAPPING[deviceType][0];
        }
    }
}

/**
 * Get artifact URLs without downloading
 */
async function getArtifactUrls() {
    const deviceType = document.getElementById('ext-device-type').value;
    const shelfType = document.getElementById('ext-shelf-type').value;
    const swVersion = document.getElementById('ext-sw-version').value;
    
    if (!deviceType || !shelfType || !swVersion) {
        showToast('Please fill in all required fields', 'warning');
        return;
    }
    
    showLoading('Getting artifact URLs...');
    
    try {
        const result = await apiCall('/artifacts/urls', 'POST', {
            device_type: deviceType,
            shelf_type: shelfType,
            sw_version: swVersion
        });
        
        hideLoading();
        
        if (result.success) {
            const urlsPanel = document.getElementById('ext-urls-panel');
            const urlsList = document.getElementById('ext-urls-list');
            
            urlsList.innerHTML = '';
            
            // Display each URL
            Object.entries(result.urls).forEach(([type, url]) => {
                const urlItem = document.createElement('div');
                urlItem.className = 'url-item';
                urlItem.innerHTML = `
                    <strong>${type}:</strong>
                    <a href="${url}" target="_blank" class="url-link">${url}</a>
                    <button class="btn btn-icon" onclick="copyToClipboard('${url}')" title="Copy URL">
                        <i class="fas fa-copy"></i>
                    </button>
                `;
                urlsList.appendChild(urlItem);
            });
            
            urlsPanel.classList.remove('hidden');
            showToast('URLs retrieved successfully', 'success');
        } else {
            showToast(result.error || 'Failed to get URLs', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to get artifact URLs', 'error');
    }
}

/**
 * Copy text to clipboard
 */
function copyToClipboard(text) {
    navigator.clipboard.writeText(text).then(() => {
        showToast('URL copied to clipboard', 'success');
    }).catch(err => {
        console.error('Failed to copy:', err);
        showToast('Failed to copy URL', 'error');
    });
}

/**
 * Download all selected artifacts (device extensions and/or blueprint)
 */
async function downloadAllArtifacts() {
    const deviceType = document.getElementById('ext-device-type').value;
    const shelfType = document.getElementById('ext-shelf-type').value;
    const swVersion = document.getElementById('ext-sw-version').value;
    const downloadShelfNe = document.getElementById('ext-shelf-ne').checked;
    const downloadIhubNe = document.getElementById('ext-ihub-ne').checked;
    const downloadBlueprint = document.getElementById('ext-blueprint').checked;
    const apVersion = document.getElementById('bp-ap-version').value || null;
    const downloadPath = document.getElementById('ext-download-path')?.value || '';
    
    if (!deviceType || !shelfType || !swVersion) {
        showToast('Please fill in all required fields', 'warning');
        return;
    }
    
    if (!downloadShelfNe && !downloadIhubNe && !downloadBlueprint) {
        showToast('Please select at least one artifact to download', 'warning');
        return;
    }
    
    const artifactTypes = [];
    if (downloadShelfNe) artifactTypes.push('shelf-ne');
    if (downloadIhubNe) artifactTypes.push('ihub-ne');
    
    const downloadTasks = [];
    let downloadDescription = [];
    
    // Device extensions download task
    if (downloadShelfNe || downloadIhubNe) {
        downloadTasks.push({
            type: 'extensions',
            description: artifactTypes.join(' and ')
        });
        downloadDescription.push(artifactTypes.join(' and '));
    }
    
    // Blueprint download task
    if (downloadBlueprint) {
        downloadTasks.push({
            type: 'blueprint',
            description: 'blueprint'
        });
        downloadDescription.push('blueprint');
    }
    
    showLoading(`Downloading ${downloadDescription.join(' + ')}...`);
    
    const results = {
        success: true,
        extensions: null,
        blueprint: null
    };
    
    try {
        // Download device extensions if selected
        if (downloadShelfNe || downloadIhubNe) {
            const extRequestData = {
                device_type: deviceType,
                shelf_type: shelfType,
                sw_version: swVersion,
                artifact_types: artifactTypes
            };
            
            if (downloadPath.trim()) {
                extRequestData.download_dir = downloadPath.trim();
            }
            
            const extResult = await apiCall('/artifacts/download', 'POST', extRequestData);
            results.extensions = extResult;
            
            // Track downloaded artifacts
            if (extResult.results) {
                Object.entries(extResult.results).forEach(([type, res]) => {
                    if (res.success && res.local_path) {
                        const filename = res.local_path.split(/[/\\]/).pop();
                        addToDownloadedArtifacts(filename, res.local_path, type);
                    }
                });
            }
            
            if (!extResult.success) {
                results.success = false;
            }
        }
        
        // Download blueprint if selected
        if (downloadBlueprint) {
            const shelfFamily = getShelfFamilyFromDeviceType(deviceType);
            
            if (!shelfFamily) {
                showToast('Could not determine shelf family for blueprint', 'error');
                results.success = false;
            } else {
                const bpRequestData = {
                    shelf_family: shelfFamily,
                    sw_version: swVersion,
                    ap_version: apVersion,
                    device_type: deviceType,
                    shelf_type: shelfType
                };
                
                if (downloadPath.trim()) {
                    bpRequestData.download_dir = downloadPath.trim();
                }
                
                const bpResult = await apiCall('/artifacts/download-blueprint', 'POST', bpRequestData);
                results.blueprint = bpResult;
                
                // Track downloaded blueprint
                if (bpResult.success && bpResult.local_path) {
                    const filename = bpResult.local_path.split(/[/\\]/).pop();
                    addToDownloadedArtifacts(filename, bpResult.local_path, 'blueprint');
                }
                
                if (!bpResult.success) {
                    results.success = false;
                }
            }
        }
        
        hideLoading();
        
        // Show combined results
        showCombinedArtifactResults(results);
        
        if (results.success) {
            showToast('All artifacts downloaded successfully', 'success');
        } else {
            showToast('Some downloads failed - check results', 'warning');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to download artifacts: ' + error.message, 'error');
        console.error('Download error:', error);
    }
}

/**
 * Show combined artifact download results
 */
function showCombinedArtifactResults(results) {
    const resultsPanel = document.getElementById('artifacts-results');
    
    if (!resultsPanel) {
        console.error('Results panel not found');
        showToast('Download completed - check artifacts directory', 'success');
        return;
    }
    
    const resultsContent = resultsPanel.querySelector('.results-content');
    if (!resultsContent) {
        console.error('Results content not found');
        return;
    }
    
    let html = '<div class="artifact-results">';
    
    // Show extension results
    if (results.extensions && results.extensions.results) {
        Object.entries(results.extensions.results).forEach(([type, res]) => {
            const statusClass = res.success ? 'success' : 'error';
            const icon = res.success ? 'check-circle' : 'times-circle';
            
            html += `
                <div class="artifact-result ${statusClass}">
                    <div class="result-header">
                        <i class="fas fa-${icon}"></i>
                        <strong>${type.toUpperCase()}</strong>
                    </div>
                    <div class="result-details">
                        ${res.success ? `
                            <p><strong>File:</strong> ${res.local_path}</p>
                            <p><strong>Size:</strong> ${formatBytes(res.file_size)}</p>
                        ` : `
                            <p class="error-text">${res.error || 'Download failed'}</p>
                        `}
                    </div>
                </div>
            `;
        });
    }
    
    // Show blueprint result
    if (results.blueprint) {
        const statusClass = results.blueprint.success ? 'success' : 'error';
        const icon = results.blueprint.success ? 'check-circle' : 'times-circle';
        
        html += `
            <div class="artifact-result ${statusClass}">
                <div class="result-header">
                    <i class="fas fa-${icon}"></i>
                    <strong>BLUEPRINT</strong>
                </div>
                <div class="result-details">
                    ${results.blueprint.success ? `
                        <p><strong>File:</strong> ${results.blueprint.local_path}</p>
                        <p><strong>Size:</strong> ${formatBytes(results.blueprint.file_size)}</p>
                    ` : `
                        <p class="error-text">${results.blueprint.error || 'Download failed'}</p>
                    `}
                </div>
            </div>
        `;
    }
    
    html += '</div>';
    
    resultsContent.innerHTML = html;
    resultsPanel.classList.remove('hidden');
}

/**
 * Download device extensions (shelf-ne and ihub-ne) - kept for backward compatibility
 */
async function downloadDeviceExtensions() {
    const deviceType = document.getElementById('ext-device-type').value;
    const shelfType = document.getElementById('ext-shelf-type').value;
    const swVersion = document.getElementById('ext-sw-version').value;
    const downloadShelfNe = document.getElementById('ext-shelf-ne').checked;
    const downloadIhubNe = document.getElementById('ext-ihub-ne').checked;
    const downloadPath = document.getElementById('ext-download-path')?.value || '';
    
    if (!deviceType || !shelfType || !swVersion) {
        showToast('Please fill in all required fields', 'warning');
        return;
    }
    
    if (!downloadShelfNe && !downloadIhubNe) {
        showToast('Please select at least one artifact type', 'warning');
        return;
    }
    
    const artifactTypes = [];
    if (downloadShelfNe) artifactTypes.push('shelf-ne');
    if (downloadIhubNe) artifactTypes.push('ihub-ne');
    
    showLoading(`Downloading ${artifactTypes.join(' and ')}...`);
    
    try {
        const requestData = {
            device_type: deviceType,
            shelf_type: shelfType,
            sw_version: swVersion,
            artifact_types: artifactTypes
        };
        
        // Include download_dir only if specified
        if (downloadPath.trim()) {
            requestData.download_dir = downloadPath.trim();
        }
        
        const result = await apiCall('/artifacts/download', 'POST', requestData);
        
        hideLoading();
        
        // Track downloaded artifacts for import to Altiplano
        if (result.results) {
            Object.entries(result.results).forEach(([type, res]) => {
                if (res.success && res.local_path) {
                    const filename = res.local_path.split(/[/\\]/).pop();
                    addToDownloadedArtifacts(filename, res.local_path, type);
                }
            });
        }
        
        // Show results
        showArtifactResults(result);
        
        if (result.success) {
            showToast('Device extensions downloaded successfully', 'success');
        } else {
            showToast('Some downloads failed - check results', 'warning');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to download device extensions', 'error');
    }
}

/**
 * Load available blueprint versions
 */
/**
 * Map device type to shelf family for blueprint downloads
 */
function getShelfFamilyFromDeviceType(deviceType) {
    if (!deviceType) return null;
    
    const familyMap = {
        // FX Family
        'FANT-F': 'fx', 'FANT-G': 'fx', 'FANT-H': 'fx', 'FANT-M': 'fx',
        // MF Family
        'LANT-A': 'mf', 'LBNT-A': 'mf', 'LMNT-A': 'mf', 'LMNT-B': 'mf', 'LMNT-C': 'mf', 'LMNT-D': 'mf',
        // SF Family
        'SFMB-A': 'sf', 'SFMB-B': 'sf',
        // DF Family
        'DFMB-C': 'df'
    };
    
    return familyMap[deviceType] || null;
}

async function loadBlueprintVersions() {
    const deviceType = document.getElementById('ext-device-type').value;
    const swVersion = document.getElementById('ext-sw-version').value;
    const shelfType = document.getElementById('ext-shelf-type').value;
    const shelfFamily = getShelfFamilyFromDeviceType(deviceType);
    
    if (!deviceType || !swVersion) {
        showToast('Please select device type and enter SW version first', 'warning');
        return;
    }
    
    if (!shelfFamily) {
        showToast('Could not determine shelf family for device type', 'error');
        return;
    }
    
    showLoading('Loading Altiplano versions...');
    
    try {
        const requestData = {
            shelf_family: shelfFamily,
            sw_version: swVersion,
            device_type: deviceType,
            shelf_type: shelfType
        };
        
        const result = await apiCall('/artifacts/blueprint/versions', 'POST', requestData);
        
        hideLoading();
        
        if (result.success) {
            const apVersionSelect = document.getElementById('bp-ap-version');
            
            // Clear and add default option
            apVersionSelect.innerHTML = '<option value="">Latest REL (auto-select)</option>';
            
            // Add REL versions first
            const relVersions = result.versions.filter(v => v.type === 'REL');
            if (relVersions.length > 0) {
                const relGroup = document.createElement('optgroup');
                relGroup.label = 'Release Versions';
                relVersions.slice(0, 10).forEach(v => {
                    const option = document.createElement('option');
                    option.value = v.ap_version;
                    option.textContent = v.ap_version;
                    relGroup.appendChild(option);
                });
                apVersionSelect.appendChild(relGroup);
            }
            
            // Add MAIN versions
            const mainVersions = result.versions.filter(v => v.type === 'MAIN');
            if (mainVersions.length > 0) {
                const mainGroup = document.createElement('optgroup');
                mainGroup.label = 'Main Versions';
                mainVersions.slice(0, 10).forEach(v => {
                    const option = document.createElement('option');
                    option.value = v.ap_version;
                    option.textContent = v.ap_version;
                    mainGroup.appendChild(option);
                });
                apVersionSelect.appendChild(mainGroup);
            }
            
            showToast(`Found ${result.count} versions available`, 'success');
        } else {
            showToast(result.error || 'Failed to load versions', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to load blueprint versions', 'error');
    }
}

/**
 * Download blueprint
 */
async function downloadBlueprint() {
    const shelfFamily = document.getElementById('bp-shelf-family').value;
    const swVersion = document.getElementById('bp-sw-version').value;
    const apVersion = document.getElementById('bp-ap-version').value || null;
    const downloadPath = document.getElementById('bp-download-path')?.value || '';
    
    if (!shelfFamily || !swVersion) {
        showToast('Please fill in all required fields', 'warning');
        return;
    }
    
    showLoading('Downloading blueprint...');
    
    try {
        const requestData = {
            shelf_family: shelfFamily,
            sw_version: swVersion,
            ap_version: apVersion
        };
        
        // Include download_dir only if specified
        if (downloadPath.trim()) {
            requestData.download_dir = downloadPath.trim();
        }
        
        const result = await apiCall('/artifacts/download-blueprint', 'POST', requestData);
        
        hideLoading();
        
        // Track downloaded blueprint for import to Altiplano
        if (result.success && result.local_path) {
            const filename = result.local_path.split(/[/\\]/).pop();
            addToDownloadedArtifacts(filename, result.local_path, 'blueprint');
        }
        
        // Show results
        showArtifactResults(result);
        
        if (result.success) {
            showToast('Blueprint downloaded successfully', 'success');
        } else {
            showToast(result.error || 'Download failed', 'error');
        }
    } catch (error) {
        hideLoading();
        showToast('Failed to download blueprint', 'error');
    }
}

/**
 * Display artifact download results
 */
function showArtifactResults(result) {
    const resultsPanel = document.getElementById('artifacts-results');
    const resultsContent = resultsPanel.querySelector('.results-content');
    
    let html = '';
    
    if (result.results) {
        html = '<div class="artifact-results">';
        
        Object.entries(result.results).forEach(([type, res]) => {
            // Skip empty categories
            if (res.count === 0 && !res.items?.length && !res.local_path) return;
            
            // Determine status class and icon
            let statusClass, icon;
            if (type === 'skipped') {
                statusClass = 'warning';
                icon = 'exclamation-circle';
            } else if (type === 'failed') {
                statusClass = 'error';
                icon = 'times-circle';
            } else {
                statusClass = res.success ? 'success' : 'error';
                icon = res.success ? 'check-circle' : 'times-circle';
            }
            
            html += `
                <div class="artifact-result ${statusClass}">
                    <div class="result-header">
                        <i class="fas fa-${icon}"></i>
                        <strong>${type.toUpperCase()}</strong>
                        ${res.count !== undefined ? `<span class="count">(${res.count})</span>` : ''}
                    </div>
                    <div class="result-details">
            `;
            
            // Check if this is an import result with items array
            if (res.items && res.items.length > 0) {
                html += '<ul class="artifact-items">';
                res.items.forEach(item => {
                    const itemIcon = type === 'failed' ? 'times' : type === 'skipped' ? 'forward' : 'check';
                    html += `
                        <li>
                            <i class="fas fa-${itemIcon}"></i>
                            <span class="filename">${item.filename || item.file}</span>
                            ${item.message ? `<span class="message">${item.message}</span>` : ''}
                            ${item.error ? `<span class="error-text">${item.error}</span>` : ''}
                        </li>
                    `;
                });
                html += '</ul>';
            } else if (res.local_path) {
                // Download result format
                html += `
                    <p><strong>File:</strong> ${res.local_path}</p>
                    ${res.file_size ? `<p><strong>Size:</strong> ${formatBytes(res.file_size)}</p>` : ''}
                `;
            } else if (res.error) {
                html += `<p class="error-text"><strong>Error:</strong> ${res.error}</p>`;
            }
            
            html += `
                    </div>
                </div>
            `;
        });
        
        html += '</div>';
    } else {
        // Single artifact (blueprint) result
        const statusClass = result.success ? 'success' : 'error';
        const icon = result.success ? 'check-circle' : 'times-circle';
        
        html = `
            <div class="artifact-result ${statusClass}">
                <div class="result-header">
                    <i class="fas fa-${icon}"></i>
                    <strong>Blueprint</strong>
                </div>
                <div class="result-details">
                    ${result.success ? `
                        <p><strong>Family:</strong> ${result.shelf_family?.toUpperCase()}</p>
                        <p><strong>SW Version:</strong> ${result.sw_version}</p>
                        <p><strong>AP Version:</strong> ${result.ap_version}</p>
                        <p><strong>File:</strong> ${result.local_path}</p>
                        <p><strong>Size:</strong> ${formatBytes(result.file_size)}</p>
                    ` : `
                        <p class="error-text"><strong>Error:</strong> ${result.error}</p>
                    `}
                </div>
            </div>
        `;
    }
    
    resultsContent.innerHTML = html;
    resultsPanel.classList.remove('hidden');
}

/**
 * Format bytes to human readable
 */
function formatBytes(bytes, decimals = 2) {
    if (bytes === 0) return '0 Bytes';
    
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
}

// Track downloaded artifacts for import (split by type)
let downloadedArtifacts = [];
let extensionArtifacts = [];  // shelf-ne, ihub-ne, blueprint
let softwareArtifacts = [];   // software packages

/**
 * Add artifact to downloaded list
 */
function addToDownloadedArtifacts(filename, path, type) {
    const existing = downloadedArtifacts.find(a => a.path === path);
    if (!existing) {
        downloadedArtifacts.push({ filename, path, type, selected: true });
        updateSplitArtifactLists();
    }
}

/**
 * Update the split artifact lists (Extensions & Software)
 */
function updateSplitArtifactLists() {
    // Split artifacts by type
    extensionArtifacts = downloadedArtifacts.filter(a => 
        a.type === 'shelf-ne' || a.type === 'ihub-ne' || a.type === 'blueprint'
    );
    softwareArtifacts = downloadedArtifacts.filter(a => 
        a.type === 'software' || a.type === 'software-package'
    );
    
    // Update Extensions list
    const extList = document.getElementById('extensions-artifacts-list');
    if (extList) {
        if (extensionArtifacts.length === 0) {
            extList.innerHTML = '<p class="text-muted">No extensions or blueprints downloaded yet.</p>';
        } else {
            let html = '';
            const shelfNe = extensionArtifacts.filter(a => a.type === 'shelf-ne');
            const ihubNe = extensionArtifacts.filter(a => a.type === 'ihub-ne');
            const blueprints = extensionArtifacts.filter(a => a.type === 'blueprint');
            
            if (shelfNe.length > 0) {
                html += '<div class="artifact-group"><strong>Shelf-NE:</strong>';
                shelfNe.forEach(a => {
                    html += `<label class="artifact-checkbox" style="display: block; margin: 5px 0;">
                        <input type="checkbox" data-path="${a.path}" data-list="ext" ${a.selected ? 'checked' : ''}>
                        <span>${a.filename}</span>
                    </label>`;
                });
                html += '</div>';
            }
            if (ihubNe.length > 0) {
                html += '<div class="artifact-group"><strong>IHUB-NE:</strong>';
                ihubNe.forEach(a => {
                    html += `<label class="artifact-checkbox" style="display: block; margin: 5px 0;">
                        <input type="checkbox" data-path="${a.path}" data-list="ext" ${a.selected ? 'checked' : ''}>
                        <span>${a.filename}</span>
                    </label>`;
                });
                html += '</div>';
            }
            if (blueprints.length > 0) {
                html += '<div class="artifact-group"><strong>Blueprints:</strong>';
                blueprints.forEach(a => {
                    html += `<label class="artifact-checkbox" style="display: block; margin: 5px 0;">
                        <input type="checkbox" data-path="${a.path}" data-list="ext" ${a.selected ? 'checked' : ''}>
                        <span>${a.filename}</span>
                    </label>`;
                });
                html += '</div>';
            }
            html += `<p class="text-muted" style="margin-top: 10px;">${extensionArtifacts.length} item(s)</p>`;
            extList.innerHTML = html;
            
            // Add checkbox listeners
            extList.querySelectorAll('input[type="checkbox"]').forEach(cb => {
                cb.addEventListener('change', (e) => {
                    const artifact = downloadedArtifacts.find(a => a.path === e.target.dataset.path);
                    if (artifact) artifact.selected = e.target.checked;
                });
            });
        }
    }
    
    // Update Software list
    const swList = document.getElementById('software-artifacts-list');
    if (swList) {
        if (softwareArtifacts.length === 0) {
            swList.innerHTML = '<p class="text-muted">No software packages downloaded yet.</p>';
        } else {
            let html = '<div class="artifact-group">';
            softwareArtifacts.forEach(a => {
                html += `<label class="artifact-checkbox" style="display: block; margin: 5px 0;">
                    <input type="checkbox" data-path="${a.path}" data-list="sw" ${a.selected ? 'checked' : ''}>
                    <span>${a.filename}</span>
                </label>`;
            });
            html += '</div>';
            html += `<p class="text-muted" style="margin-top: 10px;">${softwareArtifacts.length} package(s)</p>`;
            swList.innerHTML = html;
            
            // Add checkbox listeners
            swList.querySelectorAll('input[type="checkbox"]').forEach(cb => {
                cb.addEventListener('change', (e) => {
                    const artifact = downloadedArtifacts.find(a => a.path === e.target.dataset.path);
                    if (artifact) artifact.selected = e.target.checked;
                });
            });
        }
    }
}

/**
 * Refresh downloaded artifacts list from server
 */
async function refreshDownloadedArtifacts() {
    try {
        showLoading('Scanning artifacts directory...');
        
        const result = await apiCall('/artifacts/downloaded', 'GET');
        
        hideLoading();
        
        if (result.success && result.artifacts) {
            // Clear current list and add from server
            downloadedArtifacts = [];
            
            result.artifacts.forEach(artifact => {
                downloadedArtifacts.push({
                    filename: artifact.filename,
                    path: artifact.path,
                    type: artifact.type,
                    size: artifact.size,
                    selected: true  // Default to selected
                });
            });
            
            updateSplitArtifactLists();
            
            if (result.count > 0) {
                showToast(`Found ${result.count} artifact(s)`, 'success');
            } else {
                showToast('No artifacts found. Download some first.', 'info');
            }
        } else {
            showToast('Failed to scan artifacts directory', 'warning');
        }
    } catch (error) {
        hideLoading();
        showToast('Error refreshing artifacts list', 'error');
        console.error('Error refreshing artifacts:', error);
    }
}

/**
 * Get selected extensions/blueprints for import
 */
function getSelectedExtensions() {
    return extensionArtifacts.filter(a => a.selected).map(a => a.path);
}

/**
 * Get selected software packages for import
 */
function getSelectedSoftware() {
    return softwareArtifacts.filter(a => a.selected).map(a => a.path);
}

/**
 * Import device extensions & blueprints to Altiplano
 */
async function importExtensionsToAltiplano() {
    const altiplanoUrl = document.getElementById('ext-import-alt-url')?.value?.trim();
    const username = document.getElementById('ext-import-username')?.value?.trim();
    const password = document.getElementById('ext-import-password')?.value;
    const headless = document.getElementById('ext-import-headless')?.checked ?? false;
    
    if (!altiplanoUrl || !username || !password) {
        showNotification('Please fill in Altiplano URL, username, and password', 'warning');
        return;
    }
    
    const selectedArtifacts = getSelectedExtensions();
    if (selectedArtifacts.length === 0) {
        showNotification('Please select at least one extension or blueprint to import', 'warning');
        return;
    }
    
    const progressPanel = document.getElementById('ext-import-progress');
    const progressBar = document.getElementById('ext-import-progress-bar');
    const progressText = document.getElementById('ext-import-progress-text');
    
    progressPanel.classList.remove('hidden');
    progressBar.style.width = '10%';
    progressText.textContent = 'Connecting to Altiplano...';
    
    try {
        const result = await apiCall('/altiplano/import-artifacts', 'POST', {
            altiplano_url: altiplanoUrl,
            username: username,
            password: password,
            artifact_files: selectedArtifacts,
            headless: headless
        });
        
        progressBar.style.width = '100%';
        
        if (result.success) {
            progressText.textContent = `Import complete! ${result.details?.imported?.length || 0} item(s) imported.`;
            showNotification('Extensions & blueprints imported successfully!', 'success');
        } else {
            progressText.textContent = `Import failed: ${result.message || 'Unknown error'}`;
            showNotification('Import failed: ' + (result.message || 'Unknown error'), 'error');
        }
        
    } catch (error) {
        console.error('Error importing extensions:', error);
        progressBar.style.width = '100%';
        progressText.textContent = 'Import failed: ' + error.message;
        showNotification('Import failed: ' + error.message, 'error');
    }
}

/**
 * Import software packages to Altiplano
 */
async function importSoftwareToAltiplano() {
    const altiplanoUrl = document.getElementById('sw-import-alt-url')?.value?.trim();
    const username = document.getElementById('sw-import-username')?.value?.trim();
    const password = document.getElementById('sw-import-password')?.value;
    const packageName = document.getElementById('sw-package-name')?.value?.trim();
    const createMultiboard = document.getElementById('sw-create-multiboard')?.checked ?? true;
    const headless = document.getElementById('sw-import-headless')?.checked ?? false;
    
    if (!altiplanoUrl || !username || !password) {
        showNotification('Please fill in Altiplano URL, username, and password', 'warning');
        return;
    }
    
    const selectedSoftware = getSelectedSoftware();
    if (selectedSoftware.length === 0) {
        showNotification('Please select at least one software package to import', 'warning');
        return;
    }
    
    const progressPanel = document.getElementById('sw-import-progress');
    const progressBar = document.getElementById('sw-import-progress-bar');
    const progressText = document.getElementById('sw-import-progress-text');
    const resultsPanel = document.getElementById('sw-import-results');
    
    progressPanel.classList.remove('hidden');
    resultsPanel.classList.add('hidden');
    progressBar.style.width = '10%';
    progressText.textContent = 'Connecting to Altiplano...';
    
    try {
        const response = await fetch(`${API_BASE}/altiplano/upload-software`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                altiplano_url: altiplanoUrl,
                username: username,
                password: password,
                software_files: selectedSoftware,
                package_name: packageName || null,
                create_multiboard: createMultiboard,
                headless: headless,
                async: true
            })
        });
        
        const result = await response.json();
        
        if (result.async && result.job_id) {
            progressText.textContent = 'Upload running in background...';
            progressBar.style.width = '20%';
            
            // Poll for job status
            const jobId = result.job_id;
            let pollCount = 0;
            const maxPolls = 180;
            
            const pollInterval = setInterval(async () => {
                pollCount++;
                
                try {
                    const jobResponse = await fetch(`${API_BASE}/jobs/${jobId}`);
                    const jobData = await jobResponse.json();
                    const job = jobData.job || jobData;
                    
                    if (job.status === 'running' || job.status === 'pending') {
                        const progress = Math.min(20 + pollCount * 2, 90);
                        progressBar.style.width = `${progress}%`;
                        progressText.textContent = job.progress?.current_step || 'Uploading software...';
                    } else if (job.status === 'completed') {
                        clearInterval(pollInterval);
                        progressBar.style.width = '100%';
                        progressText.textContent = 'Upload complete!';
                        
                        const uploadResult = job.result || {};
                        
                        setTimeout(() => {
                            progressPanel.classList.add('hidden');
                            resultsPanel.classList.remove('hidden');
                            resultsPanel.querySelector('.results-content').innerHTML = `
                                <div class="result-success">
                                    <p><i class="fas fa-check-circle" style="color: var(--success-color);"></i> 
                                       Software uploaded successfully!</p>
                                    <table class="result-table" style="margin-top: 10px;">
                                        <tr><th>Imported:</th><td>${(uploadResult.imported_software || []).join(', ') || 'N/A'}</td></tr>
                                        ${uploadResult.multiboard_package ? `<tr><th>Multi-Board Package:</th><td>${uploadResult.multiboard_package}</td></tr>` : ''}
                                    </table>
                                </div>
                            `;
                            showNotification('Software packages uploaded successfully!', 'success');
                        }, 500);
                        
                    } else if (job.status === 'failed') {
                        clearInterval(pollInterval);
                        progressBar.style.width = '100%';
                        progressText.textContent = 'Upload failed: ' + (job.error || 'Unknown error');
                        showNotification('Upload failed: ' + (job.error || 'Unknown error'), 'error');
                    }
                    
                    if (pollCount >= maxPolls) {
                        clearInterval(pollInterval);
                        progressText.textContent = 'Timeout - check Jobs section for status';
                    }
                } catch (pollError) {
                    clearInterval(pollInterval);
                    progressText.textContent = 'Error checking status: ' + pollError.message;
                }
            }, 5000);
        } else if (!result.success) {
            throw new Error(result.error || 'Upload failed');
        }
        
    } catch (error) {
        console.error('Error importing software:', error);
        progressBar.style.width = '100%';
        progressText.textContent = 'Import failed: ' + error.message;
        showNotification('Import failed: ' + error.message, 'error');
    }
}

// Legacy function for backward compatibility
function getSelectedArtifacts() {
    return downloadedArtifacts.filter(a => a.selected).map(a => a.path);
}

// Legacy function - redirect to updateSplitArtifactLists
function updateDownloadedArtifactsList() {
    updateSplitArtifactLists();
}

/**
 * Import artifacts to Altiplano (legacy - now split into two functions)
 */
async function importToAltiplano() {
    // This function is deprecated - use the split functions instead
    showNotification('Please use the separate "Import Extensions & Blueprints" or "Import Software Packages" buttons', 'info');
}

// ============================================================================
// Workflow Execution
// ============================================================================

async function executeWorkflow() {
    if (state.workflowRunning) {
        showToast('A workflow is already running', 'warning');
        return;
    }
    
    state.workflowRunning = true;
    
    const deviceCreds = {
        device_ip: document.getElementById('wf-device-ip').value,
        username: document.getElementById('wf-username').value,
        password: document.getElementById('wf-password').value
    };
    
    const altiplanoUrl = document.getElementById('wf-altiplano-url').value;
    const altUsername = document.getElementById('wf-alt-username').value;
    const altPassword = document.getElementById('wf-alt-password').value;
    
    // Build workflow steps
    const steps = [];
    
    // Step 1: Prechecks (always)
    steps.push({
        name: 'prechecks',
        config: deviceCreds
    });
    
    // Step 2: Factory image (if URL provided)
    const imageUrl = document.getElementById('wf-image-url').value;
    if (imageUrl) {
        steps.push({
            name: 'download_factory_image',
            config: {
                ...deviceCreds,
                image_url: imageUrl
            }
        });
    }
    
    // Step 3: CTO configuration
    steps.push({
        name: 'apply_cto',
        config: {
            ...deviceCreds,
            topology_type: document.getElementById('wf-topology').value
        }
    });
    
    // Altiplano steps (if URL provided)
    if (altiplanoUrl && altUsername && altPassword) {
        steps.push({
            name: 'download_artifacts',
            config: {
                altiplano_url: altiplanoUrl,
                username: altUsername,
                password: altPassword,
                artifact_path: '/opt/altiplano/artifacts/',
                device_type: 'IHUB'
            }
        });
        
        steps.push({
            name: 'create_intent_profile',
            config: {
                altiplano_url: altiplanoUrl,
                username: altUsername,
                password: altPassword,
                intent_config: {
                    intent_name: `IGNITE_${Date.now()}`,
                    intent_type: 'device-onboarding',
                    device_id: deviceCreds.device_ip
                }
            }
        });
    }
    
    const workflowConfig = {
        steps,
        continue_on_failure: document.getElementById('continue-on-failure').checked
    };
    
    showLoading('Executing workflow...');
    resetWorkflowSteps();
    
    try {
        // Update step statuses as we go
        for (let i = 0; i < steps.length; i++) {
            const step = steps[i];
            updateWorkflowStep(step.name, 'in-progress');
            
            document.getElementById('loading-message').textContent = 
                `Executing step ${i + 1}/${steps.length}: ${step.name}`;
        }
        
        const result = await apiCall('/workflow/execute', 'POST', workflowConfig);
        
        // Update final step statuses
        result.steps_completed?.forEach(step => updateWorkflowStep(step, 'completed'));
        result.steps_failed?.forEach(step => updateWorkflowStep(step, 'failed'));
        
        showResults('workflow-results', result);
        hideLoading();
        showToast(result.success ? 'Workflow completed successfully' : 'Workflow completed with errors', 
                  result.success ? 'success' : 'warning');
    } catch (error) {
        hideLoading();
        showToast('Workflow execution failed', 'error');
    } finally {
        state.workflowRunning = false;
    }
}

function resetWorkflowSteps() {
    document.querySelectorAll('.workflow-step').forEach(step => {
        step.classList.remove('completed', 'in-progress', 'failed');
        step.querySelector('.step-status i').className = 'fas fa-circle';
    });
}

function updateWorkflowStep(stepName, status) {
    const stepEl = document.querySelector(`.workflow-step[data-step="${stepName}"]`);
    if (!stepEl) return;
    
    stepEl.classList.remove('completed', 'in-progress', 'failed');
    stepEl.classList.add(status);
    
    const iconMap = {
        'completed': 'fa-check-circle',
        'in-progress': 'fa-spinner',
        'failed': 'fa-times-circle'
    };
    
    stepEl.querySelector('.step-status i').className = `fas ${iconMap[status] || 'fa-circle'}`;
}

// ============================================================================
// Settings
// ============================================================================

async function loadSettings() {
    try {
        const result = await apiCall('/config');
        
        if (result.success && result.config) {
            state.config = result.config;
            
            // Populate settings form
            const config = result.config;
            
            document.getElementById('settings-ssh-port').value = 
                config.device_defaults?.ssh_port || 22;
            document.getElementById('settings-ssh-timeout').value = 
                config.device_defaults?.ssh_timeout || 30;
            document.getElementById('settings-default-dest').value = 
                config.factory_image?.default_destination || '/cf3/images/';
            document.getElementById('settings-altiplano-url').value = 
                config.altiplano?.default_url || '';
            document.getElementById('settings-artifact-path').value = 
                config.altiplano?.artifacts?.base_path || '/opt/altiplano/artifacts/';
        }
    } catch (error) {
        console.error('Failed to load settings:', error);
    }
}

async function saveSettings() {
    const config = state.config || {};
    
    config.device_defaults = config.device_defaults || {};
    config.device_defaults.ssh_port = parseInt(document.getElementById('settings-ssh-port').value);
    config.device_defaults.ssh_timeout = parseInt(document.getElementById('settings-ssh-timeout').value);
    
    config.factory_image = config.factory_image || {};
    config.factory_image.default_destination = document.getElementById('settings-default-dest').value;
    
    config.altiplano = config.altiplano || {};
    config.altiplano.default_url = document.getElementById('settings-altiplano-url').value;
    config.altiplano.artifacts = config.altiplano.artifacts || {};
    config.altiplano.artifacts.base_path = document.getElementById('settings-artifact-path').value;
    
    showLoading('Saving settings...');
    
    try {
        const result = await apiCall('/config', 'POST', config);
        
        hideLoading();
        showToast(result.success ? 'Settings saved successfully' : 'Failed to save settings', 
                  result.success ? 'success' : 'error');
    } catch (error) {
        hideLoading();
        showToast('Failed to save settings', 'error');
    }
}

// ============================================================================
// UI Utilities
// ============================================================================

function showLoading(message = 'Processing...') {
    document.getElementById('loading-message').textContent = message;
    document.getElementById('loading-overlay').classList.remove('hidden');
}

function hideLoading() {
    document.getElementById('loading-overlay').classList.add('hidden');
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    
    const icons = {
        'success': 'fa-check-circle',
        'error': 'fa-times-circle',
        'warning': 'fa-exclamation-triangle',
        'info': 'fa-info-circle'
    };
    
    toast.innerHTML = `
        <i class="fas ${icons[type]}"></i>
        <span>${message}</span>
    `;
    
    container.appendChild(toast);
    
    // Remove after 5 seconds
    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => toast.remove(), 300);
    }, 5000);
}

function showResults(containerId, result) {
    const container = document.getElementById(containerId);
    const content = container.querySelector('.results-content');
    
    container.classList.remove('hidden');
    
    let html = '';
    
    // Main result status
    const statusClass = result.success ? 'success' : 'error';
    const statusIcon = result.success ? 'fa-check-circle' : 'fa-times-circle';
    
    html += `
        <div class="result-item ${statusClass}">
            <h4><i class="fas ${statusIcon}"></i> ${result.message || (result.success ? 'Operation successful' : 'Operation failed')}</h4>
        </div>
    `;
    
    // Show details
    if (result.details) {
        html += `
            <div class="result-item info">
                <h4><i class="fas fa-info-circle"></i> Details</h4>
                <pre>${JSON.stringify(result.details, null, 2)}</pre>
            </div>
        `;
    }
    
    // Show checks for precheck results
    if (result.checks) {
        for (const [checkName, checkResult] of Object.entries(result.checks)) {
            const checkClass = checkResult.success ? 'success' : 'error';
            const checkIcon = checkResult.success ? 'fa-check' : 'fa-times';
            
            html += `
                <div class="result-item ${checkClass}">
                    <h4><i class="fas ${checkIcon}"></i> ${checkName}</h4>
                    <p>${checkResult.message || ''}</p>
                    ${checkResult.details ? `<pre>${JSON.stringify(checkResult.details, null, 2)}</pre>` : ''}
                </div>
            `;
        }
    }
    
    // Show workflow step details
    if (result.steps_completed || result.steps_failed) {
        if (result.steps_completed?.length > 0) {
            html += `
                <div class="result-item success">
                    <h4><i class="fas fa-check"></i> Completed Steps</h4>
                    <ul>${result.steps_completed.map(s => `<li>${s}</li>`).join('')}</ul>
                </div>
            `;
        }
        
        if (result.steps_failed?.length > 0) {
            html += `
                <div class="result-item error">
                    <h4><i class="fas fa-times"></i> Failed Steps</h4>
                    <ul>${result.steps_failed.map(s => `<li>${s}</li>`).join('')}</ul>
                </div>
            `;
        }
    }
    
// Show GICI fallback results
    if (result.gici_fallback) {
        const gici = result.gici_fallback;
        const giciClass = gici.executed && gici.result?.success ? 'success' : 'warning';
        const giciIcon = gici.executed && gici.result?.success ? 'fa-check' : 'fa-terminal';
        
        html += `
            <div class="result-item ${giciClass}">
                <h4><i class="fas ${giciIcon}"></i> GICI Fallback Debugging</h4>
                <p>GICI Enabled: ${gici.enabled ? 'Yes' : 'No'}</p>
                <p>Executed: ${gici.executed ? 'Yes' : 'No'}</p>
                ${gici.error ? `<p>Error: ${gici.error}</p>` : ''}
                ${gici.result ? `<pre>${JSON.stringify(gici.result, null, 2)}</pre>` : ''}
            </div>
        `;
    }
    
    content.innerHTML = html;
    
    // Scroll results into view
    container.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ============================================================================
// GICI Helper Functions
// ============================================================================

function toggleGiciSection() {
    const section = document.getElementById('gici-config-section');
    const icon = document.querySelector('.collapsible-icon');
    
    if (section) {
        section.classList.toggle('hidden');
        if (icon) {
            icon.classList.toggle('fa-chevron-down');
            icon.classList.toggle('fa-chevron-up');
        }
    }
}

/**
 * Run comprehensive GICI debug session
 * This gathers all debug information from the device via GICI console
 */
async function runGiciComprehensiveDebug() {
    const deviceIp = document.getElementById('precheck-device-ip')?.value || 'unknown';
    const consoleType = document.getElementById('gici-console-type')?.value || 'telnet';
    const giciType = document.getElementById('gici-type')?.value || 'nt-a-core1';
    const serverIp = document.getElementById('gici-server-ip')?.value;
    const serverPort = parseInt(document.getElementById('gici-server-port')?.value) || 23;
    const lineNumber = parseInt(document.getElementById('gici-line-number')?.value) || 2;
    const tsUsername = document.getElementById('gici-ts-username')?.value || 'admin';
    const tsPassword = document.getElementById('gici-ts-password')?.value || 'FNBBNchenn@!';
    
    if (!serverIp) {
        showNotification('Please enter Terminal Server IP', 'error');
        return;
    }
    
    showLoading(`Running comprehensive GICI debug on ${giciType}...`);
    
    try {
        const response = await fetch(`${API_BASE}/gici/comprehensive-debug`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                device_ip: deviceIp,
                console_type: consoleType,
                gici_type: giciType,
                terminal_server_ip: serverIp,
                terminal_server_port: serverPort,
                line_number: lineNumber,
                terminal_server_username: tsUsername,
                terminal_server_password: tsPassword
            })
        });
        
        const result = await response.json();
        hideLoading();
        
        displayGiciDebugResults(result);
        
        if (result.success) {
            showNotification('GICI debug session completed', 'success');
        } else {
            showNotification(result.message || 'Debug session failed', 'warning');
        }
    } catch (error) {
        hideLoading();
        showNotification(`GICI debug error: ${error.message}`, 'error');
    }
}

/**
 * Display GICI comprehensive debug results
 */
function displayGiciDebugResults(result) {
    const container = document.getElementById('precheck-results') || createResultsContainer();
    const content = container.querySelector('.result-content') || container;
    
    let html = `
        <div class="result-item ${result.success ? 'success' : 'warning'}">
            <h3><i class="fas fa-terminal"></i> GICI Comprehensive Debug Results</h3>
            <p><strong>GICI Type:</strong> ${result.gici_type}</p>
            <p><strong>Device IP:</strong> ${result.device_ip}</p>
            <p><strong>Timestamp:</strong> ${result.timestamp}</p>
            <p><strong>Status:</strong> ${result.message}</p>
        </div>
    `;
    
    // Show debug command results
    if (result.debug_results && result.debug_results.length > 0) {
        html += `
            <div class="result-item">
                <h4><i class="fas fa-list"></i> Debug Commands Executed</h4>
                <div class="debug-commands-list">
        `;
        
        result.debug_results.forEach((cmd, idx) => {
            const cmdClass = cmd.success ? 'success' : 'error';
            html += `
                <div class="debug-command-item ${cmdClass}">
                    <h5>${idx + 1}. ${cmd.command}</h5>
                    <p><strong>Success:</strong> ${cmd.success ? 'Yes' : 'No'}</p>
                    ${cmd.diagnosis ? `<p><strong>Diagnosis:</strong> ${cmd.diagnosis}</p>` : ''}
                    ${cmd.parsed_data && Object.keys(cmd.parsed_data).length > 0 ? `
                        <details>
                            <summary>Parsed Data</summary>
                            <pre>${JSON.stringify(cmd.parsed_data, null, 2)}</pre>
                        </details>
                    ` : ''}
                    <details>
                        <summary>Raw Output (truncated)</summary>
                        <pre class="text-sm">${escapeHtml(cmd.output?.substring(0, 1000) || 'No output')}</pre>
                    </details>
                </div>
            `;
        });
        
        html += '</div></div>';
    }
    
    // Show analysis
    if (result.analysis && Object.keys(result.analysis).length > 0) {
        html += `
            <div class="result-item info">
                <h4><i class="fas fa-search"></i> Analysis</h4>
                <pre>${JSON.stringify(result.analysis, null, 2)}</pre>
            </div>
        `;
    }
    
    // Show recommendations
    if (result.recommendations && result.recommendations.length > 0) {
        html += `
            <div class="result-item warning">
                <h4><i class="fas fa-lightbulb"></i> Recommendations</h4>
                <ul>
                    ${result.recommendations.map(rec => `
                        <li>
                            <strong>${rec.title || 'Action'}:</strong> ${rec.description || rec}
                            ${rec.command ? `<br><code>${rec.command}</code>` : ''}
                        </li>
                    `).join('')}
                </ul>
            </div>
        `;
    }
    
    // Show link to saved session
    if (result.output_file) {
        html += `
            <div class="result-item success">
                <h4><i class="fas fa-save"></i> Session Saved</h4>
                <p>Debug session saved to: <code>${result.output_file}</code></p>
            </div>
        `;
    }
    
    content.innerHTML = html;
    container.classList.remove('hidden');
    container.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/**
 * List stored GICI debug sessions
 */
async function listGiciDebugSessions() {
    try {
        const response = await fetch(`${API_BASE}/gici/debug-sessions`);
        const result = await response.json();
        
        if (result.success && result.sessions.length > 0) {
            displayDebugSessionsList(result.sessions);
        } else {
            showNotification('No debug sessions found', 'info');
        }
    } catch (error) {
        showNotification(`Error listing sessions: ${error.message}`, 'error');
    }
}

/**
 * Display list of debug sessions
 */
function displayDebugSessionsList(sessions) {
    const container = document.getElementById('precheck-results') || createResultsContainer();
    const content = container.querySelector('.result-content') || container;
    
    let html = `
        <div class="result-item">
            <h3><i class="fas fa-history"></i> Stored Debug Sessions</h3>
            <table class="debug-sessions-table">
                <thead>
                    <tr>
                        <th>Device IP</th>
                        <th>GICI Type</th>
                        <th>Timestamp</th>
                        <th>Issues</th>
                        <th>Action</th>
                    </tr>
                </thead>
                <tbody>
    `;
    
    sessions.forEach(session => {
        html += `
            <tr>
                <td>${session.device_ip}</td>
                <td>${session.gici_type}</td>
                <td>${session.timestamp}</td>
                <td>${session.issues_found || 0}</td>
                <td><button onclick="viewDebugSession('${session.filename}')">View</button></td>
            </tr>
        `;
    });
    
    html += '</tbody></table></div>';
    content.innerHTML = html;
    container.classList.remove('hidden');
}

/**
 * View a specific debug session
 */
async function viewDebugSession(sessionId) {
    try {
        const response = await fetch(`${API_BASE}/gici/debug-session/${sessionId}`);
        const result = await response.json();
        
        if (result.success && result.session) {
            displayStoredDebugSession(result.session);
        } else {
            showNotification(result.error || 'Session not found', 'error');
        }
    } catch (error) {
        showNotification(`Error loading session: ${error.message}`, 'error');
    }
}

/**
 * Display stored debug session details
 */
function displayStoredDebugSession(session) {
    const container = document.getElementById('precheck-results') || createResultsContainer();
    const content = container.querySelector('.result-content') || container;
    
    let html = `
        <div class="result-item info">
            <h3><i class="fas fa-file-alt"></i> Debug Session: ${session.device_ip}</h3>
            <p><strong>GICI Type:</strong> ${session.gici_type}</p>
            <p><strong>Timestamp:</strong> ${session.timestamp}</p>
        </div>
    `;
    
    // Show summary
    if (session.summary) {
        html += `
            <div class="result-item ${session.summary.issues_found > 0 ? 'warning' : 'success'}">
                <h4><i class="fas fa-chart-bar"></i> Summary</h4>
                <p>Total Commands: ${session.summary.total_commands}</p>
                <p>Successful: ${session.summary.successful_commands}</p>
                <p>Issues Found: ${session.summary.issues_found}</p>
            </div>
        `;
        
        if (session.summary.recommendations && session.summary.recommendations.length > 0) {
            html += `
                <div class="result-item warning">
                    <h4><i class="fas fa-lightbulb"></i> Recommendations</h4>
                    <ul>
                        ${session.summary.recommendations.map(rec => `<li>${rec}</li>`).join('')}
                    </ul>
                </div>
            `;
        }
    }
    
    // Show individual command results
    if (session.results && session.results.length > 0) {
        html += `<div class="result-item"><h4>Command Results</h4>`;
        session.results.forEach((r, idx) => {
            html += `
                <details>
                    <summary>${idx + 1}. ${r.command} - ${r.success ? 'OK' : 'FAILED'}</summary>
                    <pre>${escapeHtml(r.output?.substring(0, 2000) || 'No output')}</pre>
                    ${r.diagnosis ? `<p><strong>Diagnosis:</strong> ${r.diagnosis}</p>` : ''}
                </details>
            `;
        });
        html += '</div>';
    }
    
    content.innerHTML = html;
    container.classList.remove('hidden');
    container.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/**
 * Helper function to escape HTML
 */
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

/**
 * Toggle raw response visibility (for console output debugging)
 */
function toggleRawResponse(elementId) {
    const element = document.getElementById(elementId);
    if (element) {
        element.classList.toggle('hidden');
        // Update button text
        const btn = element.previousElementSibling;
        if (btn && btn.tagName === 'BUTTON') {
            const isHidden = element.classList.contains('hidden');
            btn.innerHTML = isHidden 
                ? '<i class="fas fa-terminal"></i> Show Console Output'
                : '<i class="fas fa-terminal"></i> Hide Console Output';
        }
    }
}

/**
 * Create a results container if it doesn't exist
 */
function createResultsContainer() {
    const container = document.getElementById('precheck-results');
    if (container) return container;
    
    const newContainer = document.createElement('div');
    newContainer.id = 'precheck-results';
    newContainer.className = 'result-container';
    newContainer.innerHTML = '<div class="result-content"></div>';
    
    const form = document.getElementById('precheck-form');
    if (form) {
        form.parentNode.insertBefore(newContainer, form.nextSibling);
    } else {
        document.querySelector('.section.active')?.appendChild(newContainer);
    }
    
    return newContainer;
}

// Initialize GICI checkbox handler
document.addEventListener('DOMContentLoaded', () => {
    const giciCheckbox = document.getElementById('gici-enabled');
    const giciFields = document.getElementById('gici-fields');
    const consoleTypeSelect = document.getElementById('gici-console-type');
    const telnetFields = document.getElementById('gici-telnet-fields');
    
    if (giciCheckbox && giciFields) {
        giciCheckbox.addEventListener('change', () => {
            giciFields.classList.toggle('hidden', !giciCheckbox.checked);
        });
    }
    
    if (consoleTypeSelect && telnetFields) {
        consoleTypeSelect.addEventListener('change', () => {
            // Show line number field only for telnet
            telnetFields.classList.toggle('hidden', consoleTypeSelect.value !== 'telnet');
            
            // Update port placeholder based on console type
            const portInput = document.getElementById('gici-server-port');
            if (portInput) {
                if (consoleTypeSelect.value === 'telnet') {
                    portInput.placeholder = '23';
                    portInput.value = portInput.value || '23';
                } else {
                    portInput.placeholder = 'Port number for console connect';
                    portInput.value = portInput.value || '3';
                }
            }
        });
    }
});

// ==================== Job History Functions ====================

let jobRefreshInterval = null;
let isJobAutoRefreshEnabled = true;

/**
 * Load jobs from API and render them
 */
async function loadJobs() {
    try {
        const response = await fetch(`${API_BASE}/jobs?limit=10`);
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        const data = await response.json();
        const jobs = data.jobs || [];
        
        // Separate running and completed jobs
        const runningJobs = jobs.filter(j => j.status === 'running' || j.status === 'pending');
        const recentJobs = jobs.filter(j => j.status === 'completed' || j.status === 'failed');
        
        // Render running jobs
        const runningList = document.getElementById('running-jobs-list');
        if (runningList) {
            if (runningJobs.length === 0) {
                runningList.innerHTML = '<p class="no-jobs">No jobs currently running</p>';
            } else {
                runningList.innerHTML = runningJobs.map(renderJobCard).join('');
            }
        }
        
        // Render recent jobs
        const recentList = document.getElementById('recent-jobs-list');
        if (recentList) {
            if (recentJobs.length === 0) {
                recentList.innerHTML = '<p class="no-jobs">No recent jobs</p>';
            } else {
                recentList.innerHTML = recentJobs.slice(0, 5).map(renderJobCard).join('');
            }
        }
        
    } catch (error) {
        console.error('Error loading jobs:', error);
    }
}

/**
 * Render a job card HTML
 */
function renderJobCard(job) {
    const statusClass = job.status || 'pending';
    const statusIcon = {
        'running': 'fa-spinner fa-spin',
        'completed': 'fa-check-circle',
        'failed': 'fa-times-circle',
        'pending': 'fa-clock'
    }[statusClass] || 'fa-clock';
    
    // Format job type for display
    const jobTypeDisplay = (job.job_type || 'Unknown').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
    
    // Format timestamp
    const startTime = job.started_at ? new Date(job.started_at).toLocaleString() : 'N/A';
    
    // Get target device info
    const target = job.input_params?.host || job.input_params?.device_ip || 'Unknown';
    
    // Calculate progress percentage - use job.progress field
    let progressPct = job.progress || 0;
    
    return `
        <div class="job-card ${statusClass}" onclick="showJobDetails('${job.id}')">
            <div class="job-card-header">
                <span class="job-card-id">${job.id}</span>
                <span class="job-card-status ${statusClass}">
                    <i class="fas ${statusIcon}"></i> ${statusClass.toUpperCase()}
                </span>
            </div>
            <div class="job-card-body">
                <div class="job-card-type">${jobTypeDisplay}</div>
                <div class="job-card-target"><i class="fas fa-server"></i> ${target}</div>
                <div class="job-card-time"><i class="fas fa-clock"></i> ${startTime}</div>
            </div>
            ${statusClass === 'running' ? `
            <div class="job-card-progress">
                <div class="job-card-progress-bar" style="width: ${progressPct}%"></div>
            </div>
            ` : ''}
        </div>
    `;
}

/**
 * Show job details in panel
 */
async function showJobDetails(jobId) {
    const panel = document.getElementById('job-details-panel');
    if (!panel) return;
    
    panel.classList.add('visible');
    
    // Show loading state
    panel.innerHTML = `
        <div class="job-details-header">
            <h3>Job Details</h3>
            <button class="close-btn" onclick="hideJobDetails()"><i class="fas fa-times"></i></button>
        </div>
        <div class="job-details-content">
            <div class="loading"><i class="fas fa-spinner fa-spin"></i> Loading...</div>
        </div>
    `;
    
    try {
        const response = await fetch(`${API_BASE}/jobs/${jobId}`);
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        const jobData = await response.json();
        const job = jobData.job || jobData;
        
        const statusClass = job.status || 'pending';
        const statusIcon = {
            'running': 'fa-spinner fa-spin',
            'completed': 'fa-check-circle',
            'failed': 'fa-times-circle',
            'pending': 'fa-clock'
        }[statusClass] || 'fa-clock';
        
        // Format times
        const startTime = job.started_at ? new Date(job.started_at).toLocaleString() : 'N/A';
        const endTime = job.completed_at ? new Date(job.completed_at).toLocaleString() : 'N/A';
        
        // Build info HTML - show progress and message instead of steps
        let stepsHtml = '';
        if (job.progress !== undefined || job.message) {
            stepsHtml = `
                <div class="job-progress-info">
                    <div class="progress-bar-container" style="margin-bottom: 10px;">
                        <div class="progress-bar" style="width: ${job.progress || 0}%; background: var(--primary-color); height: 8px; border-radius: 4px;"></div>
                    </div>
                    <div class="progress-text">${job.progress || 0}% complete</div>
                    ${job.message ? `<div class="job-message" style="margin-top: 10px; padding: 10px; background: var(--surface-color); border-radius: 4px;">${job.message}</div>` : ''}
                </div>
            `;
        } else {
            stepsHtml = '<p class="no-steps">No progress info available</p>';
        }
        
        // Build result HTML
        let resultHtml = '';
        if (job.result) {
            if (typeof job.result === 'object') {
                resultHtml = `<pre class="job-result">${JSON.stringify(job.result, null, 2)}</pre>`;
            } else {
                resultHtml = `<pre class="job-result">${job.result}</pre>`;
            }
        }
        
        // Build error HTML if present
        let errorHtml = '';
        if (job.error) {
            errorHtml = `<div class="job-error" style="background: rgba(231,76,60,0.1); color: var(--error-color); padding: 15px; border-radius: var(--border-radius); margin-bottom: 15px;"><i class="fas fa-exclamation-triangle"></i> ${job.error}</div>`;
        }
        
        panel.innerHTML = `
            <div class="job-details-header">
                <h3>Job ${job.id}</h3>
                <button class="close-btn" onclick="hideJobDetails()"><i class="fas fa-times"></i></button>
            </div>
            <div class="job-details-content">
                ${errorHtml}
                <div class="job-details-info">
                    <div class="info-row">
                        <span class="info-label">Status:</span>
                        <span class="job-card-status ${statusClass}"><i class="fas ${statusIcon}"></i> ${statusClass.toUpperCase()}</span>
                    </div>
                    <div class="info-row">
                        <span class="info-label">Type:</span>
                        <span>${(job.job_type || 'Unknown').replace(/_/g, ' ')}</span>
                    </div>
                    <div class="info-row">
                        <span class="info-label">Target:</span>
                        <span>${job.input_params?.host || job.input_params?.device_ip || 'Unknown'}</span>
                    </div>
                    <div class="info-row">
                        <span class="info-label">Started:</span>
                        <span>${startTime}</span>
                    </div>
                    <div class="info-row">
                        <span class="info-label">Ended:</span>
                        <span>${endTime}</span>
                    </div>
                </div>
                
                <h4>Progress</h4>
                <div class="job-steps-list">
                    ${stepsHtml}
                </div>
                
                ${resultHtml ? `<h4>Result</h4>${resultHtml}` : ''}
            </div>
        `;
        
    } catch (error) {
        panel.innerHTML = `
            <div class="job-details-header">
                <h3>Job Details</h3>
                <button class="close-btn" onclick="hideJobDetails()"><i class="fas fa-times"></i></button>
            </div>
            <div class="job-details-content">
                <div class="error-message"><i class="fas fa-exclamation-triangle"></i> Error loading job: ${error.message}</div>
            </div>
        `;
    }
}

/**
 * Hide job details panel
 */
function hideJobDetails() {
    const panel = document.getElementById('job-details-panel');
    if (panel) {
        panel.classList.remove('visible');
    }
}

/**
 * Toggle job auto-refresh
 */
function toggleJobAutoRefresh() {
    const checkbox = document.getElementById('auto-refresh-jobs');
    isJobAutoRefreshEnabled = checkbox ? checkbox.checked : !isJobAutoRefreshEnabled;
    
    if (isJobAutoRefreshEnabled) {
        startJobRefresh();
    } else {
        stopJobRefresh();
    }
}

/**
 * Start job auto-refresh interval
 */
function startJobRefresh() {
    if (jobRefreshInterval) {
        clearInterval(jobRefreshInterval);
    }
    jobRefreshInterval = setInterval(loadJobs, 5000); // Refresh every 5 seconds
}

/**
 * Stop job auto-refresh interval
 */
function stopJobRefresh() {
    if (jobRefreshInterval) {
        clearInterval(jobRefreshInterval);
        jobRefreshInterval = null;
    }
}

// Initialize job refresh when Jobs section is shown
const originalShowSection = showSection;
showSection = function(sectionId) {
    originalShowSection(sectionId);
    
    if (sectionId === 'jobs') {
        loadJobs();
        if (isJobAutoRefreshEnabled) {
            startJobRefresh();
        }
    } else {
        stopJobRefresh();
    }
};

// Initialize job history controls
document.addEventListener('DOMContentLoaded', () => {
    const refreshBtn = document.getElementById('refresh-jobs-btn');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', loadJobs);
    }
    
    const autoRefreshCheckbox = document.getElementById('auto-refresh-jobs');
    if (autoRefreshCheckbox) {
        autoRefreshCheckbox.addEventListener('change', toggleJobAutoRefresh);
    }
});

// ==================== ESAM Software Package Functions ====================

let selectedEsamPackage = null;

/**
 * Search for software packages from ESAM FTP
 */
async function searchEsamPackages() {
    const deviceType = document.getElementById('esam-device-type').value;
    const targetVersion = document.getElementById('esam-target-version').value;
    const includeDaily = document.getElementById('esam-include-daily').checked;
    
    if (!deviceType || !targetVersion) {
        showNotification('Please select device type and target release', 'warning');
        return;
    }
    
    // Get family from selected option
    const deviceSelect = document.getElementById('esam-device-type');
    const selectedOption = deviceSelect.options[deviceSelect.selectedIndex];
    const family = selectedOption.dataset.family || getShelfFamilyFromDeviceType(deviceType);
    
    const packagesPanel = document.getElementById('esam-packages-panel');
    const packagesList = document.getElementById('esam-packages-list');
    const packagesCount = document.getElementById('esam-packages-count');
    const downloadBtn = document.getElementById('esam-download-btn');
    
    // Show loading state
    packagesList.innerHTML = '<div class="loading"><i class="fas fa-spinner fa-spin"></i> Searching ESAM FTP...</div>';
    packagesPanel.classList.remove('hidden');
    downloadBtn.disabled = true;
    selectedEsamPackage = null;
    
    try {
        const response = await fetch(`${API_BASE}/esam/packages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                device_type: deviceType,
                family: family,
                target_version: targetVersion,
                include_daily: includeDaily
            })
        });
        
        const result = await response.json();
        
        if (!result.success) {
            throw new Error(result.error || 'Failed to search packages');
        }
        
        if (result.packages.length === 0) {
            packagesList.innerHTML = `
                <div class="no-packages" style="text-align: center; padding: 30px; color: var(--text-secondary);">
                    <i class="fas fa-box-open" style="font-size: 2rem; margin-bottom: 10px; display: block;"></i>
                    <p>No packages found for ${deviceType} version ${targetVersion}</p>
                    <p style="font-size: 0.85rem;">Try enabling DAILY builds or selecting a different version.</p>
                </div>
            `;
            packagesCount.textContent = 'No packages found';
            return;
        }
        
        packagesCount.textContent = `Found ${result.count} package(s) - select one to download`;
        
        // Render package list
        packagesList.innerHTML = result.packages.map((pkg, index) => `
            <label class="package-item" data-index="${index}">
                <input type="radio" name="esam-package" value="${index}">
                <div class="package-info">
                    <div class="package-name">${pkg.filename}</div>
                    <div class="package-details">Version ${pkg.version}-${pkg.build_number}</div>
                </div>
                <span class="package-badge ${pkg.is_daily ? 'daily' : 'release'}">
                    ${pkg.is_daily ? 'DAILY' : 'Release'}
                </span>
            </label>
        `).join('');
        
        // Store packages for later use
        packagesList.dataset.packages = JSON.stringify(result.packages);
        
        // Add click handlers
        packagesList.querySelectorAll('.package-item').forEach(item => {
            item.addEventListener('click', () => {
                // Remove selected class from all
                packagesList.querySelectorAll('.package-item').forEach(i => i.classList.remove('selected'));
                // Add to clicked
                item.classList.add('selected');
                // Check the radio
                item.querySelector('input[type="radio"]').checked = true;
                // Store selected package
                const index = parseInt(item.dataset.index);
                const packages = JSON.parse(packagesList.dataset.packages);
                selectedEsamPackage = packages[index];
                // Enable download button
                downloadBtn.disabled = false;
            });
        });
        
    } catch (error) {
        console.error('Error searching ESAM packages:', error);
        packagesList.innerHTML = `
            <div class="error-message" style="color: var(--error-color); padding: 20px; text-align: center;">
                <i class="fas fa-exclamation-triangle"></i> ${error.message}
            </div>
        `;
        showNotification('Failed to search packages: ' + error.message, 'error');
    }
}

/**
 * Download selected ESAM package
 */
async function downloadEsamPackage() {
    if (!selectedEsamPackage) {
        showNotification('Please select a package to download', 'warning');
        return;
    }
    
    const progressPanel = document.getElementById('esam-download-progress');
    const progressBar = document.getElementById('esam-progress-bar');
    const progressText = document.getElementById('esam-progress-text');
    const resultsPanel = document.getElementById('esam-results');
    const downloadBtn = document.getElementById('esam-download-btn');
    
    // Show progress panel
    progressPanel.classList.remove('hidden');
    resultsPanel.classList.add('hidden');
    downloadBtn.disabled = true;
    progressBar.style.width = '5%';
    progressText.textContent = 'Starting download...';
    
    try {
        const response = await fetch(`${API_BASE}/esam/download`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                package_url: selectedEsamPackage.url,
                device_type: selectedEsamPackage.device_type,
                family: selectedEsamPackage.family,
                async: true
            })
        });
        
        const result = await response.json();
        
        if (!result.success && !result.async) {
            throw new Error(result.error || 'Download failed');
        }
        
        // Handle async download (background job)
        if (result.async && result.job_id) {
            progressText.textContent = 'Download running in background...';
            progressBar.style.width = '10%';
            
            // Poll for job status
            const jobId = result.job_id;
            let pollCount = 0;
            const maxPolls = 360; // 30 minutes max (5s interval)
            
            const pollInterval = setInterval(async () => {
                pollCount++;
                
                try {
                    const jobResponse = await fetch(`${API_BASE}/jobs/${jobId}`);
                    const jobData = await jobResponse.json();
                    const job = jobData.job || jobData;
                    
                    if (job.status === 'running' || job.status === 'pending') {
                        // Update progress
                        const progress = job.progress || Math.min(10 + pollCount, 90);
                        progressBar.style.width = `${progress}%`;
                        progressText.textContent = job.message || 'Downloading package...';
                    } else if (job.status === 'completed') {
                        clearInterval(pollInterval);
                        
                        // Download complete
                        progressBar.style.width = '100%';
                        progressText.textContent = 'Download complete!';
                        
                        const downloadResult = job.result || {};
                        
                        // Store downloaded package info for upload to Altiplano
                        downloadedEsamPackage = {
                            ...selectedEsamPackage,
                            local_path: downloadResult.local_path,
                            size_bytes: downloadResult.size_bytes
                        };
                        
                        setTimeout(() => {
                            progressPanel.classList.add('hidden');
                            resultsPanel.classList.remove('hidden');
                            
                            const sizeMB = ((downloadResult.size_bytes || 0) / (1024 * 1024)).toFixed(1);
                            resultsPanel.querySelector('.results-content').innerHTML = `
                                <div class="result-success">
                                    <p><i class="fas fa-check-circle" style="color: var(--success-color);"></i> 
                                       <strong>${selectedEsamPackage.filename}</strong> downloaded successfully!</p>
                                    <table class="result-table" style="margin-top: 15px;">
                                        <tr><th>Local Path:</th><td>${downloadResult.local_path || 'backend/artifacts/software/'}</td></tr>
                                        <tr><th>Size:</th><td>${sizeMB} MB</td></tr>
                                        <tr><th>Version:</th><td>${selectedEsamPackage.version}-${selectedEsamPackage.build_number}</td></tr>
                                        <tr><th>Source:</th><td>${selectedEsamPackage.is_daily ? 'DAILY Build' : 'Release'}</td></tr>
                                    </table>
                                    <p style="margin-top: 15px; color: var(--text-secondary);">
                                        <i class="fas fa-info-circle"></i> You can now upload this package to Altiplano for device software upgrade.
                                    </p>
                                </div>
                            `;
                            
                            showNotification('Package downloaded successfully!', 'success');
                            downloadBtn.disabled = false;
                        }, 500);
                        
                    } else if (job.status === 'failed') {
                        clearInterval(pollInterval);
                        throw new Error(job.error || 'Download job failed');
                    }
                    
                    if (pollCount >= maxPolls) {
                        clearInterval(pollInterval);
                        throw new Error('Download timeout - please check the Jobs section');
                    }
                    
                } catch (pollError) {
                    clearInterval(pollInterval);
                    console.error('Job poll error:', pollError);
                    progressPanel.classList.add('hidden');
                    resultsPanel.classList.remove('hidden');
                    resultsPanel.querySelector('.results-content').innerHTML = `
                        <div class="result-error" style="color: var(--error-color);">
                            <i class="fas fa-times-circle"></i> ${pollError.message}
                        </div>
                    `;
                    showNotification('Download failed: ' + pollError.message, 'error');
                    downloadBtn.disabled = false;
                }
            }, 5000); // Poll every 5 seconds
            
        } else {
            // Synchronous result (shouldn't happen with async=true)
            progressBar.style.width = '100%';
            progressText.textContent = 'Download complete!';
            
            setTimeout(() => {
                progressPanel.classList.add('hidden');
                resultsPanel.classList.remove('hidden');
                
                const sizeMB = (result.size_bytes / (1024 * 1024)).toFixed(1);
                resultsPanel.querySelector('.results-content').innerHTML = `
                    <div class="result-success">
                        <p><i class="fas fa-check-circle" style="color: var(--success-color);"></i> 
                           <strong>${selectedEsamPackage.filename}</strong> downloaded successfully!</p>
                        <table class="result-table" style="margin-top: 15px;">
                            <tr><th>Local Path:</th><td>${result.local_path}</td></tr>
                            <tr><th>Size:</th><td>${sizeMB} MB</td></tr>
                            <tr><th>Version:</th><td>${selectedEsamPackage.version}-${selectedEsamPackage.build_number}</td></tr>
                            <tr><th>Source:</th><td>${selectedEsamPackage.is_daily ? 'DAILY Build' : 'Release'}</td></tr>
                        </table>
                        <p style="margin-top: 15px; color: var(--text-secondary);">
                            <i class="fas fa-info-circle"></i> You can now upload this package to Altiplano for device software upgrade.
                        </p>
                    </div>
                `;
                
                showNotification('Package downloaded successfully!', 'success');
                downloadBtn.disabled = false;
            }, 500);
        }
        
    } catch (error) {
        console.error('Error downloading package:', error);
        progressPanel.classList.add('hidden');
        resultsPanel.classList.remove('hidden');
        resultsPanel.querySelector('.results-content').innerHTML = `
            <div class="result-error" style="color: var(--error-color);">
                <i class="fas fa-times-circle"></i> Download failed: ${error.message}
            </div>
        `;
        showNotification('Download failed: ' + error.message, 'error');
        downloadBtn.disabled = false;
    }
}

// Store downloaded package info for upload
let downloadedEsamPackage = null;

/**
 * Show the upload to Altiplano panel
 */
function showUploadToAltiplanoPanel() {
    const uploadPanel = document.getElementById('esam-upload-panel');
    const resultsPanel = document.getElementById('esam-results');
    
    if (uploadPanel) {
        uploadPanel.classList.remove('hidden');
        resultsPanel.classList.add('hidden');
    }
}

/**
 * Hide the upload to Altiplano panel
 */
function cancelUploadToAltiplano() {
    const uploadPanel = document.getElementById('esam-upload-panel');
    const resultsPanel = document.getElementById('esam-results');
    
    if (uploadPanel) {
        uploadPanel.classList.add('hidden');
        resultsPanel.classList.remove('hidden');
    }
}

/**
 * Upload downloaded software to Altiplano
 */
async function uploadSoftwareToAltiplano() {
    if (!downloadedEsamPackage || !downloadedEsamPackage.local_path) {
        showNotification('No downloaded package available for upload', 'warning');
        return;
    }
    
    const altiplanoUrl = document.getElementById('esam-alt-url')?.value?.trim();
    const username = document.getElementById('esam-alt-username')?.value?.trim();
    const password = document.getElementById('esam-alt-password')?.value;
    const packageName = document.getElementById('esam-package-name')?.value?.trim();
    const createMultiboard = document.getElementById('esam-create-multiboard')?.checked ?? true;
    const headless = document.getElementById('esam-headless')?.checked ?? false;
    
    if (!altiplanoUrl || !username || !password) {
        showNotification('Please fill in Altiplano URL, username, and password', 'warning');
        return;
    }
    
    const uploadPanel = document.getElementById('esam-upload-panel');
    const progressPanel = document.getElementById('esam-upload-progress');
    const progressBar = document.getElementById('esam-upload-bar');
    const progressText = document.getElementById('esam-upload-text');
    const resultsPanel = document.getElementById('esam-upload-results');
    
    // Hide upload form, show progress
    uploadPanel.classList.add('hidden');
    progressPanel.classList.remove('hidden');
    resultsPanel.classList.add('hidden');
    progressBar.style.width = '5%';
    progressText.textContent = 'Starting upload to Altiplano...';
    
    try {
        const response = await fetch(`${API_BASE}/altiplano/upload-software`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                altiplano_url: altiplanoUrl,
                username: username,
                password: password,
                software_files: [downloadedEsamPackage.local_path],
                package_name: packageName || null,
                create_multiboard: createMultiboard,
                headless: headless,
                async: true
            })
        });
        
        const result = await response.json();
        
        if (!result.success && !result.async) {
            throw new Error(result.error || 'Upload failed');
        }
        
        // Handle async upload (background job)
        if (result.async && result.job_id) {
            progressText.textContent = 'Upload running in background...';
            progressBar.style.width = '10%';
            
            // Poll for job status
            const jobId = result.job_id;
            let pollCount = 0;
            const maxPolls = 180; // 15 minutes max (5s interval)
            
            const pollInterval = setInterval(async () => {
                pollCount++;
                
                try {
                    const jobResponse = await fetch(`${API_BASE}/jobs/${jobId}`);
                    const jobData = await jobResponse.json();
                    const job = jobData.job || jobData;
                    
                    if (job.status === 'running' || job.status === 'pending') {
                        // Update progress
                        const progress = job.progress?.percent || Math.min(10 + pollCount * 2, 90);
                        progressBar.style.width = `${progress}%`;
                        progressText.textContent = job.progress?.current_step || 'Uploading to Altiplano...';
                    } else if (job.status === 'completed') {
                        clearInterval(pollInterval);
                        
                        // Upload complete
                        progressBar.style.width = '100%';
                        progressText.textContent = 'Upload complete!';
                        
                        const uploadResult = job.result || {};
                        
                        setTimeout(() => {
                            progressPanel.classList.add('hidden');
                            resultsPanel.classList.remove('hidden');
                            
                            resultsPanel.querySelector('.results-content').innerHTML = `
                                <div class="result-success">
                                    <p><i class="fas fa-check-circle" style="color: var(--success-color);"></i> 
                                       Software uploaded to Altiplano successfully!</p>
                                    <table class="result-table" style="margin-top: 15px;">
                                        <tr><th>Imported Software:</th><td>${(uploadResult.imported_software || []).join(', ') || 'N/A'}</td></tr>
                                        ${uploadResult.multiboard_package ? `<tr><th>Multi-Board Package:</th><td>${uploadResult.multiboard_package}</td></tr>` : ''}
                                    </table>
                                    <p style="margin-top: 15px; color: var(--text-secondary);">
                                        <i class="fas fa-info-circle"></i> The software is now available in Altiplano for device upgrades.
                                    </p>
                                </div>
                            `;
                            
                            showNotification('Software uploaded to Altiplano successfully!', 'success');
                        }, 500);
                        
                    } else if (job.status === 'failed') {
                        clearInterval(pollInterval);
                        throw new Error(job.error || 'Upload job failed');
                    }
                    
                    if (pollCount >= maxPolls) {
                        clearInterval(pollInterval);
                        throw new Error('Upload timeout - please check the Jobs section');
                    }
                    
                } catch (pollError) {
                    clearInterval(pollInterval);
                    console.error('Job poll error:', pollError);
                    progressPanel.classList.add('hidden');
                    resultsPanel.classList.remove('hidden');
                    resultsPanel.querySelector('.results-content').innerHTML = `
                        <div class="result-error" style="color: var(--error-color);">
                            <i class="fas fa-times-circle"></i> Upload failed: ${pollError.message}
                        </div>
                    `;
                    showNotification('Upload failed: ' + pollError.message, 'error');
                }
            }, 5000);
        }
        
    } catch (error) {
        console.error('Error uploading to Altiplano:', error);
        progressPanel.classList.add('hidden');
        resultsPanel.classList.remove('hidden');
        resultsPanel.querySelector('.results-content').innerHTML = `
            <div class="result-error" style="color: var(--error-color);">
                <i class="fas fa-times-circle"></i> Upload failed: ${error.message}
            </div>
        `;
        showNotification('Upload failed: ' + error.message, 'error');
    }
}

// Initialize ESAM event listeners
document.addEventListener('DOMContentLoaded', () => {
    const searchBtn = document.getElementById('esam-search-btn');
    if (searchBtn) {
        searchBtn.addEventListener('click', searchEsamPackages);
    }
    
    const downloadBtn = document.getElementById('esam-download-btn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', downloadEsamPackage);
    }
    
    // Upload to Altiplano buttons
    const uploadAltiplanoBtn = document.getElementById('esam-upload-altiplano-btn');
    if (uploadAltiplanoBtn) {
        uploadAltiplanoBtn.addEventListener('click', showUploadToAltiplanoPanel);
    }
    
    const cancelUploadBtn = document.getElementById('esam-cancel-upload-btn');
    if (cancelUploadBtn) {
        cancelUploadBtn.addEventListener('click', cancelUploadToAltiplano);
    }
    
    const startUploadBtn = document.getElementById('esam-start-upload-btn');
    if (startUploadBtn) {
        startUploadBtn.addEventListener('click', uploadSoftwareToAltiplano);
    }
});
