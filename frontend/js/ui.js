// Merge Empire — UI Module
// Handles auth screens, panels, HUD, and all UI interactions

import { apiPostAuth, apiGetAuth, showToast } from './api.js';
import { gameInit } from './game.js';

// Read API_BASE from meta tag (same logic as api.js), fallback to /api
const API_BASE = (() => {
    const meta = document.querySelector('meta[name="api-base"]');
    return meta ? meta.getAttribute('content') : '/api';
})();

let currentScreen = 'loading';
let currentUser = null;

document.addEventListener('DOMContentLoaded', () => {
    initializeUI();
});

function initializeUI() {
    // Check for existing auth token
    const token = localStorage.getItem('access_token');
    if (token) {
        // Validate token by fetching user profile
        validateTokenAndEnterGame(token);
    } else {
        showScreen('auth');
    }

    // Set up auth form handlers
    setupAuthForms();
    setupPanelToggles();
    setupSettings();
    setupModals();
}

async function validateTokenAndEnterGame(token) {
    try {
        const user = await apiGetAuth('/auth/me');
        currentUser = user;
        showScreen('game');
    } catch (error) {
        // Token invalid, clear and show auth
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        showScreen('auth');
    }
}

function showScreen(screenName) {
    // Hide all screens
    document.querySelectorAll('.screen').forEach(el => el.classList.remove('active'));

    // Show target screen
    const screen = document.getElementById(`screen-${screenName}`);
    if (screen) {
        screen.classList.add('active');
        currentScreen = screenName;
    }

    if (screenName === 'game') {
        // Initialize Phaser game
        if (typeof gameInit === 'function') {
            gameInit();
        }
    }
}

function setupAuthForms() {
    // Login form
    const loginForm = document.getElementById('form-login');
    if (loginForm) {
        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const formData = new FormData(loginForm);
            const username = formData.get('username');
            const password = formData.get('password');

            try {
                const response = await fetch(`${API_BASE}/auth/login`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: new URLSearchParams({ username, password })
                });

                if (response.ok) {
                    const data = await response.json();
                    localStorage.setItem('access_token', data.access_token);
                    localStorage.setItem('refresh_token', data.refresh_token);
                    showToast('Login successful!', 'success');
                    validateTokenAndEnterGame(data.access_token);
                } else {
                    const error = await response.json();
                    showToast(error.detail || 'Login failed', 'error');
                }
            } catch (err) {
                showToast('Network error', 'error');
            }
        });
    }

    // Register form
    const registerForm = document.getElementById('form-register');
    if (registerForm) {
        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const formData = new FormData(registerForm);
            const username = formData.get('username');
            const email = formData.get('email');
            const password = formData.get('password');
            const confirmPassword = formData.get('confirm_password');

            if (password !== confirmPassword) {
                showToast('Passwords do not match', 'error');
                return;
            }

            if (password.length < 8) {
                showToast('Password must be at least 8 characters', 'error');
                return;
            }

            try {
                const response = await fetch(`${API_BASE}/auth/register`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, email, password })
                });

                if (response.ok) {
                    const data = await response.json();
                    localStorage.setItem('access_token', data.access_token);
                    localStorage.setItem('refresh_token', data.refresh_token);
                    showToast('Registration successful!', 'success');
                    validateTokenAndEnterGame(data.access_token);
                } else {
                    const error = await response.json();
                    showToast(error.detail || 'Registration failed', 'error');
                }
            } catch (err) {
                showToast('Network error', 'error');
            }
        });
    }

    // Toggle between login/register
    const toggleLinks = document.querySelectorAll('.auth-toggle-link');
    toggleLinks.forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const target = link.dataset.target;
            document.querySelectorAll('.auth-form').forEach(f => f.classList.remove('active'));
            document.getElementById(`form-${target}`).classList.add('active');
        });
    });

    // Logout button
    const logoutBtn = document.getElementById('logout-btn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            currentUser = null;
            showScreen('auth');
        });
    }
}

function setupPanelToggles() {
    // Panel toggle buttons
    document.querySelectorAll('[data-panel]').forEach(btn => {
        btn.addEventListener('click', () => {
            const panelId = btn.dataset.panel;
            togglePanel(panelId);
        });
    });

    // Close buttons
    document.querySelectorAll('.panel-close').forEach(btn => {
        btn.addEventListener('click', () => {
            const panel = btn.closest('.ui-panel');
            if (panel) panel.classList.remove('open');
        });
    });

    // Click outside to close (for mobile)
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.ui-panel') && !e.target.closest('[data-panel]')) {
            document.querySelectorAll('.ui-panel.open').forEach(p => p.classList.remove('open'));
        }
    });
}

function togglePanel(panelId) {
    const panel = document.getElementById(`panel-${panelId}`);
    if (!panel) return;

    const isOpen = panel.classList.contains('open');

    // Close all other panels
    document.querySelectorAll('.ui-panel.open').forEach(p => p.classList.remove('open'));

    if (!isOpen) {
        panel.classList.add('open');
        loadPanelContent(panelId);
    }
}

async function loadPanelContent(panelId) {
    const contentEl = document.getElementById(`panel-${panelId}-content`);
    if (!contentEl) return;

    contentEl.innerHTML = '<div class="spinner"></div>';

    try {
        switch (panelId) {
            case 'shop':
                await loadShopPanel(contentEl);
                break;
            case 'upgrades':
                await loadUpgradesPanel(contentEl);
                break;
            case 'missions':
                await loadMissionsPanel(contentEl);
                break;
            case 'achievements':
                await loadAchievementsPanel(contentEl);
                break;
            case 'friends':
                await loadFriendsPanel(contentEl);
                break;
            case 'leaderboard':
                await loadLeaderboardPanel(contentEl);
                break;
            case 'settings':
                loadSettingsPanel(contentEl);
                break;
            case 'profile':
                await loadProfilePanel(contentEl);
                break;
        }
    } catch (error) {
        contentEl.innerHTML = `<div class="error">Failed to load: ${error.message}</div>`;
    }
}

async function loadShopPanel(el) {
    const catalog = await apiGetAuth('/building/catalog');
    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Buildings Shop</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="resources-bar">
                <div class="resource-item"><span id="shop-gold">0</span> Gold</div>
            </div>
            <div class="shop-grid">
                ${catalog.map(b => `
                    <div class="shop-item" onclick="buyBuilding('${b.id}')">
                        <div class="shop-item-name">${b.name || b.id.replace('_', ' ')}</div>
                        <div class="shop-item-desc">${b.description || ''}</div>
                        <div class="shop-item-stats">
                            <span>Cost: <strong>${b.base_cost}</strong> Gold</span>
                            <span>Produces: <strong>${b.base_production}</strong> ${b.resource_type}/s</span>
                        </div>
                        <button class="btn btn-block">Build</button>
                    </div>
                `).join('')}
            </div>
        </div>
    `;
    updateShopGold();
}

function updateShopGold() {
    const goldEl = document.getElementById('shop-gold');
    const goldCount = document.getElementById('gold-count');
    if (goldEl && goldCount) goldEl.textContent = goldCount.textContent;
}

window.buyBuilding = async function(type) {
    try {
        if (window.gameScene && window.gameScene.buyBuildingFromMenu) {
            window.gameScene.buyBuildingFromMenu(type);
        } else {
            const result = await apiPostAuth('/building/buy', { building_type: type });
            if (result.building) {
                showToast(`Built ${type.replace('_', ' ')}!`, 'success');
                updateResources();
                if (window.gameScene) window.gameScene.updateResources();
            }
        }
    } catch (error) {
        showToast('Purchase failed: ' + error.message, 'error');
    }
};

async function loadUpgradesPanel(el) {
    const upgrades = await apiGetAuth('/upgrade/catalog');
    const state = await apiGetAuth('/game_state/sync');
    const owned = state.upgrades || {};

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Upgrades</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="resources-bar">
                <div class="resource-item"><span id="upgrade-gold">0</span> Gold</div>
            </div>
            <div class="upgrades-list">
                ${upgrades.map(u => `
                    <div class="upgrade-item ${owned[u.id] ? 'owned' : ''}" data-id="${u.id}">
                        <div class="upgrade-info">
                            <div class="upgrade-name">${u.name}</div>
                            <div class="upgrade-desc">${u.description}</div>
                            <div class="upgrade-effect">Effect: ${u.effect_type} ${u.effect_value}x</div>
                        </div>
                        <div class="upgrade-cost">
                            <span>${owned[u.id] ? 'Owned' : u.base_cost + ' Gold'}</span>
                            ${!owned[u.id] ? `<button class="btn btn-small" onclick="buyUpgrade(${u.id})">Buy</button>` : ''}
                        </div>
                    </div>
                `).join('')}
            </div>
        </div>
    `;
    updateUpgradeGold();
}

function updateUpgradeGold() {
    const goldEl = document.getElementById('upgrade-gold');
    const goldCount = document.getElementById('gold-count');
    if (goldEl && goldCount) goldEl.textContent = goldCount.textContent;
}

window.buyUpgrade = async function(id) {
    try {
        const result = await apiPostAuth('/upgrade/buy', { upgrade_id: id });
        if (result.upgrade_id) {
            showToast('Upgrade purchased!', 'success');
            updateResources();
            loadPanelContent('upgrades');
        }
    } catch (error) {
        showToast('Purchase failed: ' + error.message, 'error');
    }
};

async function loadMissionsPanel(el) {
    const [catalog, myMissions] = await Promise.all([
        apiGetAuth('/mission/catalog'),
        apiGetAuth('/mission/my')
    ]);

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Missions</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="mission-tabs">
                <button class="tab-btn active" data-type="daily">Daily</button>
                <button class="tab-btn" data-type="weekly">Weekly</button>
            </div>
            <div id="missions-list">
                ${renderMissions(catalog, myMissions, 'daily')}
            </div>
        </div>
    `;

    // Tab switching
    el.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            el.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const type = btn.dataset.type;
            document.getElementById('missions-list').innerHTML = renderMissions(catalog, myMissions, type);
        });
    });
}

function renderMissions(catalog, myMissions, type) {
    const missions = catalog.filter(m => m.mission_type === type);
    return missions.map(m => {
        const progress = myMissions[m.id] || { progress: 0, completed: false, claimed: false };
        const pct = Math.min(100, (progress.progress / m.target_value) * 100);
        return `
            <div class="mission-item ${progress.completed ? 'completed' : ''} ${progress.claimed ? 'claimed' : ''}">
                <div class="mission-info">
                    <div class="mission-name">${m.name}</div>
                    <div class="mission-desc">${m.description}</div>
                    <div class="mission-progress">
                        <div class="progress-bar"><div class="progress-fill" style="width: ${pct}%"></div></div>
                        <span>${progress.progress}/${m.target_value}</span>
                    </div>
                </div>
                <div class="mission-reward">
                    <span>${m.reward_value?.gold || 0} Gold</span>
                    ${progress.completed && !progress.claimed ?
                        `<button class="btn btn-small" onclick="completeMission('${m.id}')">Claim</button>` :
                        progress.claimed ? '<span class="claimed">Claimed</span>' : ''}
                </div>
            </div>
        `;
    }).join('');
}

window.completeMission = async function(id) {
    try {
        const result = await apiPostAuth('/mission/complete', { mission_id: id });
        if (result.reward_granted) {
            showToast(`Mission complete! +${result.reward_granted.gold} Gold`, 'success');
            updateResources();
            loadPanelContent('missions');
        }
    } catch (error) {
        showToast('Failed to claim: ' + error.message, 'error');
    }
};

async function loadAchievementsPanel(el) {
    const [catalog, myAchievements] = await Promise.all([
        apiGetAuth('/achievement/catalog'),
        apiGetAuth('/achievement/my')
    ]);

    const claimed = new Set(myAchievements.map(a => a.id));

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Achievements</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="achievements-grid">
                ${catalog.map(a => `
                    <div class="achievement-card ${claimed.has(a.id) ? 'claimed' : ''}" data-id="${a.id}">
                        <div class="achievement-icon">🏆</div>
                        <div class="achievement-name">${a.name}</div>
                        <div class="achievement-desc">${a.description}</div>
                        <div class="achievement-reward">Reward: ${a.reward_value?.gold || 0} Gold</div>
                        ${!claimed.has(a.id) ? `<button class="btn btn-small" onclick="claimAchievement('${a.id}')">Claim</button>` : '<span class="claimed">Claimed</span>'}
                    </div>
                `).join('')}
            </div>
        </div>
    `;
}

window.claimAchievement = async function(id) {
    try {
        const result = await apiPostAuth('/achievement/claim', { achievement_id: id });
        if (result.reward_granted) {
            showToast(`Achievement unlocked! +${result.reward_granted.gold} Gold`, 'success');
            updateResources();
            loadPanelContent('achievements');
        }
    } catch (error) {
        showToast('Failed to claim: ' + error.message, 'error');
    }
};

async function loadFriendsPanel(el) {
    const data = await apiGetAuth('/friend/list');

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Friends</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="friends-section">
                <h4>Add Friend</h4>
                <div class="input-group">
                    <input type="text" id="friend-username" placeholder="Username" minlength="3" maxlength="50">
                    <button class="btn" onclick="sendFriendRequest()">Send Request</button>
                </div>
            </div>

            <div class="friends-section">
                <h4>Pending Requests</h4>
                <div id="pending-requests">
                    ${data.pending_requests.length === 0 ? '<p class="empty">No pending requests</p>' : data.pending_requests.map(r => `
                        <div class="friend-request">
                            <span>${r.username}</span>
                            <div>
                                <button class="btn btn-small btn-success" onclick="acceptFriendRequest('${r.request_id}')">Accept</button>
                                <button class="btn btn-small btn-danger" onclick="rejectFriendRequest('${r.request_id}')">Reject</button>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>

            <div class="friends-section">
                <h4>Friends (${data.friends.length})</h4>
                <div id="friends-list">
                    ${data.friends.length === 0 ? '<p class="empty">No friends yet</p>' : data.friends.map(f => `
                        <div class="friend-item">
                            <span>${f.username}</span>
                            <button class="btn btn-small btn-danger" onclick="removeFriend('${f.user_id}')">Remove</button>
                        </div>
                    `).join('')}
                </div>
            </div>
        </div>
    `;
}

window.sendFriendRequest = async function() {
    const input = document.getElementById('friend-username');
    const username = input.value.trim();
    if (!username) return;

    try {
        await apiPostAuth('/friend/request', { target_username: username });
        showToast('Friend request sent!', 'success');
        input.value = '';
        loadPanelContent('friends');
    } catch (error) {
        showToast('Failed: ' + error.message, 'error');
    }
};

window.acceptFriendRequest = async function(requestId) {
    try {
        await apiPostAuth(`/friend/accept/${requestId}`, {});
        showToast('Friend request accepted!', 'success');
        loadPanelContent('friends');
    } catch (error) {
        showToast('Failed: ' + error.message, 'error');
    }
};

window.rejectFriendRequest = async function(requestId) {
    try {
        await fetch(`${API_BASE}/friend/${requestId}`, {
            method: 'DELETE',
            headers: { ...(await getAuthHeaders()) }
        });
        showToast('Request rejected', 'success');
        loadPanelContent('friends');
    } catch (error) {
        showToast('Failed: ' + error.message, 'error');
    }
};

window.removeFriend = async function(userId) {
    try {
        await fetch(`${API_BASE}/friend/${userId}`, {
            method: 'DELETE',
            headers: { ...(await getAuthHeaders()) }
        });
        showToast('Friend removed', 'success');
        loadPanelContent('friends');
    } catch (error) {
        showToast('Failed: ' + error.message, 'error');
    }
};

async function loadLeaderboardPanel(el) {
    const [global, friends] = await Promise.all([
        apiGetAuth('/leaderboard/global'),
        apiGetAuth('/leaderboard/friends')
    ]);

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Leaderboard</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="leaderboard-tabs">
                <button class="tab-btn active" data-type="global">Global</button>
                <button class="tab-btn" data-type="friends">Friends</button>
            </div>
            <div id="leaderboard-list">
                ${renderLeaderboard(global)}
            </div>
        </div>
    `;

    el.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            el.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const type = btn.dataset.type;
            document.getElementById('leaderboard-list').innerHTML = renderLeaderboard(type === 'global' ? global : friends);
        });
    });
}

function renderLeaderboard(data) {
    if (!data || data.length === 0) return '<p class="empty">No rankings yet</p>';

    return `
        <table class="leaderboard-table">
            <thead>
                <tr><th>Rank</th><th>Player</th><th>Gold</th></tr>
            </thead>
            <tbody>
                ${data.slice(0, 100).map((entry, i) => `
                    <tr class="${entry.user_id === currentUser?.id ? 'me' : ''}">
                        <td>${i + 1}</td>
                        <td>${entry.username}${entry.user_id === currentUser?.id ? ' (You)' : ''}</td>
                        <td>${formatNumber(entry.gold || 0)}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

function loadSettingsPanel(el) {
    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Settings</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="setting-group">
                <h4>Audio</h4>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-audio" checked>
                    <span>Enable Sound</span>
                </label>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-music">
                    <span>Enable Music</span>
                </label>
            </div>
            <div class="setting-group">
                <h4>Graphics</h4>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-particles" checked>
                    <span>Particle Effects</span>
                </label>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-animations" checked>
                    <span>Animations</span>
                </label>
            </div>
            <div class="setting-group">
                <h4>Gameplay</h4>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-auto-merge">
                    <span>Auto Merge</span>
                </label>
                <label class="setting-toggle">
                    <input type="checkbox" id="setting-offline-notify" checked>
                    <span>Offline Progress Notification</span>
                </label>
            </div>
            <div class="setting-group">
                <h4>Account</h4>
                <button class="btn btn-danger" onclick="confirmDeleteAccount()">Delete Account</button>
            </div>
        </div>
    `;
}

async function loadProfilePanel(el) {
    if (!currentUser) return;
    const state = await apiGetAuth('/game_state/sync');

    el.innerHTML = `
        <div class="panel-header">
            <h3 class="panel-title">Profile</h3>
            <button class="panel-close">&times;</button>
        </div>
        <div class="panel-content">
            <div class="profile-header">
                <div class="profile-avatar">${currentUser.username.charAt(0).toUpperCase()}</div>
                <div class="profile-name">${currentUser.username}</div>
                <div class="profile-email">${currentUser.email}</div>
            </div>
            <div class="profile-stats">
                <div class="stat"><span>${state.buildings?.length || 0}</span> Buildings</div>
                <div class="stat"><span>${formatNumber(state.total_resources?.gold || 0)}</span> Gold</div>
                <div class="stat"><span>${formatNumber(state.total_resources?.gems || 0)}</span> Gems</div>
                <div class="stat"><span>${state.version || 1}</span> Saves</div>
            </div>
        </div>
    `;
}

function setupSettings() {
    // Settings are loaded dynamically in loadSettingsPanel
}

function setupModals() {
    // Offline modal close
    const closeOffline = document.getElementById('close-offline-modal');
    if (closeOffline) {
        closeOffline.addEventListener('click', () => {
            document.getElementById('offline-modal').classList.remove('show');
        });
    }

    const closeOfflineBtn = document.getElementById('close-offline-modal-btn');
    if (closeOfflineBtn) {
        closeOfflineBtn.addEventListener('click', () => {
            document.getElementById('offline-modal').classList.remove('show');
        });
    }

    // Build menu close on outside click
    document.addEventListener('click', (e) => {
        const menu = document.getElementById('build-menu');
        if (menu && menu.style.display === 'block' && !e.target.closest('#build-menu') && !e.target.closest('.tile')) {
            menu.style.display = 'none';
        }
    });
}

function updateResources() {
    apiGetAuth('/game_state/sync').then(state => {
        if (state.total_resources) {
            const goldEl = document.getElementById('gold-count');
            const gemEl = document.getElementById('gem-count');
            if (goldEl) goldEl.textContent = formatNumber(state.total_resources.gold || 0);
            if (gemEl) gemEl.textContent = formatNumber(state.total_resources.gems || 0);
        }
    });
}

function formatNumber(num) {
    if (num >= 1e9) return (num / 1e9).toFixed(2) + 'B';
    if (num >= 1e6) return (num / 1e6).toFixed(2) + 'M';
    if (num >= 1e3) return (num / 1e3).toFixed(1) + 'K';
    return Math.floor(num).toString();
}

async function getAuthHeaders() {
    const token = localStorage.getItem('access_token');
    return token ? { Authorization: `Bearer ${token}` } : {};
}

// Expose globally
window.updateResources = updateResources;
window.formatNumber = formatNumber;