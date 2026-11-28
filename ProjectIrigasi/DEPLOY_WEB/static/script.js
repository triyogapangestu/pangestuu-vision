// ========== SMART DRIP IRRIGATION + GREENHOUSE - FRONTEND SCRIPT ==========

let chart, greenhouseChart, refreshInterval, notifEnabled = true, chartType = 'line';
let riwayatData = [];
let sensorHistory = { moisture: [], tds: [], level: [], time: [] };
let envHistory = { temp: [], humidity: [], lux: [], time: [] };
let irrigationSchedules = [];
let pesticideSchedules = [];
let growlightSchedules = [];
let fertilizerDays = [1, 5];
let pesticideDays = [1, 3];
let dosingRate = 1.5;
let growlightMode = 'auto';
let envMode = 'auto';

// ========== INIT CHART IRIGASI (MULTI-AXIS) ==========
function initChart() {
    const ctx = document.getElementById('realtimeChart');
    if (!ctx) return;
    if (chart) chart.destroy();
    chart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                { label: 'Soil Moisture (%)', data: [], borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,0.1)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'y' },
                { label: 'TDS (ppm)', data: [], borderColor: '#f59e0b', backgroundColor: 'rgba(245,158,11,0.1)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'y1' },
                { label: 'Level Air (%)', data: [], borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.1)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'y' }
            ]
        },
        options: {
            responsive: true, maintainAspectRatio: true,
            plugins: { legend: { position: 'top', labels: { font: { size: 11 } } }, tooltip: { mode: 'index', intersect: false } },
            scales: {
                y: { beginAtZero: true, max: 100, position: 'left', title: { display: true, text: 'Kelembaban & Level Air (%)', font: { size: 11 }, color: '#10b981' }, grid: { color: '#e2e8f0' } },
                y1: { beginAtZero: true, max: 1500, position: 'right', title: { display: true, text: 'TDS (ppm)', font: { size: 11 }, color: '#f59e0b' }, grid: { drawOnChartArea: false } }
            }
        }
    });
}

// ========== INIT CHART GREENHOUSE ==========
function initGreenhouseChart() {
    const ctx = document.getElementById('greenhouseChart');
    if (!ctx) return;
    if (greenhouseChart) greenhouseChart.destroy();
    greenhouseChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                { label: 'Suhu (°C)', data: [], borderColor: '#ef4444', backgroundColor: 'rgba(239,68,68,0.08)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'yTemp' },
                { label: 'Kelembaban (%)', data: [], borderColor: '#0d9488', backgroundColor: 'rgba(13,148,136,0.08)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'yTemp' },
                { label: 'Cahaya (lux/100)', data: [], borderColor: '#eab308', backgroundColor: 'rgba(234,179,8,0.08)', tension: 0.3, fill: true, pointRadius: 3, yAxisID: 'yLux' }
            ]
        },
        options: {
            responsive: true, maintainAspectRatio: true,
            plugins: { legend: { position: 'top', labels: { font: { size: 11 } } }, tooltip: { mode: 'index', intersect: false } },
            scales: {
                yTemp: { beginAtZero: false, position: 'left', title: { display: true, text: 'Suhu (°C) & Kelembaban (%)', font: { size: 11 }, color: '#ef4444' }, grid: { color: '#e2e8f0' } },
                yLux: { beginAtZero: true, position: 'right', title: { display: true, text: 'Cahaya (×100 lux)', font: { size: 11 }, color: '#eab308' }, grid: { drawOnChartArea: false } }
            }
        }
    });
}

// ========== UPDATE CHARTS ==========
function updateChart(m, t, l) {
    if (!chart) { initChart(); if (!chart) return; }
    const now = new Date();
    const timeStr = now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    sensorHistory.moisture.push(m);
    sensorHistory.tds.push(t);
    sensorHistory.level.push(l);
    sensorHistory.time.push(timeStr);
    if (sensorHistory.moisture.length > 20) {
        sensorHistory.moisture.shift(); sensorHistory.tds.shift();
        sensorHistory.level.shift(); sensorHistory.time.shift();
    }
    chart.data.labels = [...sensorHistory.time];
    chart.data.datasets[0].data = [...sensorHistory.moisture];
    chart.data.datasets[1].data = [...sensorHistory.tds];
    chart.data.datasets[2].data = [...sensorHistory.level];
    chart.update();
}

function updateGreenhouseChart(temp, hum, lux) {
    if (!greenhouseChart) { initGreenhouseChart(); if (!greenhouseChart) return; }
    const now = new Date();
    const timeStr = now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    envHistory.temp.push(temp);
    envHistory.humidity.push(hum);
    envHistory.lux.push(parseFloat((lux / 100).toFixed(1)));
    envHistory.time.push(timeStr);
    if (envHistory.temp.length > 30) {
        envHistory.temp.shift(); envHistory.humidity.shift();
        envHistory.lux.shift(); envHistory.time.shift();
    }
    greenhouseChart.data.labels = [...envHistory.time];
    greenhouseChart.data.datasets[0].data = [...envHistory.temp];
    greenhouseChart.data.datasets[1].data = [...envHistory.humidity];
    greenhouseChart.data.datasets[2].data = [...envHistory.lux];
    greenhouseChart.update();
}

// ========== TOAST ==========
function showToast(msg, type = 'success') {
    if (!notifEnabled && type !== 'error') return;
    const toast = document.getElementById('toast');
    if (!toast) return;
    toast.innerHTML = `<i class="fas ${type === 'success' ? 'fa-check-circle' : (type === 'error' ? 'fa-exclamation-circle' : 'fa-info-circle')}"></i> ${msg}`;
    toast.className = `toast show ${type}`;
    setTimeout(() => toast.classList.remove('show'), 3000);
}

// ========== ESP32 STATUS ==========
function updateESP32Status(status) {
    const s = document.getElementById('esp32_status');
    const l = document.getElementById('esp32_led');
    if (s) s.innerText = status || 'OFFLINE';
    if (l) l.className = `esp-led ${status === 'ONLINE' ? 'online' : 'offline'}`;
}

// ========== BADGE ==========
function updateBadge(elId, val, minN, maxN) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (val < minN) { el.innerHTML = 'RENDAH'; el.className = 'sensor-badge danger'; }
    else if (val <= maxN) { el.innerHTML = 'NORMAL'; el.className = 'sensor-badge normal'; }
    else { el.innerHTML = 'TINGGI'; el.className = 'sensor-badge warning'; }
}

// ========== RENDER PUMPS (semua aktuator) ==========
function renderPumps(data) {
    const container = document.getElementById('pumps-container');
    if (!container) return;

    const pumps = [
        { key: 'toren',       sensorKey: 'pompa_pengisian',   icon: 'fa-fill-drip',   name: 'POMPA TOREN',       modeKey: 'mode_toren' },
        { key: 'irigasi',     sensorKey: 'pompa_irigasi',     icon: 'fa-faucet',      name: 'POMPA IRIGASI',     modeKey: 'mode_irigasi' },
        { key: 'dosing',      sensorKey: 'pompa_dosing',      icon: 'fa-vial',        name: 'POMPA DOSING',      modeKey: 'mode_dosing' },
        { key: 'pestisida',   sensorKey: 'pompa_pestisida',   icon: 'fa-spray-can',   name: 'POMPA PESTISIDA',   modeKey: 'mode_pestisida' },
        { key: 'pengembunan', sensorKey: 'pompa_pengembunan', icon: 'fa-cloud-rain',  name: 'POMPA PENGEMBUNAN', modeKey: 'mode_pengembunan' },
        { key: 'growlight',   sensorKey: 'grow_light',        icon: 'fa-lightbulb',   name: 'GROW LIGHT',        modeKey: 'mode_growlight' }
    ];

    container.innerHTML = '';
    for (let pump of pumps) {
        const status = data[pump.sensorKey] || false;
        const mode = data[pump.modeKey] || 'auto';
        const actionMsg = status ? (pump.key === 'toren' ? 'Mengisi toren' : pump.key === 'irigasi' ? 'Mengairi tanaman' : pump.key === 'dosing' ? 'Memupuk' : pump.key === 'pestisida' ? 'Menyemprot pestisida' : pump.key === 'pengembunan' ? 'Mengembunkan udara' : 'Menyinari tanaman') : 'Idle';
        const div = document.createElement('div');
        div.className = `pump-row ${status ? 'running' : ''}`;
        div.innerHTML = `
            <div class="pump-icon-wrap">
                <div class="pump-icon-bg ${status ? 'running' : ''}"><i class="fas ${pump.icon}"></i></div>
                <div class="pump-led ${status ? 'on' : 'off'}"></div>
            </div>
            <div class="pump-details">
                <h4>${pump.name}</h4>
                <div class="pump-status" style="color:${status ? '#059669' : '#dc2626'}">${status ? 'ON' : 'OFF'}</div>
                <div class="pump-mode-info">
                    <span class="mode-badge ${mode}">${mode.toUpperCase()}</span>
                    <span class="action-text">${actionMsg}</span>
                </div>
            </div>
            <div class="pump-controls">
                <div class="button-group">
                    <button class="btn-off" data-pump="${pump.key}" data-action="off" ${mode === 'auto' ? 'disabled' : ''}>OFF</button>
                    <button class="btn-on" data-pump="${pump.key}" data-action="on" ${mode === 'auto' ? 'disabled' : ''}>ON</button>
                </div>
                <div class="mode-group">
                    <button class="mode-manual ${mode === 'manual' ? 'active' : ''}" data-pump="${pump.key}" data-mode="manual">MANUAL</button>
                    <button class="mode-auto ${mode === 'auto' ? 'active' : ''}" data-pump="${pump.key}" data-mode="auto">AUTO</button>
                </div>
            </div>
        `;
        container.appendChild(div);
    }

    document.querySelectorAll('.btn-off, .btn-on').forEach(btn => {
        btn.addEventListener('click', () => {
            if (btn.disabled) { showToast('Mode AUTO, ganti ke MANUAL dulu!', 'warning'); return; }
            controlPump(btn.dataset.pump, btn.dataset.action);
        });
    });
    document.querySelectorAll('.mode-manual, .mode-auto').forEach(btn => {
        btn.addEventListener('click', () => updateMode(btn.dataset.pump, btn.dataset.mode));
    });
}

// ========== CONTROL PUMP ==========
async function controlPump(pump, action) {
    try {
        const res = await fetch(`/api/control/${pump}/${action}`);
        const result = await res.json();
        if (result.status === 'ok') {
            showToast(`${pump.toUpperCase()} ${action === 'on' ? 'DINYALAKAN' : 'DIMATIKAN'}`);
            setTimeout(fetchData, 300);
        } else {
            showToast(result.message || 'Gagal!', 'error');
        }
    } catch (e) { showToast('Gagal koneksi', 'error'); }
}

async function controlKipas(action) {
    try {
        const res = await fetch(`/api/control/kipas/${action}`);
        const result = await res.json();
        if (result.status === 'ok') {
            showToast(`Kipas ${action === 'on' ? 'DINYALAKAN' : 'DIMATIKAN'}`);
            setTimeout(fetchData, 300);
        } else {
            showToast(result.message || 'Gagal!', 'error');
        }
    } catch (e) { showToast('Gagal koneksi', 'error'); }
}

// ========== UPDATE MODE ==========
async function updateMode(pump, mode) {
    try {
        await fetch('/api/mode', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ pump, mode })
        });
        showToast(`${pump.toUpperCase()} mode ${mode.toUpperCase()}`);
        setTimeout(fetchData, 300);
    } catch (e) { showToast('Gagal update mode', 'error'); }
}

// ========== UPDATE SETPOINT ==========
async function updateSetpoint(key, val) {
    try {
        await fetch('/api/setpoints', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ [key]: parseInt(val) })
        });
    } catch (e) {}
}

// ========== IRRIGATION SCHEDULES ==========
function renderIrrigationSchedules() {
    const container = document.getElementById('irrigation_schedule_list');
    if (!container) return;
    if (irrigationSchedules.length === 0) {
        irrigationSchedules = [
            { hour: 7, minute: 0, duration: 5, active: true },
            { hour: 17, minute: 0, duration: 5, active: true }
        ];
    }
    container.innerHTML = irrigationSchedules.map((sch, idx) => `
        <div class="schedule-item" data-idx="${idx}">
            <div class="schedule-time"><i class="fas fa-clock"></i> ${sch.hour.toString().padStart(2,'0')}:${sch.minute.toString().padStart(2,'0')}</div>
            <div class="schedule-dose">⏱️ ${sch.duration} menit</div>
            <div class="schedule-toggle ${sch.active ? 'active' : ''}" data-type="irigasi" data-idx="${idx}"></div>
            <button class="btn-delete-schedule" data-type="irigasi" data-idx="${idx}"><i class="fas fa-trash"></i></button>
        </div>
    `).join('');
    bindScheduleEvents();
}

async function saveIrrigationSchedules() {
    try {
        await fetch('/api/schedules/irrigation', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(irrigationSchedules) });
    } catch (e) {}
}

// ========== PESTICIDE SCHEDULES ==========
const DAY_NAMES = { 1: 'Senin', 2: 'Selasa', 3: 'Rabu', 4: 'Kamis', 5: 'Jumat', 6: 'Sabtu', 7: 'Minggu' };

function renderPesticideSchedules() {
    const container = document.getElementById('pesticide_schedule_list');
    if (!container) return;
    if (pesticideSchedules.length === 0) {
        container.innerHTML = '<p style="font-size:12px;color:#94a3b8;padding:10px 0;">Belum ada jadwal pestisida</p>';
        return;
    }
    container.innerHTML = pesticideSchedules.map((sch, idx) => `
        <div class="schedule-item" data-idx="${idx}" style="border-left:3px solid #7c3aed;">
            <div class="schedule-time"><i class="fas fa-calendar-day"></i> ${DAY_NAMES[sch.day] || 'Hari ?'} | <i class="fas fa-clock"></i> ${sch.hour.toString().padStart(2,'0')}:${sch.minute.toString().padStart(2,'0')}</div>
            <div class="schedule-dose">⏱️ ${sch.duration} menit</div>
            <div class="schedule-toggle ${sch.active ? 'active' : ''}" data-type="pestisida" data-idx="${idx}"></div>
            <button class="btn-delete-schedule" data-type="pestisida" data-idx="${idx}"><i class="fas fa-trash"></i></button>
        </div>
    `).join('');
    bindScheduleEvents();
}

async function savePesticideSchedules() {
    try {
        await fetch('/api/schedules/pesticide', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(pesticideSchedules) });
    } catch (e) {}
}

function bindScheduleEvents() {
    document.querySelectorAll('.schedule-toggle').forEach(toggle => {
        toggle.addEventListener('click', () => {
            const idx = parseInt(toggle.dataset.idx);
            const type = toggle.dataset.type;
            if (type === 'irigasi') {
                irrigationSchedules[idx].active = !irrigationSchedules[idx].active;
                renderIrrigationSchedules();
                saveIrrigationSchedules();
            } else if (type === 'pestisida') {
                pesticideSchedules[idx].active = !pesticideSchedules[idx].active;
                renderPesticideSchedules();
                savePesticideSchedules();
            } else if (type === 'growlight') {
                growlightSchedules[idx].active = !growlightSchedules[idx].active;
                renderGrowlightSchedules();
                saveGrowlightSchedules();
            }
        });
    });
    document.querySelectorAll('.btn-delete-schedule').forEach(btn => {
        btn.addEventListener('click', () => {
            const idx = parseInt(btn.dataset.idx);
            const type = btn.dataset.type;
            if (type === 'irigasi') {
                irrigationSchedules.splice(idx, 1);
                renderIrrigationSchedules();
                saveIrrigationSchedules();
            } else if (type === 'pestisida') {
                pesticideSchedules.splice(idx, 1);
                renderPesticideSchedules();
                savePesticideSchedules();
            } else if (type === 'growlight') {
                growlightSchedules.splice(idx, 1);
                renderGrowlightSchedules();
                saveGrowlightSchedules();
            }
        });
    });
}

// ========== GROW LIGHT SCHEDULES ==========
function renderGrowlightSchedules() {
    const container = document.getElementById('gl_schedule_list');
    if (!container) return;
    if (growlightSchedules.length === 0) {
        container.innerHTML = '<p style="font-size:12px;color:#94a3b8;padding:8px 0;">Belum ada jadwal grow light</p>';
        return;
    }
    container.innerHTML = growlightSchedules.map((sch, idx) => {
        const endMin = sch.hour * 60 + sch.minute + sch.duration;
        const endH = Math.floor(endMin / 60) % 24;
        const endM = endMin % 60;
        return `
            <div class="schedule-item" data-idx="${idx}" style="border-left:3px solid #eab308;">
                <div class="schedule-time"><i class="fas fa-clock"></i> ${sch.hour.toString().padStart(2,'0')}:${sch.minute.toString().padStart(2,'0')} – ${endH.toString().padStart(2,'0')}:${endM.toString().padStart(2,'0')}</div>
                <div class="schedule-dose">⏱️ ${sch.duration} menit</div>
                <div class="schedule-toggle ${sch.active ? 'active' : ''}" data-type="growlight" data-idx="${idx}"></div>
                <button class="btn-delete-schedule" data-type="growlight" data-idx="${idx}"><i class="fas fa-trash"></i></button>
            </div>
        `;
    }).join('');
    bindScheduleEvents();
}

async function saveGrowlightSchedules() {
    try {
        await fetch('/api/schedules/growlight', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(growlightSchedules) });
    } catch (e) {}
}

// ========== FERTILIZER DAYS ==========
function renderFertilizerDays() {
    document.querySelectorAll('.day-btn').forEach(day => {
        const d = parseInt(day.dataset.day);
        day.classList.toggle('active', fertilizerDays.includes(d));
    });
}

async function saveFertilizerDays() {
    try {
        await fetch('/api/schedules/fertilizer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fertilizerDays) });
        fetchData();
    } catch (e) {}
}

// ========== PESTICIDE DAYS ==========
function renderPesticideDays() {
    document.querySelectorAll('.day-btn-p').forEach(day => {
        const d = parseInt(day.dataset.day);
        day.classList.toggle('active', pesticideDays.includes(d));
    });
}

async function savePesticideDays() {
    try {
        await fetch('/api/schedules/pesticide_days', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(pesticideDays) });
        fetchData();
    } catch (e) {}
}

// ========== DOSING ==========
async function startDosing() {
    const targetDose = document.getElementById('dose_slider').value;
    try {
        await fetch('/api/dosing/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dose: parseInt(targetDose) }) });
        showToast('Dosing dimulai!', 'success');
        setTimeout(fetchData, 500);
    } catch (e) { showToast('Gagal memulai dosing', 'error'); }
}

async function stopDosing() {
    try {
        await fetch('/api/dosing/stop', { method: 'POST' });
        showToast('Dosing dihentikan', 'warning');
        setTimeout(fetchData, 500);
    } catch (e) { showToast('Gagal menghentikan dosing', 'error'); }
}

async function calibrateDosing() {
    const rate = Number.parseFloat(document.getElementById('calibrate_rate').value);
    if (Number.isNaN(rate)) { showToast('Nilai kalibrasi tidak valid', 'error'); return; }
    try {
        await fetch('/api/dosing/calibrate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rate }) });
        dosingRate = rate;
        showToast(`Kalibrasi berhasil! Debit pompa: ${rate} ml/detik`, 'success');
    } catch (e) { showToast('Gagal kalibrasi', 'error'); }
}

// ========== FETCH DATA ==========
async function fetchData() {
    try {
        const res = await fetch('/api/sensors');
        const data = await res.json();

        updateESP32Status(data.esp32_status);

        // Jam izin irigasi
        const timesDisplay = document.getElementById('irrigation_allowed_times_display');
        if (timesDisplay && data.irrigation_allowed_times) timesDisplay.innerHTML = data.irrigation_allowed_times;

        // Sensor irigasi
        document.getElementById('soil_moisture').innerText = Math.round(data.soil_moisture);
        document.getElementById('tds').innerText = Math.round(data.tds);
        document.getElementById('water_level').innerText = Math.round(data.water_level);

        // Sensor greenhouse
        const temp = parseFloat(data.temperature) || 28;
        const hum = parseFloat(data.humidity) || 65;
        const lux = parseFloat(data.lux) || 10000;
        document.getElementById('temperature').innerText = temp.toFixed(1);
        document.getElementById('humidity').innerText = hum.toFixed(1);
        document.getElementById('lux').innerText = Math.round(lux);

        // Progress bars irigasi
        const moistureBar = document.getElementById('moisture_bar');
        const tdsBar = document.getElementById('tds_bar');
        const levelBar = document.getElementById('level_bar');
        if (moistureBar) moistureBar.style.width = `${Math.min(100, data.soil_moisture)}%`;
        if (tdsBar) tdsBar.style.width = `${Math.min(100, (data.tds / 1500) * 100)}%`;
        if (levelBar) levelBar.style.width = `${Math.min(100, data.water_level)}%`;

        // Progress bars greenhouse
        const tempBar = document.getElementById('temp_bar');
        const humBar = document.getElementById('humidity_bar');
        const luxBar = document.getElementById('lux_bar');
        if (tempBar) tempBar.style.width = `${Math.min(100, ((temp - 15) / 25) * 100)}%`;
        if (humBar) humBar.style.width = `${Math.min(100, hum)}%`;
        if (luxBar) luxBar.style.width = `${Math.min(100, (lux / 60000) * 100)}%`;

        // Badges irigasi
        const soilMin = data.soil_min || 40;
        const soilMax = data.soil_max || 70;
        const moistureEl = document.getElementById('moisture_status');
        if (moistureEl) {
            if (data.soil_moisture < soilMin) { moistureEl.innerHTML = 'KERING'; moistureEl.className = 'sensor-badge danger'; }
            else if (data.soil_moisture > soilMax) { moistureEl.innerHTML = 'BASAH'; moistureEl.className = 'sensor-badge warning'; }
            else { moistureEl.innerHTML = 'LEMBAB'; moistureEl.className = 'sensor-badge normal'; }
        }
        updateBadge('tds_status', data.tds, 500, 1000);
        updateBadge('level_status', data.water_level, 20, 70);

        // Badges greenhouse
        const tempEl = document.getElementById('temp_status');
        if (tempEl) {
            if (temp < 20) { tempEl.innerHTML = 'DINGIN'; tempEl.className = 'sensor-badge danger'; }
            else if (temp <= 32) { tempEl.innerHTML = 'NORMAL'; tempEl.className = 'sensor-badge normal'; }
            else { tempEl.innerHTML = 'PANAS'; tempEl.className = 'sensor-badge warning'; }
        }
        updateBadge('humidity_status', hum, 50, 80);
        const luxEl = document.getElementById('lux_status');
        const targetLux = data.target_lux || 10000;
        if (luxEl) {
            if (lux < targetLux * 0.5) { luxEl.innerHTML = 'KURANG'; luxEl.className = 'sensor-badge danger'; }
            else if (lux <= targetLux * 1.5) { luxEl.innerHTML = 'OPTIMAL'; luxEl.className = 'sensor-badge normal'; }
            else { luxEl.innerHTML = 'BERLEBIH'; luxEl.className = 'sensor-badge warning'; }
        }

        // Grow light badge
        const glBadge = document.getElementById('growlight_status_badge');
        if (glBadge) {
            glBadge.innerText = data.grow_light ? 'ON 💡' : 'OFF';
            glBadge.style.background = data.grow_light ? '#eab308' : '#94a3b8';
        }

        // Grow light lux display
        const luxCurrentDisplay = document.getElementById('lux_current_display');
        if (luxCurrentDisplay) luxCurrentDisplay.innerText = Math.round(lux);

        // Target TDS
        const targetTdsDisplay = document.getElementById('targetTdsDisplay');
        if (targetTdsDisplay) targetTdsDisplay.innerText = data.target_tds || 800;

        // Status sistem
        const sysBadge = document.getElementById('sys_status');
        const sysMsg = document.getElementById('sys_msg');
        if (data.water_level < 20) {
            sysBadge.innerText = 'PERINGATAN'; sysBadge.className = 'status-badge warning';
            sysMsg.innerHTML = '⚠️ Level air rendah, segera isi toren!';
        } else if (temp > 35) {
            sysBadge.innerText = 'SUHU TINGGI'; sysBadge.className = 'status-badge warning';
            sysMsg.innerHTML = '🌡️ Suhu terlalu tinggi, pengembunan aktif!';
        } else if (data.soil_moisture < soilMin) {
            sysBadge.innerText = 'IRIGASI AKTIF'; sysBadge.className = 'status-badge warning';
            sysMsg.innerHTML = '💧 Tanah kering, pompa irigasi menyala';
        } else if (data.tds > 1200) {
            sysBadge.innerText = 'TDS TINGGI'; sysBadge.className = 'status-badge warning';
            sysMsg.innerHTML = '⚠️ Konsentrasi pupuk terlalu tinggi!';
        } else {
            sysBadge.innerText = 'NORMAL'; sysBadge.className = 'status-badge normal';
            sysMsg.innerHTML = '✅ Sistem berjalan dengan baik';
        }

        // Irrigation allowed
        const irrigationAllowedStatus = document.getElementById('irrigation_allowed_status');
        if (irrigationAllowedStatus) {
            if (data.irrigation_allowed) {
                irrigationAllowedStatus.innerHTML = '✅ DIIZINKAN';
                irrigationAllowedStatus.style.background = '#16a34a';
            } else {
                irrigationAllowedStatus.innerHTML = '⛔ DILARANG';
                irrigationAllowedStatus.style.background = '#dc2626';
            }
        }

        // Day badges
        const dayBadge = document.getElementById('dayTypeBadge');
        if (dayBadge) {
            if (data.day_type === 'pemupukan') {
                dayBadge.innerHTML = '🌿 HARI PEMUPUKAN';
                dayBadge.className = 'day-badge fertilizer';
            } else {
                dayBadge.innerHTML = '💧 HARI BIASA (Air Saja)';
                dayBadge.className = 'day-badge normal';
            }
        }
        const pesticideBadge = document.getElementById('dayPesticideBadge');
        if (pesticideBadge) {
            pesticideBadge.style.display = data.day_type_pesticide === 'pestisida' ? 'inline-flex' : 'none';
        }

        // Fertilizer schedule display
        if (data.fertilizer_schedule) {
            fertilizerDays = data.fertilizer_schedule;
            const scheduleText = fertilizerDays.map(d => DAY_NAMES[d]).join(', ');
            const el = document.getElementById('fertilizerScheduleDisplay');
            if (el) el.innerText = scheduleText;
            renderFertilizerDays();
        }

        // Pesticide schedule days
        if (data.pesticide_schedule) {
            pesticideDays = data.pesticide_schedule;
            renderPesticideDays();
        }

        // Dosing
        const savedRate = Number(data.dosing_rate);
        dosingRate = Number.isFinite(savedRate) ? savedRate : 1.5;
        const dosingRateEl = document.getElementById('dosing_rate');
        const calibrateRateEl = document.getElementById('calibrate_rate');
        if (dosingRateEl) dosingRateEl.innerText = dosingRate;
        if (calibrateRateEl) calibrateRateEl.value = dosingRate;
        const totalDoseEl = document.getElementById('total_dose_today');
        if (totalDoseEl) totalDoseEl.innerText = Math.round(Number(data.total_dose_today) || 0);
        if (data.is_dosing_active) {
            const curDoseEl = document.getElementById('current_dose');
            if (curDoseEl) curDoseEl.innerText = Math.round(data.current_dose_ml || 0);
            const target = parseInt(document.getElementById('dose_slider')?.value || 100);
            const percent = Math.min(100, ((data.current_dose_ml || 0) / target) * 100);
            const pfill = document.getElementById('dosing_progress_fill');
            const ptext = document.getElementById('dosing_progress_text');
            if (pfill) pfill.style.width = percent + '%';
            if (ptext) ptext.innerText = Math.round(percent) + '%';
        }

        // Username
        const usernameEl = document.getElementById('username_display');
        if (usernameEl && data.username) usernameEl.innerText = data.username;

        // Kipas & pengembunan auto status
        const fanAutoStatus = document.getElementById('fan_auto_status');
        const mistAutoStatus = document.getElementById('mist_auto_status');
        const tempCurrentDisplay = document.getElementById('temp_current_display');
        if (fanAutoStatus) fanAutoStatus.innerText = data.kipas ? 'ON 🌀' : 'OFF';
        if (mistAutoStatus) mistAutoStatus.innerText = data.pompa_pengembunan ? 'ON 💦' : 'OFF';
        if (tempCurrentDisplay) tempCurrentDisplay.innerText = temp.toFixed(1) + '°C';

        // Render pumps & charts
        renderPumps(data);
        updateChart(data.soil_moisture, data.tds, data.water_level);
        updateGreenhouseChart(temp, hum, lux);

        // Irrigation schedules
        if (data.irrigation_schedules) {
            irrigationSchedules = data.irrigation_schedules;
            renderIrrigationSchedules();
        }
        // Pesticide schedules
        if (data.pesticide_schedules) {
            pesticideSchedules = data.pesticide_schedules;
            renderPesticideSchedules();
        }
        // Growlight schedules
        if (data.growlight_schedules) {
            growlightSchedules = data.growlight_schedules;
            renderGrowlightSchedules();
        }

        // Riwayat
        const now = new Date();
        riwayatData.unshift({
            waktu: `${now.toLocaleDateString('id-ID')} ${now.toLocaleTimeString('id-ID')}`,
            moisture: data.soil_moisture, tds: data.tds, level: data.water_level,
            temp, hum, lux,
            status: data.soil_moisture < soilMin ? 'Irigasi Aktif' : (data.is_dosing_active ? 'Dosing Aktif' : (temp > 35 ? 'Suhu Tinggi' : 'Normal'))
        });
        if (riwayatData.length > 50) riwayatData.pop();
        const tbody = document.getElementById('riwayat-body');
        if (tbody) {
            tbody.innerHTML = riwayatData.map(r => `
                <tr>
                    <td>${r.waktu}</td>
                    <td><strong>${Math.round(r.moisture)}%</strong></td>
                    <td><strong>${Math.round(r.tds)}</strong> ppm</td>
                    <td><strong>${Math.round(r.level)}%</strong></td>
                    <td><strong>${parseFloat(r.temp).toFixed(1)}°C</strong></td>
                    <td><strong>${parseFloat(r.hum).toFixed(1)}%</strong></td>
                    <td><strong>${Math.round(r.lux)}</strong> lux</td>
                    <td><span class="status-badge-small ${r.moisture < soilMin ? 'warning' : 'good'}">${r.status}</span></td>
                </tr>
            `).join('');
        }

    } catch (e) {
        console.error(e);
        showToast('Gagal koneksi ke server', 'error');
    }
}

// ========== DATE TIME ==========
function updateDateTime() {
    const now = new Date();
    const dateStr = `${now.toLocaleDateString('id-ID')} | ${now.toLocaleTimeString('id-ID')}`;
    ['datetime', 'datetime2', 'datetime3'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.innerHTML = `<i class="far fa-calendar-alt"></i> ${dateStr}`;
    });
}

// ========== NAVIGATION ==========
function setupNav() {
    document.querySelectorAll('.nav-item').forEach(nav => {
        nav.addEventListener('click', (e) => {
            e.preventDefault();
            const page = nav.dataset.page;
            document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
            nav.classList.add('active');
            document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
            document.getElementById(`page-${page}`).classList.add('active');
        });
    });
}

// ========== SETUP SETTINGS ==========
function setupSettings() {
    // Setpoint sliders
    document.getElementById('soil_min')?.addEventListener('input', e => {
        document.getElementById('soil_min_val').innerText = e.target.value + '%';
        updateSetpoint('soil_min', e.target.value);
    });
    document.getElementById('soil_max')?.addEventListener('input', e => {
        document.getElementById('soil_max_val').innerText = e.target.value + '%';
        updateSetpoint('soil_max', e.target.value);
    });
    document.getElementById('tds_normal')?.addEventListener('input', e => {
        document.getElementById('tds_normal_val').innerText = e.target.value + ' ppm';
        updateSetpoint('target_tds_normal', e.target.value);
    });

    // Grow light target lux slider
    document.getElementById('target_lux_slider')?.addEventListener('input', e => {
        document.getElementById('target_lux_val').innerText = e.target.value + ' lux';
        updateSetpoint('target_lux', e.target.value);
    });

    // Suhu threshold sliders
    document.getElementById('temp_fan_slider')?.addEventListener('input', e => {
        document.getElementById('temp_fan_val').innerText = e.target.value + '°C';
        updateSetpoint('temp_fan', e.target.value);
    });
    document.getElementById('temp_mist_slider')?.addEventListener('input', e => {
        document.getElementById('temp_mist_val').innerText = e.target.value + '°C';
        updateSetpoint('temp_mist', e.target.value);
    });

    // Dose slider
    document.getElementById('dose_slider')?.addEventListener('input', e => {
        document.getElementById('slider_value').innerText = e.target.value;
    });

    // Dosing buttons
    document.getElementById('btn_dosing_start')?.addEventListener('click', startDosing);
    document.getElementById('btn_dosing_stop')?.addEventListener('click', stopDosing);
    document.getElementById('btn_calibrate')?.addEventListener('click', calibrateDosing);

    // ---- JADWAL IRIGASI ----
    document.getElementById('btn_show_add_form')?.addEventListener('click', () => {
        document.getElementById('addScheduleForm').style.display = 'block';
    });
    document.getElementById('cancel_add_schedule')?.addEventListener('click', () => {
        document.getElementById('addScheduleForm').style.display = 'none';
    });
    document.getElementById('confirm_add_schedule')?.addEventListener('click', () => {
        const hour = parseInt(document.getElementById('new_hour').value);
        const minute = parseInt(document.getElementById('new_minute').value);
        const duration = parseInt(document.getElementById('new_duration').value);
        if (isNaN(hour) || isNaN(minute) || isNaN(duration)) { showToast('Isi semua field!', 'error'); return; }
        irrigationSchedules.push({ hour, minute, duration, active: true });
        renderIrrigationSchedules();
        saveIrrigationSchedules();
        document.getElementById('new_hour').value = 6;
        document.getElementById('new_minute').value = 0;
        document.getElementById('new_duration').value = 15;
        document.getElementById('addScheduleForm').style.display = 'none';
        showToast(`✅ Jadwal irigasi ${hour.toString().padStart(2,'0')}:${minute.toString().padStart(2,'0')} ditambahkan`);
    });

    // ---- JADWAL PESTISIDA ----
    document.getElementById('btn_show_pesticide_form')?.addEventListener('click', () => {
        document.getElementById('addPesticideForm').style.display = 'block';
    });
    document.getElementById('cancel_add_pesticide')?.addEventListener('click', () => {
        document.getElementById('addPesticideForm').style.display = 'none';
    });
    document.getElementById('confirm_add_pesticide')?.addEventListener('click', () => {
        const day = parseInt(document.getElementById('pest_day').value);
        const hour = parseInt(document.getElementById('pest_hour').value);
        const minute = parseInt(document.getElementById('pest_minute').value);
        const duration = parseInt(document.getElementById('pest_duration').value);
        if (isNaN(hour) || isNaN(minute) || isNaN(duration)) { showToast('Isi semua field!', 'error'); return; }
        pesticideSchedules.push({ day, hour, minute, duration, active: true });
        renderPesticideSchedules();
        savePesticideSchedules();
        document.getElementById('addPesticideForm').style.display = 'none';
        showToast(`✅ Jadwal pestisida ${DAY_NAMES[day]} ${hour.toString().padStart(2,'0')}:${minute.toString().padStart(2,'0')} ditambahkan`);
    });

    // ---- GROW LIGHT SCHEDULES ----
    document.getElementById('btn_add_gl_schedule')?.addEventListener('click', () => {
        document.getElementById('addGlScheduleForm').style.display = 'block';
    });
    document.getElementById('cancel_add_gl')?.addEventListener('click', () => {
        document.getElementById('addGlScheduleForm').style.display = 'none';
    });
    document.getElementById('confirm_add_gl')?.addEventListener('click', () => {
        const hour = parseInt(document.getElementById('gl_hour').value);
        const minute = parseInt(document.getElementById('gl_minute').value);
        const duration = parseInt(document.getElementById('gl_duration').value);
        if (isNaN(hour) || isNaN(minute) || isNaN(duration)) { showToast('Isi semua field!', 'error'); return; }
        growlightSchedules.push({ hour, minute, duration, active: true });
        renderGrowlightSchedules();
        saveGrowlightSchedules();
        document.getElementById('addGlScheduleForm').style.display = 'none';
        showToast(`✅ Jadwal grow light ${hour.toString().padStart(2,'0')}:${minute.toString().padStart(2,'0')} ditambahkan`);
    });

    // ---- GROW LIGHT MODE BUTTONS ----
    document.querySelectorAll('.mode-btn-gl').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.mode-btn-gl').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            growlightMode = btn.dataset.mode;
            const manualControls = document.getElementById('growlight_manual_controls');
            if (manualControls) manualControls.style.display = growlightMode === 'manual' ? 'flex' : 'none';
            updateMode('growlight', growlightMode === 'schedule' ? 'auto' : growlightMode);
            showToast(`Grow Light mode: ${growlightMode.toUpperCase()}`);
        });
    });

    // ---- KIPAS & PENGEMBUNAN MODE ----
    document.querySelectorAll('.mode-btn-env').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.mode-btn-env').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            envMode = btn.dataset.mode;
            const manualControls = document.getElementById('env_manual_controls');
            if (manualControls) manualControls.style.display = envMode === 'manual' ? 'flex' : 'none';
            updateMode('pengembunan', envMode);
            showToast(`Kipas & Pengembunan mode: ${envMode.toUpperCase()}`);
        });
    });

    // ---- FERTILIZER DAYS ----
    document.querySelectorAll('.day-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const day = parseInt(btn.dataset.day);
            if (fertilizerDays.includes(day)) {
                fertilizerDays = fertilizerDays.filter(d => d !== day);
            } else {
                fertilizerDays.push(day);
                fertilizerDays.sort((a, b) => a - b);
            }
            renderFertilizerDays();
            saveFertilizerDays();
            showToast('Jadwal pemupukan diperbarui');
        });
    });

    // ---- PESTICIDE DAYS ----
    document.querySelectorAll('.day-btn-p').forEach(btn => {
        btn.addEventListener('click', () => {
            const day = parseInt(btn.dataset.day);
            if (pesticideDays.includes(day)) {
                pesticideDays = pesticideDays.filter(d => d !== day);
            } else {
                pesticideDays.push(day);
                pesticideDays.sort((a, b) => a - b);
            }
            renderPesticideDays();
            savePesticideDays();
            showToast('Jadwal pestisida diperbarui');
        });
    });

    // ---- CHART TYPE ----
    document.getElementById('chart_type')?.addEventListener('change', (e) => {
        chartType = e.target.value;
        initChart();
        if (sensorHistory.time.length > 0) {
            chart.data.labels = [...sensorHistory.time];
            chart.data.datasets[0].data = [...sensorHistory.moisture];
            chart.data.datasets[1].data = [...sensorHistory.tds];
            chart.data.datasets[2].data = [...sensorHistory.level];
            chart.update();
        }
    });

    // ---- SAVE SETTINGS ----
    document.getElementById('save_setting')?.addEventListener('click', () => {
        const interval = parseInt(document.getElementById('refresh_int').value) * 1000;
        notifEnabled = document.getElementById('notif_set').value === 'on';
        if (interval >= 1000) {
            if (refreshInterval) clearInterval(refreshInterval);
            refreshInterval = setInterval(() => { fetchData(); updateDateTime(); }, interval);
            showToast(`Pengaturan disimpan! Refresh setiap ${interval / 1000} detik`);
        }
    });
}

// ========== INIT ==========
function init() {
    console.log('🚀 Inisialisasi Dashboard Greenhouse...');
    initChart();
    initGreenhouseChart();
    setupNav();
    setupSettings();
    fetchData();
    updateDateTime();
    refreshInterval = setInterval(() => { fetchData(); updateDateTime(); }, 2000);
}

document.addEventListener('DOMContentLoaded', init);
