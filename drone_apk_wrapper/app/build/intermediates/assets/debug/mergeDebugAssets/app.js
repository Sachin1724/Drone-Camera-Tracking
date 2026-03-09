/**
 * DJI Proto Drone Controller — Client Logic
 * =============================================
 * Discovery → Pairing → Full Controller
 * WebSocket commands + MJPEG stream + tap-to-track + draw-to-select
 */

// ============================================================
// STATE
// ============================================================
let ws = null;
let isConnected = false;
let isRecording = false;
let trackingEnabled = false;
let settingsOpen = false;
let currentCamera = 0;
let serverIp = '';

// Live tracking box
let liveTrackBox = null;
let _cancelBtnRect = null;

// Stream resolution (must match Python config.PREVIEW_RES)
const STREAM_W = 640;
const STREAM_H = 480;

// ============================================================
// SCREEN MANAGEMENT
// ============================================================
function showScreen(id) {
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    const target = document.getElementById(id);
    if (target) {
        target.classList.add('active');
        target.style.animation = 'fade-in 0.4s ease';
    }
}

// ============================================================
// DISCOVERY — WiFi UDP (via WebSocket relay) + BLE
// ============================================================
// Since browsers can't listen for UDP, discovery works via:
// 1. User enters IP manually or scans QR
// 2. Optional: BLE scan (Web Bluetooth API, Chrome only)
// In the future, a companion app could relay UDP broadcasts

function manualConnect() {
    const ip = document.getElementById('ip-input').value.trim();
    if (!ip) return;
    serverIp = ip;
    startPairing(ip, 'DJI-PROTO-DRONE', '1.2.0');
}

function addDiscoveredDevice(name, ip, firmware) {
    const list = document.getElementById('devices-list');

    // Don't add duplicates
    if (document.querySelector(`[data-dev-ip="${ip}"]`)) return;

    const card = document.createElement('div');
    card.className = 'device-card';
    card.setAttribute('data-dev-ip', ip);
    card.onclick = () => {
        serverIp = ip;
        startPairing(ip, name, firmware);
    };

    card.innerHTML = `
        <div class="dev-icon">
            <svg viewBox="0 0 64 64"><path d="M32 8L8 24v16l24 16 24-16V24L32 8z" fill="none" stroke="currentColor" stroke-width="3"/></svg>
        </div>
        <div class="dev-info">
            <div class="dev-name">${name}</div>
            <div class="dev-detail">${ip} · FW ${firmware}</div>
        </div>
        <span class="dev-signal">● ONLINE</span>
    `;

    list.appendChild(card);
}

// Auto-connect when a native UDP packet is found
let hasAutoConnected = false;
function autoConnectIfPossible(name, ip, firmware) {
    if (!hasAutoConnected && !isConnected && document.getElementById('discovery-screen').classList.contains('active')) {
        hasAutoConnected = true;
        serverIp = ip;
        startPairing(ip, name, firmware);
    }
}

// BLE Scan (Chrome only, graceful degradation)
async function startBLEScan() {
    const btn = document.getElementById('btn-ble-scan');

    if (!navigator.bluetooth) {
        btn.textContent = 'BLE not supported in this browser';
        btn.style.color = 'var(--red)';
        setTimeout(() => {
            btn.innerHTML = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M6.5 6.5l11 11L12 23V1l5.5 5.5-11 11" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg> Scan BLE Devices`;
            btn.style.color = '';
        }, 3000);
        return;
    }

    try {
        btn.innerHTML = '<div class="spinner-small"></div> Scanning...';
        const device = await navigator.bluetooth.requestDevice({
            acceptAllDevices: true,
            optionalServices: ['generic_access']
        });

        if (device && device.name) {
            // For now, BLE scan shows the device name but still needs IP for WebSocket
            addDiscoveredDevice(device.name, 'Enter IP manually', '—');
        }
    } catch (e) {
        console.log('[BLE] Scan cancelled or failed:', e.message);
    }

    btn.innerHTML = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M6.5 6.5l11 11L12 23V1l5.5 5.5-11 11" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg> Scan BLE Devices`;
}

// ============================================================
// PAIRING
// ============================================================
function startPairing(ip, name, firmware) {
    showScreen('pairing-screen');

    document.getElementById('pairing-device-name').textContent = name;
    document.getElementById('pairing-firmware').textContent = `FW ${firmware}`;
    document.getElementById('pairing-ip').textContent = ip;

    // Start WebSocket connection
    setTimeout(() => connectWebSocket(ip), 800);
}

// ============================================================
// WEBSOCKET CONNECTION
// ============================================================
function connectWebSocket(ip) {
    const wsUrl = `ws://${ip}:8765`;
    const streamUrl = `http://${ip}:8554/stream`;
    const statusEl = document.getElementById('pairing-status');

    try {
        ws = new WebSocket(wsUrl);

        ws.onopen = () => {
            console.log('[WS] Connected to', ip);
            isConnected = true;

            statusEl.innerHTML = '<span style="color: var(--green)">✓ Connected</span>';

            // Identify the drone
            sendCommand('IDENTIFY');

            // Transition to controller after short delay
            setTimeout(() => {
                showScreen('controller-screen');

                // Start MJPEG stream
                const streamView = document.getElementById('stream-view');
                streamView.onerror = (e) => console.error("[STREAM] Error loading stream image:", e);
                streamView.onload = () => console.log("[STREAM] Image stream connected and loading!");
                streamView.src = streamUrl + '?t=' + Date.now();

                // Update signal bars
                updateSignalBars(4);

                // Setup interactions
                setupTapToTrack();
            }, 600);
        };

        ws.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'status') {
                    updateStatus(data);
                } else if (data.type === 'ack') {
                    console.log(`[ACK] ${data.command}: ${data.status}`);
                }
            } catch (e) {
                console.warn('[WS] Parse error:', e);
            }
        };

        ws.onclose = () => {
            console.log('[WS] Disconnected');
            isConnected = false;
            handleDisconnect();
        };

        ws.onerror = (err) => {
            console.error('[WS] Error:', err);
            statusEl.innerHTML = '<span style="color: var(--red)">✕ Connection Failed</span>';
            setTimeout(() => showScreen('discovery-screen'), 2000);
        };

    } catch (e) {
        statusEl.innerHTML = '<span style="color: var(--red)">✕ Connection Failed</span>';
        setTimeout(() => showScreen('discovery-screen'), 2000);
    }
}

function handleDisconnect() {
    const connLabel = document.getElementById('conn-label');
    if (connLabel) {
        connLabel.textContent = 'DISCONNECTED';
        connLabel.style.color = 'var(--red)';
    }
    updateSignalBars(0);
    clearTrackingBox();

    // Try reconnect
    setTimeout(() => {
        if (!isConnected && serverIp) {
            console.log('[WS] Reconnecting...');
            connectWebSocket(serverIp);
        }
    }, 3000);
}

function disconnectAndReturn() {
    if (ws) {
        ws.close();
        ws = null;
    }
    isConnected = false;
    showScreen('discovery-screen');
}

function sendCommand(cmd) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(cmd);
        // Haptic feedback
        if (navigator.vibrate) navigator.vibrate(25);
    }
}

// ============================================================
// COORDINATE HELPERS
// ============================================================
function getStreamRenderRect() {
    const container = document.getElementById('preview-container');
    const rect = container.getBoundingClientRect();
    const cw = rect.width, ch = rect.height;
    const streamAspect = STREAM_W / STREAM_H;
    const containerAspect = cw / ch;
    let rw, rh;
    if (containerAspect > streamAspect) {
        rh = ch; rw = ch * streamAspect;
    } else {
        rw = cw; rh = cw / streamAspect;
    }
    const ox = (cw - rw) / 2;
    const oy = (ch - rh) / 2;
    return { ox, oy, rw, rh };
}

function toStream(px, py) {
    const { ox, oy, rw, rh } = getStreamRenderRect();
    const ix = Math.max(0, Math.min(rw, px - ox));
    const iy = Math.max(0, Math.min(rh, py - oy));
    return {
        x: Math.round(ix * STREAM_W / rw),
        y: Math.round(iy * STREAM_H / rh),
    };
}

function fromStream(sx, sy) {
    const { ox, oy, rw, rh } = getStreamRenderRect();
    return {
        x: ox + sx * rw / STREAM_W,
        y: oy + sy * rh / STREAM_H,
    };
}

// ============================================================
// STATUS UPDATES
// ============================================================
function updateStatus(data) {
    // FPS
    const fpsBadge = document.getElementById('fps-badge');
    if (fpsBadge) fpsBadge.textContent = `${data.fps || 0} FPS`;

    // Battery - Use drone battery if provided, otherwise fallback to device battery
    if (data.battery !== undefined && data.battery !== null) {
        updateBatteryUI(data.battery);
    } else {
        updateDeviceBattery();
    }

    // Heading
    const hdgVal = document.getElementById('hdg-val');
    if (hdgVal) hdgVal.textContent = `${Math.round(data.heading || 0)}°`;

    // Altitude
    const altVal = document.getElementById('alt-val');
    if (altVal) altVal.textContent = `${data.altitude || 0}m`;

    // Recording
    if (data.recording !== undefined) {
        isRecording = data.recording;
        updateRecordingUI();
        if (data.recording_duration) updateRecDuration(data.recording_duration);
    }

    // Tracking status
    const trackingStatus = data.tracking_status || 'IDLE';
    const trackDot = document.getElementById('track-dot');
    const trackLabel = document.getElementById('track-label');

    if (trackLabel) trackLabel.textContent = trackingStatus;
    if (trackDot) {
        trackDot.className = 'track-dot';
        if (trackingStatus === 'LOCKED') trackDot.classList.add('blue');
        else if (trackingStatus === 'TRACKING') trackDot.classList.add('green');
        else if (trackingStatus === 'HOVER') trackDot.classList.add('amber');
        else if (trackingStatus === 'SEARCHING') trackDot.classList.add('red');
    }

    // Tracking chip
    const chipTrack = document.getElementById('chip-track');
    if (chipTrack) {
        const dot = chipTrack.querySelector('.s-chip-dot');
        chipTrack.querySelector('span:last-child').textContent = trackingStatus;
        dot.className = 's-chip-dot';
        if (trackingStatus === 'LOCKED') dot.classList.add('blue');
        else if (['TRACKING', 'DETECTING'].includes(trackingStatus)) dot.classList.add('green');
        else dot.classList.add('gray');
    }

    // Target info
    const targetCard = document.getElementById('target-card');
    if (data.target_locked && data.target_label) {
        targetCard.classList.remove('hidden');
        document.getElementById('tgt-label').textContent = data.target_label.toUpperCase();
        document.getElementById('tgt-conf-fill').style.width = `${data.target_confidence || 0}%`;
        document.getElementById('tgt-conf-text').textContent = `${Math.round(data.target_confidence || 0)}%`;
    } else {
        targetCard.classList.add('hidden');
    }

    // PID
    document.getElementById('pid-yaw').textContent = `YAW: ${(data.pid_yaw || 0).toFixed(1)}`;
    document.getElementById('pid-pitch').textContent = `PCH: ${(data.pid_pitch || 0).toFixed(1)}`;

    // Camera
    if (data.current_camera !== undefined) {
        currentCamera = data.current_camera;
        document.getElementById('cam-label').textContent = `CAM ${currentCamera}`;
    }

    // Tracking button state
    if (data.tracking_enabled !== undefined) {
        trackingEnabled = data.tracking_enabled;
        const btnTrack = document.getElementById('btn-track');
        if (btnTrack) btnTrack.classList.toggle('active', trackingEnabled);
    }

    // Live tracking box
    if (data.target_bbox && data.target_locked) {
        liveTrackBox = {
            x1: data.target_bbox[0], y1: data.target_bbox[1],
            x2: data.target_bbox[2], y2: data.target_bbox[3]
        };
        drawLiveTrackingBox();
    } else if (!data.target_locked) {
        clearTrackingBox();
    }

    // Recording chip
    const chipRec = document.getElementById('chip-rec');
    if (chipRec) {
        const dot = chipRec.querySelector('.s-chip-dot');
        if (isRecording) {
            dot.className = 's-chip-dot red';
            chipRec.querySelector('span:last-child').textContent = 'REC';
        } else {
            dot.className = 's-chip-dot gray';
            chipRec.querySelector('span:last-child').textContent = 'OFF';
        }
    }
}

// ============================================================
// BATTERY HELPERS
// ============================================================
function updateDeviceBattery() {
    if (window.Android && window.Android.getBatteryLevel) {
        const level = window.Android.getBatteryLevel();
        updateBatteryUI(level);
    }
}

function updateBatteryUI(level) {
    const batteryPct = document.getElementById('battery-pct');
    const batteryFill = document.getElementById('battery-fill');
    const roundedLevel = Math.round(level);

    if (batteryPct) batteryPct.textContent = `${roundedLevel}%`;
    if (batteryFill) {
        batteryFill.style.width = `${roundedLevel}%`;
        batteryFill.classList.toggle('low', roundedLevel < 20);
        // Change color based on level
        if (roundedLevel < 20) batteryFill.style.backgroundColor = 'var(--red)';
        else if (roundedLevel < 50) batteryFill.style.backgroundColor = 'var(--amber)';
        else batteryFill.style.backgroundColor = 'var(--green)';
    }
}

// ============================================================
// LIVE TRACKING BOX
// ============================================================
function drawLiveTrackingBox() {
    if (!liveTrackBox) return;
    const canvas = document.getElementById('draw-canvas');
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const { x1, y1, x2, y2 } = liveTrackBox;
    const p1 = fromStream(x1, y1);
    const p2 = fromStream(x2, y2);
    const bx = p1.x, by = p1.y;
    const bw = p2.x - p1.x, bh = p2.y - p1.y;
    const corner = Math.max(10, Math.min(22, bw / 4));

    // DJI bracket style (accent green)
    ctx.strokeStyle = '#00ff41';
    ctx.lineWidth = 2.5;
    ctx.shadowColor = '#00ff41';
    ctx.shadowBlur = 6;

    // Corners
    ctx.beginPath(); ctx.moveTo(bx, by + corner); ctx.lineTo(bx, by); ctx.lineTo(bx + corner, by); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(bx + bw - corner, by); ctx.lineTo(bx + bw, by); ctx.lineTo(bx + bw, by + corner); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(bx, by + bh - corner); ctx.lineTo(bx, by + bh); ctx.lineTo(bx + corner, by + bh); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(bx + bw - corner, by + bh); ctx.lineTo(bx + bw, by + bh); ctx.lineTo(bx + bw, by + bh - corner); ctx.stroke();

    // Dashed border
    ctx.setLineDash([6, 4]);
    ctx.lineWidth = 1;
    ctx.shadowBlur = 0;
    ctx.strokeRect(bx, by, bw, bh);
    ctx.setLineDash([]);

    // Center dot + cross
    const cx = bx + bw / 2, cy = by + bh / 2;
    ctx.shadowBlur = 8;
    ctx.fillStyle = '#00ff41';
    ctx.beginPath(); ctx.arc(cx, cy, 4, 0, Math.PI * 2); ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(cx - 12, cy); ctx.lineTo(cx + 12, cy); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx, cy - 12); ctx.lineTo(cx, cy + 12); ctx.stroke();
    ctx.shadowBlur = 0;

    // Cancel button above box
    drawCancelButton(ctx, bx + bw - 14, by - 18);
}

function drawCancelButton(ctx, cx, cy) {
    const r = 11;
    _cancelBtnRect = { cx, cy, r };

    ctx.save();
    ctx.fillStyle = 'rgba(220,50,50,0.85)';
    ctx.shadowColor = '#ff0000';
    ctx.shadowBlur = 8;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
    ctx.shadowBlur = 0;

    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 2;
    const d = 5;
    ctx.beginPath(); ctx.moveTo(cx - d, cy - d); ctx.lineTo(cx + d, cy + d); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + d, cy - d); ctx.lineTo(cx - d, cy + d); ctx.stroke();
    ctx.restore();
}

function clearTrackingBox() {
    liveTrackBox = null;
    _cancelBtnRect = null;
    const canvas = document.getElementById('draw-canvas');
    if (canvas) {
        const ctx = canvas.getContext('2d');
        ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
}

// ============================================================
// CONTROLS
// ============================================================
function toggleRecord() {
    sendCommand(isRecording ? 'STOP_RECORD' : 'START_RECORD');
}

function toggleTracking() {
    if (trackingEnabled) {
        sendCommand('DISABLE_TRACKING');
        clearTrackingBox();
    } else {
        sendCommand('ENABLE_TRACKING');
    }
}

function switchCamera() {
    sendCommand('NEXT_CAMERA');
    const btn = document.getElementById('btn-cam');
    if (btn) {
        btn.style.borderColor = 'var(--accent)';
        setTimeout(() => { btn.style.borderColor = ''; }, 300);
    }
}

function toggleSettings() {
    settingsOpen = !settingsOpen;
    const overlay = document.getElementById('settings-overlay');
    const btn = document.getElementById('btn-settings');
    if (settingsOpen) {
        overlay.classList.remove('hidden');
        btn.classList.add('active');
    } else {
        overlay.classList.add('hidden');
        btn.classList.remove('active');
    }
}

function setParam(key, value) {
    sendCommand(`SET_PARAM:${key},${value}`);
}

// ============================================================
// RECORDING UI
// ============================================================
function updateRecordingUI() {
    const recBadge = document.getElementById('rec-badge');
    const recBtn = document.getElementById('btn-record');

    if (isRecording) {
        recBadge.classList.remove('hidden');
        recBtn.classList.add('recording');
    } else {
        recBadge.classList.add('hidden');
        recBtn.classList.remove('recording');
    }
}

function updateRecDuration(seconds) {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    const recTime = document.getElementById('rec-time');
    if (recTime) recTime.textContent = `${mins}:${secs.toString().padStart(2, '0')}`;
}

// ============================================================
// TAP TO TRACK + DRAW TO SELECT
// ============================================================
function setupTapToTrack() {
    const canvas = document.getElementById('draw-canvas');
    const container = document.getElementById('preview-container');
    const ctx = canvas.getContext('2d');

    let isDrawing = false;
    let startX = 0, startY = 0;
    let currentX = 0, currentY = 0;
    const DRAG_THRESHOLD = 12;

    function resizeCanvas() {
        const rect = container.getBoundingClientRect();
        canvas.width = rect.width;
        canvas.height = rect.height;
        if (liveTrackBox) drawLiveTrackingBox();
    }
    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);

    function getPos(event) {
        const rect = container.getBoundingClientRect();
        let x, y;
        if (event.touches && event.touches.length > 0) {
            x = event.touches[0].clientX - rect.left;
            y = event.touches[0].clientY - rect.top;
        } else if (event.changedTouches && event.changedTouches.length > 0) {
            x = event.changedTouches[0].clientX - rect.left;
            y = event.changedTouches[0].clientY - rect.top;
        } else {
            x = event.clientX - rect.left;
            y = event.clientY - rect.top;
        }
        return { x, y };
    }

    function drawSelectionRect() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (liveTrackBox) drawLiveTrackingBox();
        if (!isDrawing) return;

        const x = Math.min(startX, currentX);
        const y = Math.min(startY, currentY);
        const w = Math.abs(currentX - startX);
        const h = Math.abs(currentY - startY);

        // Fill
        ctx.fillStyle = 'rgba(37, 140, 244, 0.08)';
        ctx.fillRect(x, y, w, h);

        // Dashed border
        ctx.strokeStyle = '#258cf4';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([6, 4]);
        ctx.shadowColor = '#258cf4';
        ctx.shadowBlur = 4;
        ctx.strokeRect(x, y, w, h);
        ctx.setLineDash([]);
        ctx.shadowBlur = 0;

        // Corner markers (accent blue)
        const corner = Math.max(10, Math.min(22, w / 4));
        ctx.strokeStyle = '#258cf4';
        ctx.lineWidth = 2.5;
        ctx.shadowColor = '#258cf4';
        ctx.shadowBlur = 6;

        ctx.beginPath(); ctx.moveTo(x, y + corner); ctx.lineTo(x, y); ctx.lineTo(x + corner, y); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x + w - corner, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + corner); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x, y + h - corner); ctx.lineTo(x, y + h); ctx.lineTo(x + corner, y + h); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x + w - corner, y + h); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w, y + h - corner); ctx.stroke();
        ctx.shadowBlur = 0;
    }

    function onStart(e) {
        // Check cancel button hit
        if (_cancelBtnRect) {
            const pos = getPos(e);
            const { cx, cy, r } = _cancelBtnRect;
            if (Math.hypot(pos.x - cx, pos.y - cy) <= r + 4) {
                e.preventDefault();
                sendCommand('DISABLE_TRACKING');
                clearTrackingBox();
                return;
            }
        }
        e.preventDefault();
        const pos = getPos(e);
        startX = pos.x; startY = pos.y;
        currentX = pos.x; currentY = pos.y;
        isDrawing = true;
    }

    function onMove(e) {
        if (!isDrawing) return;
        e.preventDefault();
        const pos = getPos(e);
        currentX = pos.x; currentY = pos.y;
        drawSelectionRect();
    }

    function onEnd(e) {
        if (!isDrawing) return;
        isDrawing = false;
        const pos = getPos(e);
        const dx = Math.abs(pos.x - startX);
        const dy = Math.abs(pos.y - startY);

        ctx.clearRect(0, 0, canvas.width, canvas.height);

        if (dx < DRAG_THRESHOLD && dy < DRAG_THRESHOLD) {
            // Tap → TARGET
            const stream = toStream(startX, startY);
            sendCommand(`TARGET:${stream.x},${stream.y}`);

            // Ripple
            const ripple = document.createElement('div');
            ripple.className = 'tap-ripple';
            ripple.style.left = `${startX}px`;
            ripple.style.top = `${startY}px`;
            container.appendChild(ripple);
            setTimeout(() => ripple.remove(), 600);
        } else {
            // Draw → TARGET_RECT
            const s1 = toStream(Math.min(startX, pos.x), Math.min(startY, pos.y));
            const s2 = toStream(Math.max(startX, pos.x), Math.max(startY, pos.y));
            sendCommand(`TARGET_RECT:${s1.x},${s1.y},${s2.x},${s2.y}`);
            setTimeout(() => { if (liveTrackBox) drawLiveTrackingBox(); }, 300);
        }
    }

    // Touch
    canvas.addEventListener('touchstart', onStart, { passive: false });
    canvas.addEventListener('touchmove', onMove, { passive: false });
    canvas.addEventListener('touchend', onEnd, { passive: false });

    // Mouse
    canvas.addEventListener('mousedown', onStart);
    canvas.addEventListener('mousemove', onMove);
    canvas.addEventListener('mouseup', onEnd);
}

// ============================================================
// SIGNAL BARS
// ============================================================
function updateSignalBars(level) {
    const bars = document.querySelectorAll('.sbar');
    bars.forEach((bar, i) => {
        bar.classList.toggle('active', i < level);
    });
}

// ============================================================
// LANDSCAPE LOCK
// ============================================================
function lockLandscape() {
    if (screen.orientation && screen.orientation.lock) {
        screen.orientation.lock('landscape').catch(() => { });
    }
}

// ============================================================
// INIT
// ============================================================
window.addEventListener('load', () => {
    lockLandscape();
    showScreen('discovery-screen');

    // Initialize battery level
    updateDeviceBattery();
    setInterval(updateDeviceBattery, 30000); // Update every 30s

    // Auto-detect IP from URL if accessed via drone's server
    const host = window.location.hostname;
    if (host && host !== 'localhost' && host !== '127.0.0.1' && host !== '') {
        document.getElementById('ip-input').value = host;
        // Auto-add as discovered device
        addDiscoveredDevice('DJI-PROTO-DRONE', host, '1.2.0');
    }

    // Listen for Enter key on IP input
    document.getElementById('ip-input').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') manualConnect();
    });

    // Close settings on overlay click
    document.getElementById('settings-overlay').addEventListener('click', (e) => {
        if (e.target.id === 'settings-overlay') toggleSettings();
    });
});
