// ================================================================
// DASHBOARD DESALINASI - ELEGAN BIRU PUTIH ORANGE (FIXED)
// ================================================================

let chart = null;
let currentChartMode = 'suhu';
let currentMode = 'AUTO';

// ===== INIT =====
document.addEventListener('DOMContentLoaded', function() {
    console.log('🚀 Dashboard siap!');
    initChart();
    loadMode();
    updateDashboard();
    updateClock();
    setInterval(updateDashboard, 3000);
    setInterval(updateClock, 1000);
    setInterval(checkESPStatus, 10000);
});

// ===== CLOCK =====
function updateClock() {
    const now = new Date();
    document.getElementById('clock').textContent = now.toLocaleTimeString('id-ID', {
        hour: '2-digit', minute: '2-digit'
    });
    document.getElementById('date').textContent = now.toLocaleDateString('id-ID', {
        day: '2-digit', month: '2-digit', year: 'numeric'
    });
}

// ===== CHART =====
function initChart() {
    const ctx = document.getElementById('mainChart').getContext('2d');
    chart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                { label: 'Suhu Wadah (°C)', data: [], borderColor: '#f97316', backgroundColor: 'rgba(249,115,22,0.04)', borderWidth: 2.5, pointRadius: 0, tension: 0.3, fill: true },
                { label: 'Suhu Air Laut (°C)', data: [], borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,0.04)', borderWidth: 2.5, pointRadius: 0, tension: 0.3, fill: true },
                { label: 'Suhu Air Hasil (°C)', data: [], borderColor: '#059669', backgroundColor: 'rgba(5,150,105,0.04)', borderWidth: 2.5, pointRadius: 0, tension: 0.3, fill: true },
                { label: 'TDS (ppm)', data: [], borderColor: '#7c3aed', backgroundColor: 'rgba(124,58,237,0.04)', borderWidth: 2.5, pointRadius: 0, tension: 0.3, fill: true, hidden: true },
                { label: 'Daya (W)', data: [], borderColor: '#dc2626', backgroundColor: 'rgba(220,38,38,0.04)', borderWidth: 2.5, pointRadius: 0, tension: 0.3, fill: true, hidden: true }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'top',
                    labels: { color: '#6a7f9f', boxWidth: 12, padding: 12, usePointStyle: true, pointStyle: 'circle' }
                }
            },
            scales: {
                x: { grid: { color: 'rgba(0,0,0,0.04)' }, ticks: { color: '#8a9fbf', maxTicksLimit: 12 } },
                y: { grid: { color: 'rgba(0,0,0,0.04)' }, ticks: { color: '#8a9fbf' } }
            },
            interaction: { intersect: false, mode: 'index' }
        }
    });
    console.log('📊 Chart siap!');
}

// ===== TOGGLE CHART =====
function toggleChart(mode) {
    currentChartMode = mode;
    document.querySelectorAll('.chart-btn').forEach(b => b.classList.remove('active'));
    const map = { suhu: 'btnSuhu', tds: 'btnTds', daya: 'btnDaya', semua: 'btnSemua' };
    document.getElementById(map[mode]).classList.add('active');

    chart.data.datasets.forEach(ds => {
        if (mode === 'suhu') ds.hidden = !ds.label.includes('Suhu');
        else if (mode === 'tds') ds.hidden = !ds.label.includes('TDS');
        else if (mode === 'daya') ds.hidden = !ds.label.includes('Daya');
        else ds.hidden = false;
    });
    chart.update();
}

// ===== LOAD MODE =====
function loadMode() {
    fetch('/api/mode')
        .then(r => r.json())
        .then(data => {
            currentMode = data.mode || 'AUTO';
            updateModeUI(currentMode);
            console.log('📌 Mode saat ini:', currentMode);
        })
        .catch(err => console.error('❌ Gagal load mode:', err));
}

// ===== SET MODE =====
function setMode(mode) {
    console.log('🔘 Tombol mode diklik:', mode);
    
    fetch('/api/mode', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: mode })
    })
    .then(r => r.json())
    .then(data => {
        if (data.status === 'success') {
            currentMode = mode;
            updateModeUI(mode);
            showToast('✅ Mode berubah ke: ' + mode, 'success');
            console.log('📌 Mode berhasil diubah ke:', mode);
        } else {
            showToast('❌ Gagal mengubah mode', 'error');
        }
    })
    .catch(err => {
        console.error('❌ Error set mode:', err);
        showToast('❌ Gagal koneksi ke server', 'error');
    });
}

// ===== UPDATE MODE UI =====
function updateModeUI(mode) {
    const btnAuto = document.getElementById('btnAuto');
    const btnManual = document.getElementById('btnManual');
    const modeStatus = document.getElementById('modeStatus');
    const manualHint = document.getElementById('manualHint');

    btnAuto.classList.toggle('active', mode === 'AUTO');
    btnManual.classList.toggle('active', mode === 'MANUAL');

    modeStatus.textContent = mode;
    modeStatus.className = 'mode-status ' + (mode === 'AUTO' ? 'auto' : 'manual');

    manualHint.textContent = mode === 'AUTO' ? '(Mode AUTO)' : '(Mode MANUAL)';
    manualHint.className = 'manual-hint' + (mode === 'MANUAL' ? ' active' : '');

    const isManual = mode === 'MANUAL';
    document.querySelectorAll('.actuator-buttons button').forEach(btn => {
        btn.disabled = !isManual;
    });

    console.log('🎯 UI mode diupdate ke:', mode);
}

// ===== SEND COMMAND (START/STOP/RESET) =====
function sendCommand(command) {
    console.log('📤 Kirim perintah:', command);
    
    fetch('/api/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actuator: command, state: 1 })
    })
    .then(r => r.json())
    .then(data => {
        if (data.status === 'success') {
            const msg = {
                'start': '▶ Sistem START',
                'stop': '⏹ Sistem STOP',
                'reset': '↻ Sistem RESET'
            } [command];
            showToast('✅ ' + msg, 'success');
            console.log('✅ Perintah terkirim:', command);
        } else {
            showToast('❌ Gagal kirim perintah', 'error');
        }
    })
    .catch(err => {
        console.error('❌ Error:', err);
        showToast('❌ Gagal koneksi ke server', 'error');
    });
}

// ================================================================
// ===== CONTROL ACTUATOR (HANYA DI MODE MANUAL) =====
// ================================================================
function controlActuator(actuator, state) {
    // Cek mode
    if (currentMode !== 'MANUAL') {
        showToast('⚠️ Aktifkan mode MANUAL terlebih dahulu!', 'warning');
        return;
    }

    console.log('🎮 Kontrol aktuator:', actuator, '→', state);

    // ===== UPDATE ANIMASI LANGSUNG =====
    const statusMap = {
        'pompa': { id: 'actPompa', onText: 'ON', offText: 'OFF', type: 'pompa' },
        'heater': { id: 'actHeater', onText: 'ON', offText: 'OFF', type: 'heater' },
        'solenoid': { id: 'actSolenoid', onText: 'BUKA', offText: 'TUTUP', type: 'solenoid' }
    };
    
    const item = statusMap[actuator];
    if (item) {
        // Update teks status
        const statusEl = document.getElementById(item.id);
        if (statusEl) {
            statusEl.textContent = state ? item.onText : item.offText;
            statusEl.className = 'actuator-status ' + (state ? (actuator === 'solenoid' ? 'open' : 'on') : 'off');
        }
        // Update animasi card
        updateActuatorCard(item.id, state, item.type);
    }

    // ===== KIRIM PERINTAH KE ESP32 =====
    fetch('/api/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actuator: actuator, state: state })
    })
    .then(r => r.json())
    .then(data => {
        if (data.status === 'success') {
            const statusText = state ? (actuator === 'solenoid' ? 'BUKA' : 'ON') : (actuator === 'solenoid' ? 'TUTUP' : 'OFF');
            showToast(`✅ ${actuator} → ${statusText}`, 'success');
            console.log('✅ Aktuator terkontrol:', actuator, '→', statusText);
        } else {
            showToast('❌ Gagal kontrol ' + actuator, 'error');
        }
    })
    .catch(err => {
        console.error('❌ Error:', err);
        showToast('❌ Gagal koneksi ke server', 'error');
    });
}

// ===== UPDATE DASHBOARD =====
function updateDashboard() {
    fetch('/api/latest')
        .then(r => r.json())
        .then(data => {
            updateSensors(data);
            // Update aktuator dari data ESP32 (untuk AUTO mode)
            updateActuators(data);
            updateStatusBadge(data);
        })
        .catch(() => {});

    fetch('/api/history')
        .then(r => r.json())
        .then(data => {
            updateChart(data);
            updateTable(data);
            document.getElementById('historyCount').textContent = `Total: ${data.length} data`;
            document.getElementById('historyBadge').textContent = data.length;
        })
        .catch(() => {});
}

// ===== UPDATE SENSORS =====
function updateSensors(d) {
    const set = (id, val, fmt) => {
        const el = document.getElementById(id);
        if (el) {
            if (val !== undefined && val !== null && val !== -100) {
                el.innerHTML = fmt ? fmt(val) : val;
            } else {
                el.innerHTML = '--';
            }
        }
    };

    // ===== FIX: HAPUS DIMMER DARI SENSOR GRID =====
    const sensorData = [
        { id: 'suhuAirLaut', val: d.suhu_air_laut, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">°C</span>', border: 'blue' },
        { id: 'suhuWadah', val: d.suhu_wadah, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">°C</span>', border: 'orange' },
        { id: 'suhuAirHasil', val: d.suhu_air_hasil, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">°C</span>', border: 'green' },
        { id: 'tds', val: d.tds, fmt: v => v.toFixed(0) + ' <span class="sensor-unit">ppm</span>', border: 'purple' },
        { id: 'ph', val: d.ph, fmt: v => v.toFixed(2) + ' <span class="sensor-unit">pH</span>', border: 'purple' },
        { id: 'turbidity', val: d.turbidity, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">NTU</span>', border: 'teal' },
        { id: 'berat', val: d.berat_air_hasil, fmt: v => v.toFixed(0) + ' <span class="sensor-unit">g</span>', border: 'green' },
        { id: 'ketinggian', val: d.ketinggian, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">cm</span>', border: 'blue' },
        { id: 'daya', val: d.daya, fmt: v => v.toFixed(0) + ' <span class="sensor-unit">W</span>', border: 'yellow' },
        { id: 'tegangan', val: d.tegangan, fmt: v => v.toFixed(1) + ' <span class="sensor-unit">V</span>', border: 'blue' },
        { id: 'arus', val: d.arus, fmt: v => v.toFixed(2) + ' <span class="sensor-unit">A</span>', border: 'pink' }
        // DIMMER DIHAPUS!
    ];

    const grid = document.getElementById('sensorGrid');
    if (grid) {
        grid.innerHTML = sensorData.map(s => `
            <div class="sensor-card ${s.border}-border">
                <span class="sensor-icon">${getSensorIcon(s.id)}</span>
                <div class="sensor-name">${getSensorName(s.id)}</div>
                <div class="sensor-value">${s.val !== undefined && s.val !== null && s.val !== -100 ? (s.fmt ? s.fmt(s.val) : s.val) : '--'}</div>
                <div class="sensor-status good">● Normal</div>
            </div>
        `).join('');
    }

    set('tdsStat', d.tds, v => v.toFixed(0) + ' <span class="stat-unit">ppm</span>');
    set('phStat', d.ph || 0, v => v.toFixed(2) + ' <span class="stat-unit">pH</span>');
    const level = d.ketinggian || 0;
    const levelPercent = Math.min(Math.max((level / 8) * 100, 0), 100);
    set('levelStat', levelPercent, v => v.toFixed(0) + ' <span class="stat-unit">%</span>');
    set('suhuStat', d.suhu_wadah, v => v.toFixed(1) + ' <span class="stat-unit">°C</span>');
    set('dayaStat', d.daya, v => v.toFixed(0) + ' <span class="stat-unit">W</span>');
    set('teganganStat', d.tegangan, v => v.toFixed(1) + ' <span class="stat-unit">V</span>');
    set('arusStat', d.arus, v => v.toFixed(2) + ' <span class="stat-unit">A</span>');
}

function getSensorIcon(id) {
    const icons = {
        'suhuAirLaut': '🌡️', 'suhuWadah': '🔥', 'suhuAirHasil': '💧',
        'tds': '🧪', 'turbidity': '☁️', 'berat': '⚖️',
        'ketinggian': '📏', 'daya': '⚡', 'tegangan': '🔌',
        'arus': '⚡', 'ph': '🧪'
    };
    return icons[id] || '📊';
}

function getSensorName(id) {
    const names = {
        'suhuAirLaut': 'Suhu Air Laut', 'suhuWadah': 'Suhu Wadah',
        'suhuAirHasil': 'Suhu Air Hasil', 'tds': 'TDS',
        'turbidity': 'Kekeruhan', 'berat': 'Berat Air Hasil',
        'ketinggian': 'Ketinggian Air', 'daya': 'Daya Heater',
        'tegangan': 'Tegangan', 'arus': 'Arus',
        'ph': 'pH'
    };
    return names[id] || id;
}

// ===== UPDATE ACTUATORS (DARI DATA ESP32) =====
function updateActuators(d) {
    const update = (id, val, onText, offText, onClass, offClass) => {
        const el = document.getElementById(id);
        if (el) {
            const isOn = val === 1 || val === true;
            el.textContent = isOn ? onText : offText;
            el.className = 'actuator-status ' + (isOn ? onClass : offClass);
        }
    };
    update('actPompa', d.status_pompa, 'ON', 'OFF', 'on', 'off');
    update('actHeater', d.status_heater, 'ON', 'OFF', 'on', 'off');
    update('actSolenoid', d.status_solenoid, 'BUKA', 'TUTUP', 'open', 'off');
    
    // Update animasi dari data ESP32 (AUTO mode)
    updateActuatorCard('actPompa', d.status_pompa, 'pompa');
    updateActuatorCard('actHeater', d.status_heater, 'heater');
    updateActuatorCard('actSolenoid', d.status_solenoid, 'solenoid');
}

// ===== FUNGSI ANIMASI AKTUATOR (FIXED) =====
function updateActuatorCard(statusId, isOn, type) {
    // Cari card berdasarkan status ID
    const card = document.querySelector(`.actuator-card`);
    // Atau cari berdasarkan parent dari status element
    const statusEl = document.getElementById(statusId);
    if (!statusEl) {
        console.log('❌ Status element tidak ditemukan:', statusId);
        return;
    }
    
    const card = statusEl.closest('.actuator-card');
    if (!card) {
        console.log('❌ Card tidak ditemukan untuk:', statusId);
        return;
    }
    
    // Hapus semua class animasi
    card.classList.remove('on-pompa', 'on-heater', 'on-solenoid', 'off');
    
    // Tambahkan class sesuai state
    if (isOn === 1 || isOn === true) {
        card.classList.add('on-' + type);
        console.log('🎨 ANIMASI ON:', type, 'untuk', statusId);
    } else {
        card.classList.add('off');
        console.log('🎨 ANIMASI OFF:', type, 'untuk', statusId);
    }
}

// ===== UPDATE STATUS BADGE =====
function updateStatusBadge(d) {
    const el = document.getElementById('statusBadge');
    if (el) {
        if (d.esp_connected) {
            el.innerHTML = '<span class="dot"></span> Sistem Aktif';
            el.className = 'status-badge online';
        } else {
            el.innerHTML = '<span class="dot"></span> Sistem Offline';
            el.className = 'status-badge offline';
        }
    }
    
    const footerText = document.getElementById('espStatusText');
    if (footerText) {
        if (d.esp_connected) {
            footerText.innerHTML = '✅ <strong>Terhubung</strong>';
            footerText.style.color = '#059669';
        } else {
            footerText.innerHTML = '❌ <strong>Putus</strong>';
            footerText.style.color = '#dc2626';
        }
    }
}

// ===== CHECK ESP STATUS =====
function checkESPStatus() {
    fetch('/api/status')
        .then(r => r.json())
        .then(data => {
            const footerText = document.getElementById('espStatusText');
            const badge = document.getElementById('statusBadge');
            
            if (footerText) {
                if (data.connected) {
                    footerText.innerHTML = '✅ <strong>Terhubung</strong>';
                    footerText.style.color = '#059669';
                } else {
                    footerText.innerHTML = '❌ <strong>Putus</strong>';
                    footerText.style.color = '#dc2626';
                }
            }
            if (badge) {
                if (data.connected) {
                    badge.innerHTML = '<span class="dot"></span> Sistem Aktif';
                    badge.className = 'status-badge online';
                } else {
                    badge.innerHTML = '<span class="dot"></span> Sistem Offline';
                    badge.className = 'status-badge offline';
                }
            }
        })
        .catch(() => {
            const footerText = document.getElementById('espStatusText');
            const badge = document.getElementById('statusBadge');
            if (footerText) {
                footerText.innerHTML = '⏳ <strong>Menunggu...</strong>';
                footerText.style.color = '#8a9fbf';
            }
            if (badge) {
                badge.innerHTML = '<span class="dot"></span> Sistem Offline';
                badge.className = 'status-badge offline';
            }
        });
}

// ===== UPDATE CHART =====
function updateChart(data) {
    if (!data || data.length === 0 || !chart) return;
    const slice = data.slice(-50);
    chart.data.labels = slice.map(d => d.time || '');
    chart.data.datasets[0].data = slice.map(d => d.suhu_wadah || 0);
    chart.data.datasets[1].data = slice.map(d => d.suhu_air_laut || 0);
    chart.data.datasets[2].data = slice.map(d => d.suhu_air_hasil || 0);
    chart.data.datasets[3].data = slice.map(d => d.tds || 0);
    chart.data.datasets[4].data = slice.map(d => d.daya || 0);
    chart.update();
}

// ===== UPDATE TABLE (FIXED: TAMBAH pH) =====
function updateTable(data) {
    const tbody = document.getElementById('historyBody');
    if (!tbody) return;
    if (!data || data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="12" style="text-align:center;color:#999;padding:30px;">Belum ada data</td></tr>';
        return;
    }
    const states = ['IDLE', 'FILLING', 'HEATING', 'DESALINATION', 'DRAINING', 'COMPLETE'];
    let html = '';
    data.slice(-50).reverse().forEach(d => {
        const s = states[d.state] || 'IDLE';
        html += `<tr>
            <td>${d.time || '--'}</td>
            <td>${d.tds?.toFixed(0) || '--'}</td>
            <td>${d.ph?.toFixed(2) || '--'}</td> <!-- FIX: TAMBAH pH -->
            <td>${d.suhu_wadah?.toFixed(1) || '--'}</td>
            <td>${d.turbidity?.toFixed(1) || '--'}</td>
            <td>${d.berat_air_hasil?.toFixed(0) || '--'}</td>
            <td>${d.ketinggian?.toFixed(1) || '--'}</td>
            <td>${d.daya?.toFixed(0) || '--'}</td>
            <td><span class="state-badge state-${s.toLowerCase()}">${s}</span></td>
            <td class="${d.status_pompa ? 'status-on' : 'status-off'}">${d.status_pompa ? 'ON' : 'OFF'}</td>
            <td class="${d.status_heater ? 'status-on' : 'status-off'}">${d.status_heater ? 'ON' : 'OFF'}</td>
            <td class="${d.status_solenoid ? 'status-open' : 'status-off'}">${d.status_solenoid ? 'BUKA' : 'TUTUP'}</td>
        </tr>`;
    });
    tbody.innerHTML = html;
}

// ===== EXPORT (FIXED: TAMBAH pH) =====
function exportData() {
    fetch('/api/export')
        .then(r => r.json())
        .then(data => {
            if (!data || data.length === 0) {
                showToast('⚠️ Tidak ada data', 'warning');
                return;
            }
            // FIX: Tambah pH di header dan data
            let csv = 'Waktu,TDS(ppm),pH,Suhu(°C),Turbidity(NTU),Berat(g),Ketinggian(cm),Daya(W),State,Pompa,Heater,Solenoid\n';
            const states = ['IDLE', 'FILLING', 'HEATING', 'DESALINATION', 'DRAINING', 'COMPLETE'];
            data.forEach(d => {
                csv += `${d.time || ''},${d.tds || 0},${d.ph?.toFixed(2) || 0},${d.suhu_wadah || 0},${d.turbidity || 0},${d.berat_air_hasil || 0},${d.ketinggian || 0},${d.daya || 0},${states[d.state] || 'IDLE'},${d.status_pompa ? 'ON' : 'OFF'},${d.status_heater ? 'ON' : 'OFF'},${d.status_solenoid ? 'BUKA' : 'TUTUP'}\n`;
            });
            const a = document.createElement('a');
            a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
            a.download = `desalinasi_${new Date().toISOString().slice(0,10)}.csv`;
            a.click();
            showToast('✅ Data berhasil diekspor!', 'success');
        })
        .catch(() => {
            showToast('❌ Gagal export data', 'error');
        });
}

// ===== CLEAR HISTORY =====
function clearHistory() {
    if (!confirm('Yakin ingin menghapus semua riwayat data?')) return;
    fetch('/api/clear_history', { method: 'POST' })
        .then(() => {
            showToast('🗑️ Riwayat dihapus!', 'success');
            updateDashboard();
        })
        .catch(() => {
            showToast('❌ Gagal hapus riwayat', 'error');
        });
}

// ===== TOAST =====
function showToast(msg, type) {
    const container = document.getElementById('toastContainer');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = 'toast ' + (type || '');
    toast.textContent = msg;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
}

// ===== MENU NAVIGATION =====
function showMenu(menu, element) {
    console.log('📌 Menu diklik:', menu);
    
    document.querySelectorAll('.nav-item').forEach(el => {
        el.classList.remove('active');
    });
    
    if (element) {
        element.classList.add('active');
    }
    
    if (menu === 'riwayat') {
        const section = document.getElementById('historySection');
        if (section) {
            section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        showToast('📋 Membuka Riwayat Data');
    } else if (menu === 'pengaturan') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
        showToast('⚙️ Membuka Pengaturan');
        alert('⚙️ PENGATURAN\n\nFitur yang tersedia:\n1. Export Data (CSV)\n2. Hapus Riwayat\n3. Mode AUTO/MANUAL');
    } else {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
}

console.log('✅ Menu navigation siap!');
console.log('✅ JavaScript dashboard siap!');