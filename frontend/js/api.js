// API client for Merge Empire backend
// Handles auth, WS, retries, backoff, and correlation IDs

// Base URL from environment (set by server-side rendering or meta tag)
const API_BASE = (() => {
    const meta = document.querySelector('meta[name="api-base"]');
    return meta ? meta.getAttribute('content') : '/api';
})();

const WS_BASE = (() => {
    const meta = document.querySelector('meta[name="ws-base"]');
    if (meta) return meta.getAttribute('content');

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    return `${protocol}//${host}/ws`;
})();

// Correlation ID generation
let correlationId = crypto.randomUUID();

function setCorrelationId(id) {
    correlationId = id;
}

function getCorrelationId() {
    return correlationId;
}

// Retry backoff state
const retryState = {
    attempts: 0,
    maxAttempts: 5,
    baseDelay: 500,
};

// Execute fetch with retry + backoff + correlation ID
async function apiFetch(input, init, options = {}) {
    const attempts = Math.min((options.maxAttempts ?? retryState.maxAttempts), retryState.maxAttempts);
    const baseDelay = options.baseDelay ?? retryState.baseDelay;
    let lastError;

    for (let attempt = 0; attempt < attempts; attempt++) {
        try {
            const controller = new AbortController();
            // Set timeout
            const timeoutId = setTimeout(() => controller.abort(), 15000);

            const requestHeaders = {
                'Content-Type': 'application/json',
                'X-Correlation-Id': correlationId,
                ...(init?.headers ?? {}),
            };

            const request = {
                ...init,
                headers: requestHeaders,
                signal: controller.signal,
            };

            if (init?.body && typeof init.body !== 'string') {
                request.body = JSON.stringify(init.body);
            }

            const response = await fetch(`${input.startsWith('http') ? '' : API_BASE}${input}`, request);
            clearTimeout(timeoutId);

            if (response.status >= 200 && response.status < 300) {
                return response;
            }

            // Non-2xx but not a network error — don't retry 4xx/500 idempotently
            const errorData = await response.json().catch(() => ({}));
            lastError = new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`);
            lastError.status = response.status;
            break;
        } catch (err) {
            lastError = err;
            // Network error or timeout — retry with backoff
            if (err.name === 'AbortError') {
                console.warn(`API request timeout (attempt ${attempt + 1}/${attempts})`);
            } else {
                console.warn(`API request error (attempt ${attempt + 1}/${attempts}):`, err.message);
            }
        }

        // Exponential backoff
        const delay = baseDelay * Math.pow(2, attempt);
        await new Promise(r => setTimeout(r, delay));
    }

    throw lastError;
}

// JWT auth helper
async function getAuthHeaders() {
    // Read JWT from localStorage (set on login)
    const token = localStorage.getItem('access_token');
    if (token) {
        return { Authorization: `Bearer ${token}` };
    }
    return {};
}

// WS manager
class WSManager {
    constructor() {
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 10;
        this.heartbeatInterval = null;
        this.heartbeatTimeout = null;
        this.HEARTBEAT_INTERVAL = 30000; // 30s
        this.HEARTBEAT_TIMEOUT = 10000; // 10s
    }

    connect(token, onMessage, onOpen, onError, onClose) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.close();
        }

        const wsUrl = `${WS_BASE}?token=${encodeURIComponent(token)}`;
        this.ws = new WebSocket(wsUrl);

        this.ws.onopen = () => {
            this.reconnectAttempts = 0;
            this.startHeartbeat();
            if (onOpen) onOpen();
        };

        this.ws.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                if (msg.type === 'pong') {
                    if (this.heartbeatTimeout) {
                        clearTimeout(this.heartbeatTimeout);
                        this.heartbeatTimeout = null;
                    }
                    return;
                }
                onMessage(msg);
            } catch (e) {
                console.error('WS message parse error:', e);
            }
        };

        this.ws.onerror = (error) => {
            console.error('WS error:', error);
            if (onError) onError(new Error('WebSocket error'));
        };

        this.ws.onclose = () => {
            this.stopHeartbeat();
            this.attemptReconnect(onMessage, onOpen, onError, onClose);
        };
    }

    attemptReconnect(onMessage, onOpen, onError, onClose) {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('Max reconnection attempts reached');
            if (onError) onError(new Error('Max reconnection attempts reached'));
            if (onClose) onClose();
            return;
        }

        const delay = Math.min(1000 * 2 ** this.reconnectAttempts, 30000);
        this.reconnectAttempts++;

        console.log(`Attempting WS reconnect in ${delay}ms (attempt ${this.reconnectAttempts})`);
        setTimeout(() => {
            const token = localStorage.getItem('access_token');
            if (token) {
                this.connect(token, onMessage, onOpen, onError, onClose);
            }
        }, delay);
    }

    startHeartbeat() {
        this.heartbeatInterval = setInterval(() => {
            if (this.ws?.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({ type: 'ping' }));

                // Set timeout for pong
                this.heartbeatTimeout = setTimeout(() => {
                    console.warn('WS heartbeat timeout — forcing reconnect');
                    this.ws?.close();
                }, this.HEARTBEAT_TIMEOUT);
            }
        }, this.HEARTBEAT_INTERVAL);
    }

    stopHeartbeat() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
            this.heartbeatInterval = null;
        }
        if (this.heartbeatTimeout) {
            clearTimeout(this.heartbeatTimeout);
            this.heartbeatTimeout = null;
        }
    }

    send(msg) {
        if (this.ws?.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify(msg));
        }
    }

    close() {
        if (this.ws) {
            this.ws.close();
            this.stopHeartbeat();
        }
    }
}

// Initialize global WS manager
const wsManager = new WSManager();

// Toast helper
function showToast(message, type = 'error') {
    let toast = document.querySelector('.toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.className = 'toast';
        document.body.appendChild(toast);
    }

    toast.textContent = message;
    toast.style.background = type === 'success' ? 'var(--success)' : 'var(--danger)';
    toast.classList.add('show');

    setTimeout(() => toast.classList.remove('show'), 3000);
}

// API shortcuts
async function apiPost(path, body) {
    const res = await apiFetch(path, { method: 'POST', body }, { maxAttempts: 3 });
    return res.json();
}

async function apiGet(path, params = {}) {
    const query = new URLSearchParams(params).toString();
    const url = `${path}${query ? '?' + query : ''}`;
    const res = await apiFetch(url, { method: 'GET' });
    return res.json();
}

async function apiPostAuth(path, body) {
    const headers = await getAuthHeaders();
    const res = await apiFetch(path, {
        method: 'POST',
        body,
        headers,
    }, { maxAttempts: 3 });
    return res.json();
}

async function apiGetAuth(path, params = {}) {
    const headers = await getAuthHeaders();
    const query = new URLSearchParams(params).toString();
    const url = `${path}${query ? '?' + query : ''}`;
    const res = await apiFetch(url, {
        method: 'GET',
        headers,
    });
    return res.json();
}

// Export for ES modules and global use
export {
    API_BASE,
    WS_BASE,
    setCorrelationId,
    getCorrelationId,
    apiFetch,
    getAuthHeaders,
    WSManager,
    wsManager,
    showToast,
    apiPost,
    apiGet,
    apiPostAuth,
    apiGetAuth
};

// Global polyfill for non-module scripts
window.apiGetAuth = apiGetAuth;
window.apiPostAuth = apiPostAuth;
window.apiGet = apiGet;
window.apiPost = apiPost;
window.showToast = showToast;
window.wsManager = wsManager;