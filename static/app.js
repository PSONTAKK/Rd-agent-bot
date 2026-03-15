/**
 * Rd-agent-bot — Frontend Application
 * Handles PDF upload, result rendering, and UI interactions.
 */

// --- State ---
let currentResult = null;
let currentTaskId = null;

// --- DOM Elements ---
const uploadZone = document.getElementById('upload-zone');
const fileInput = document.getElementById('file-input');
const progressContainer = document.getElementById('progress-container');
const progressText = document.getElementById('progress-text');
const progressFill = document.getElementById('progress-fill');
const uploadSection = document.getElementById('upload-section');
const resultsSection = document.getElementById('results-section');

// --- Initialize ---
document.addEventListener('DOMContentLoaded', () => {
    setupUpload();
    setupActions();
    setupModals();
    setupViewToggle();
});

// ============================================
//  Upload Handling
// ============================================

function setupUpload() {
    // Click to upload
    uploadZone.addEventListener('click', () => fileInput.click());
    
    // File input change
    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFile(e.target.files[0]);
        }
    });
    
    // Drag and drop
    uploadZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadZone.classList.add('dragover');
    });
    
    uploadZone.addEventListener('dragleave', () => {
        uploadZone.classList.remove('dragover');
    });
    
    uploadZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadZone.classList.remove('dragover');
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFile(files[0]);
        }
    });
}

async function handleFile(file) {
    // Validate
    if (!file.name.toLowerCase().endsWith('.pdf')) {
        showToast('⚠️ Please upload a PDF file');
        return;
    }
    
    // Show progress
    uploadZone.style.display = 'none';
    progressContainer.style.display = 'block';
    progressText.textContent = `Processing ${file.name}...`;
    progressFill.style.width = '30%';
    
    try {
        // Upload
        const formData = new FormData();
        formData.append('file', file);
        
        progressFill.style.width = '60%';
        progressText.textContent = 'Extracting data...';
        
        const response = await fetch('http://localhost:8001/api/upload', {
            method: 'POST',
            body: formData,
        });
        
        progressFill.style.width = '90%';
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Upload failed');
        }
        
        const result = await response.json();
        progressFill.style.width = '100%';
        progressText.textContent = 'Done!';
        
        // Store result
        currentResult = result;
        currentTaskId = result.task_id;
        
        // Show results after brief delay
        setTimeout(() => {
            showResults(result);
        }, 500);
        
    } catch (error) {
        progressContainer.style.display = 'none';
        uploadZone.style.display = 'block';
        showToast(`❌ ${error.message}`);
        console.error('Upload error:', error);
    }
    
    // Reset file input
    fileInput.value = '';
}

// ============================================
//  Results Rendering
// ============================================

function showResults(result) {
    // Hide upload, show results
    uploadSection.style.display = 'none';
    resultsSection.style.display = 'block';
    
    const data = result.data;
    if (!data) {
        showToast('❌ No data in response');
        return;
    }
    
    // Update stats
    document.getElementById('stat-records').textContent = data.total_records || 0;
    document.getElementById('stat-time').textContent = `${Math.round(data.processing_time_ms || 0)}ms`;
    document.getElementById('stat-status').textContent = result.status === 'completed' ? '✓ Done' : '✗ Failed';
    document.getElementById('stat-issues').textContent = (data.issues || []).length;
    
    // Update status styling
    const statusEl = document.getElementById('stat-status');
    if (result.status === 'completed') {
        statusEl.style.color = '#10b981';
    } else {
        statusEl.style.color = '#ef4444';
    }
    
    // Render table
    renderTable(data.records || []);
    
    // Render JSON
    renderJSON(data.records || []);
    
    // Show issues if any
    if (data.issues && data.issues.length > 0) {
        showToast(`⚠️ ${data.issues.length} issue(s) found during extraction`);
    }
}

function renderTable(records) {
    const tbody = document.getElementById('table-body');
    tbody.innerHTML = '';
    
    if (records.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" style="text-align: center; padding: 40px; color: var(--text-muted);">
                    No records found in the PDF
                </td>
            </tr>`;
        return;
    }
    
    records.forEach(record => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${record.sr_no}</td>
            <td style="font-family: monospace; font-size: 0.82rem;">${record.account_no}</td>
            <td style="max-width: 200px; white-space: normal;">${record.account_name}</td>
            <td class="amount">₹${formatAmount(record.amount_inr)}</td>
            <td>${record.months_paid_upto}</td>
            <td class="${record.installment_due_date ? '' : 'null-val'}">${record.installment_due_date || 'null'}</td>
        `;
        tbody.appendChild(tr);
    });
}

function renderJSON(records) {
    const jsonOutput = document.getElementById('json-output');
    jsonOutput.textContent = JSON.stringify(records, null, 2);
}

function formatAmount(amount) {
    return new Intl.NumberFormat('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).format(amount);
}

// ============================================
//  Actions
// ============================================

function setupActions() {
    // Download JSON
    document.getElementById('btn-download').addEventListener('click', () => {
        if (!currentResult || !currentResult.data) return;
        
        const records = currentResult.data.records || [];
        const blob = new Blob([JSON.stringify(records, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `extraction_${currentTaskId || 'result'}.json`;
        a.click();
        URL.revokeObjectURL(url);
        showToast('✅ JSON downloaded!');
    });
    
    // Copy JSON
    document.getElementById('btn-copy').addEventListener('click', async () => {
        if (!currentResult || !currentResult.data) return;
        
        const records = currentResult.data.records || [];
        const text = JSON.stringify(records, null, 2);
        
        try {
            await navigator.clipboard.writeText(text);
            showToast('✅ JSON copied to clipboard!');
        } catch {
            // Fallback
            const textarea = document.createElement('textarea');
            textarea.value = text;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
            showToast('✅ JSON copied!');
        }
    });
    
    // New Upload
    document.getElementById('btn-new-upload').addEventListener('click', () => {
        resultsSection.style.display = 'none';
        uploadSection.style.display = 'flex';
        uploadZone.style.display = 'block';
        progressContainer.style.display = 'none';
        progressFill.style.width = '0%';
        currentResult = null;
        currentTaskId = null;
    });
}

// ============================================
//  View Toggle
// ============================================

function setupViewToggle() {
    const tableView = document.getElementById('table-view');
    const jsonView = document.getElementById('json-view');
    const btnTable = document.getElementById('btn-table-view');
    const btnJson = document.getElementById('btn-json-view');
    
    btnTable.addEventListener('click', () => {
        tableView.style.display = 'block';
        jsonView.style.display = 'none';
        btnTable.classList.add('active');
        btnJson.classList.remove('active');
    });
    
    btnJson.addEventListener('click', () => {
        tableView.style.display = 'none';
        jsonView.style.display = 'block';
        btnJson.classList.add('active');
        btnTable.classList.remove('active');
    });
}

// ============================================
//  Modals
// ============================================

function setupModals() {
    // Agents modal
    document.getElementById('btn-agents').addEventListener('click', () => loadAgents());
    document.getElementById('close-agents').addEventListener('click', () => {
        document.getElementById('agents-modal').style.display = 'none';
    });
    
    // History modal
    document.getElementById('btn-history').addEventListener('click', () => loadHistory());
    document.getElementById('close-history').addEventListener('click', () => {
        document.getElementById('history-modal').style.display = 'none';
    });
    
    // Close on overlay click
    document.querySelectorAll('.modal-overlay').forEach(overlay => {
        overlay.addEventListener('click', (e) => {
            if (e.target === overlay) {
                overlay.style.display = 'none';
            }
        });
    });
}

async function loadAgents() {
    const modal = document.getElementById('agents-modal');
    const list = document.getElementById('agents-list');
    
    try {
        const res = await fetch('/api/agents');
        const data = await res.json();
        
        if (data.agents.length === 0) {
            list.innerHTML = '<div class="empty-state">No agents registered</div>';
        } else {
            list.innerHTML = data.agents.map(agent => `
                <div class="agent-card">
                    <h4>
                        ${agent.name}
                        <span class="agent-badge">v${agent.version || '1.0'}</span>
                    </h4>
                    <p>${agent.description || 'No description'}</p>
                    <p style="margin-top: 6px; font-size: 0.75rem; color: var(--text-muted);">
                        Status: <span style="color: ${agent.status === 'pending' ? 'var(--accent-success)' : 'var(--accent-warning)'}">
                            ${agent.status === 'pending' ? 'Ready' : agent.status}
                        </span>
                    </p>
                </div>
            `).join('');
        }
    } catch (e) {
        list.innerHTML = '<div class="empty-state">Failed to load agents</div>';
    }
    
    modal.style.display = 'flex';
}

async function loadHistory() {
    const modal = document.getElementById('history-modal');
    const list = document.getElementById('history-list');
    
    try {
        const res = await fetch('/api/tasks');
        const data = await res.json();
        
        if (!data.tasks || data.tasks.length === 0) {
            list.innerHTML = '<div class="empty-state">No extraction history yet</div>';
        } else {
            list.innerHTML = data.tasks.map(task => `
                <div class="history-item">
                    <div>
                        <div class="file-name">${task.source_file || 'Unknown file'}</div>
                        <div class="file-meta">${formatDate(task.created_at)} • ${task.agent_name}</div>
                    </div>
                    <span class="status-badge ${task.status}">${task.status}</span>
                </div>
            `).join('');
        }
    } catch (e) {
        list.innerHTML = '<div class="empty-state">Failed to load history</div>';
    }
    
    modal.style.display = 'flex';
}

// ============================================
//  Utilities
// ============================================

function showToast(message) {
    const toast = document.getElementById('toast');
    const toastMsg = document.getElementById('toast-message');
    toastMsg.textContent = message;
    toast.style.display = 'block';
    toast.style.animation = 'none';
    toast.offsetHeight; // trigger reflow
    toast.style.animation = 'toastIn 0.3s ease-out forwards';
    
    setTimeout(() => {
        toast.style.display = 'none';
    }, 3000);
}

function formatDate(dateStr) {
    if (!dateStr) return '';
    try {
        const d = new Date(dateStr);
        return d.toLocaleDateString('en-IN', {
            day: '2-digit',
            month: 'short',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
        });
    } catch {
        return dateStr;
    }
}
