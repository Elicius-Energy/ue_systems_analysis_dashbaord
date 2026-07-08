/* ══════════════════════════════════════════════════════════════
   UE Systems — Vibration Analysis Dashboard
   Frontend Application Logic
   ══════════════════════════════════════════════════════════════ */

// ── WebSocket ──────────────────────────────────────────────────
const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
const wsUrl = `${wsProtocol}//${window.location.host}/ws`;
let socket = null;

// ── State ──────────────────────────────────────────────────────
const state = {
    activeView: 'fft',
    liveDataEnabled: true,
    fftSize: 4096,
    windowFn: 'Hanning',
    avgMode: 'none',
    cursors: {
        c1: { enabled: false, freq: 0, db: 0, index: -1 },
        c2: { enabled: false, freq: 0, db: 0, index: -1 }
    },
    harmonics: { enabled: false, count: 0 },
    overlays: [null, null, null, null],
    overlayVisible: [true, true, true, true],
    bearing: {
        rpm: 1735, balls: 8, ballDia: 7.5, pitchDia: 39.0, contactAngle: 0,
        frequencies: null,
        faultC1: 'off', faultC2: 'off', faultHarm: 'off'
    },
    recording: false,
    recordingHasData: false,
    latestData: null,
    sidebarCollapsed: false,
    chartsInitialized: { fft: false, time: false, dualTime: false, dualFft: false, waterfall: false },
    tonePlayer: { playing: false, oscillator: null, gainNode: null }
};

const OVERLAY_COLORS = ['#f59e0b', '#ef4444', '#a855f7', '#14b8a6'];

// ── DOM References ─────────────────────────────────────────────
const $ = (id) => document.getElementById(id);
const statusIndicator = $('connection-status');
const liveBadge = $('live-badge');

// Header stats
const valAcq = $('val-acq');
const valFs = $('val-fs');
const valPeak = $('val-peak');
const valRms = $('val-rms');
const valCrest = $('val-crest');
const valPP = $('val-pp');
const valKurtosis = $('val-kurtosis');

// Extended stats
const statSkewness = $('stat-skewness');
const statKurtosis = $('stat-kurtosis');
const statEntropy = $('stat-entropy');
const statSNR = $('stat-snr');
const statTHD = $('stat-thd');
const statNoise = $('stat-noise');
const statDC = $('stat-dc');
const statEnergy = $('stat-energy');

// Cursor readouts
const cursor1Freq = $('cursor1-freq');
const cursor1Db = $('cursor1-db');
const cursor2Freq = $('cursor2-freq');
const cursor2Db = $('cursor2-db');
const cursorDeltaFreq = $('cursor-delta-freq');
const cursorDeltaDb = $('cursor-delta-db');

// Bearing readouts
const bearingBPFO = $('bearing-bpfo');
const bearingBPFI = $('bearing-bpfi');
const bearingBSF = $('bearing-bsf');
const bearingFTF = $('bearing-ftf');

// ── Plotly Configuration ───────────────────────────────────────
const plotConfig = {
    responsive: true,
    displayModeBar: true,
    modeBarButtonsToRemove: ['sendDataToCloud', 'lasso2d', 'select2d'],
    displaylogo: false
};

const CHART_COLORS = {
    grid: 'rgba(100,116,139,0.12)',
    zeroline: 'rgba(100,116,139,0.18)',
    line: 'rgba(100,116,139,0.15)',
    font: '#475569',
    trace: '#2563eb',
    traceFill: 'rgba(37,99,235,0.08)',
    traceGreen: '#059669',
    hoverBg: '#f1f5f9',
    hoverBorder: '#cbd5e1',
    hoverFont: '#1e293b'
};

function makeCommonLayout() {
    return {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: CHART_COLORS.font, family: 'Inter, sans-serif', size: 11 },
        margin: { t: 8, r: 16, l: 52, b: 36 },
        xaxis: {
            gridcolor: CHART_COLORS.grid,
            zerolinecolor: CHART_COLORS.zeroline,
            linecolor: CHART_COLORS.line,
            tickfont: { family: 'JetBrains Mono, monospace', size: 10, color: CHART_COLORS.font }
        },
        yaxis: {
            gridcolor: CHART_COLORS.grid,
            zerolinecolor: CHART_COLORS.zeroline,
            linecolor: CHART_COLORS.line,
            tickfont: { family: 'JetBrains Mono, monospace', size: 10, color: CHART_COLORS.font }
        },
        hoverlabel: {
            bgcolor: CHART_COLORS.hoverBg,
            bordercolor: CHART_COLORS.hoverBorder,
            font: { family: 'JetBrains Mono, monospace', size: 11, color: CHART_COLORS.hoverFont }
        }
    };
}

// ── Chart Initialization ───────────────────────────────────────
function initChart(chartId, type) {
    const layout = makeCommonLayout();

    if (type === 'fft' || type === 'dualFft') {
        const traces = [{
            x: [], y: [],
            type: 'scatter', mode: 'lines',
            line: { color: CHART_COLORS.trace, width: 1.2 },
            fill: 'tozeroy',
            fillcolor: CHART_COLORS.traceFill,
            name: 'FFT',
            hovertemplate: '%{x:.1f} Hz<br>%{y:.1f} dB<extra></extra>'
        }];
        Plotly.newPlot(chartId, traces, {
            ...layout,
            xaxis: { ...layout.xaxis, title: { text: 'Frequency (Hz)', font: { size: 11 } } },
            yaxis: { ...layout.yaxis, title: { text: 'Amplitude (dB)', font: { size: 11 } } },
            shapes: [],
            showlegend: false
        }, plotConfig);

        document.getElementById(chartId).on('plotly_click', (eventData) => {
            if (eventData.points && eventData.points.length > 0) {
                handleChartClick(eventData.points[0], 'fft');
            }
        });
    }
    else if (type === 'time' || type === 'dualTime') {
        const traces = [{
            x: [], y: [],
            type: 'scatter', mode: 'lines',
            line: { color: CHART_COLORS.traceGreen, width: 1.2 },
            name: 'Acceleration',
            hovertemplate: '%{x:.4f} s<br>%{y:.4f} g<extra></extra>'
        }];
        Plotly.newPlot(chartId, traces, {
            ...layout,
            xaxis: { ...layout.xaxis, title: { text: 'Time (s)', font: { size: 11 } } },
            yaxis: { ...layout.yaxis, title: { text: 'Acceleration (g)', font: { size: 11 } } },
            shapes: [],
            showlegend: false
        }, plotConfig);
    }
    else if (type === 'waterfall') {
        const traces = [{
            z: [[]],
            type: 'heatmap',
            colorscale: [
                [0, '#f8fafc'],
                [0.15, '#bfdbfe'],
                [0.3, '#60a5fa'],
                [0.5, '#2563eb'],
                [0.7, '#1d4ed8'],
                [0.85, '#1e3a5f'],
                [1.0, '#0f172a']
            ],
            showscale: true,
            colorbar: {
                title: { text: 'dB', font: { size: 10 } },
                tickfont: { family: 'JetBrains Mono, monospace', size: 9 },
                thickness: 12,
                len: 0.8
            },
            hovertemplate: 'Freq bin: %{x}<br>Frame: %{y}<br>%{z:.1f} dB<extra></extra>'
        }];
        Plotly.newPlot(chartId, traces, {
            ...layout,
            xaxis: { ...layout.xaxis, title: { text: 'Frequency Bin', font: { size: 11 } } },
            yaxis: { ...layout.yaxis, title: { text: 'Acquisition Frame', font: { size: 11 } }, autorange: 'reversed' }
        }, plotConfig);
    }
}

// Initialize default chart
initChart('fft-chart', 'fft');
state.chartsInitialized.fft = true;

// ── View Switching ─────────────────────────────────────────────
const viewPanels = document.querySelectorAll('.view-panel');
const tabBtns = document.querySelectorAll('.tab-btn');

function switchView(viewName) {
    state.activeView = viewName;

    tabBtns.forEach(btn => {
        btn.classList.toggle('active', btn.dataset.view === viewName);
    });

    viewPanels.forEach(panel => {
        panel.classList.toggle('active-view', panel.id === `view-${viewName}`);
    });

    if (viewName === 'time' && !state.chartsInitialized.time) {
        initChart('time-chart', 'time');
        state.chartsInitialized.time = true;
    }
    if (viewName === 'dual') {
        if (!state.chartsInitialized.dualTime) {
            initChart('dual-time-chart', 'dualTime');
            state.chartsInitialized.dualTime = true;
        }
        if (!state.chartsInitialized.dualFft) {
            initChart('dual-fft-chart', 'dualFft');
            state.chartsInitialized.dualFft = true;
        }
    }
    if (viewName === 'waterfall' && !state.chartsInitialized.waterfall) {
        initChart('waterfall-chart', 'waterfall');
        state.chartsInitialized.waterfall = true;
    }

    requestAnimationFrame(() => {
        getActiveChartIds().forEach(id => {
            const el = document.getElementById(id);
            if (el && el.data) Plotly.Plots.resize(id);
        });
    });

    if (state.latestData) updateCharts(state.latestData);
}

function getActiveChartIds() {
    switch (state.activeView) {
        case 'fft': return ['fft-chart'];
        case 'time': return ['time-chart'];
        case 'dual': return ['dual-time-chart', 'dual-fft-chart'];
        case 'waterfall': return ['waterfall-chart'];
        default: return [];
    }
}

tabBtns.forEach(btn => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
});

// ── Sidebar Toggle ─────────────────────────────────────────────
$('sidebar-toggle').addEventListener('click', () => {
    state.sidebarCollapsed = !state.sidebarCollapsed;
    $('sidebar').classList.toggle('collapsed', state.sidebarCollapsed);
    setTimeout(() => {
        getActiveChartIds().forEach(id => {
            const el = document.getElementById(id);
            if (el && el.data) Plotly.Plots.resize(id);
        });
    }, 300);
});

// ── WebSocket Connection ───────────────────────────────────────
function sendCommand(cmd) {
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify(cmd));
    }
}

function connectWebSocket() {
    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
        statusIndicator.classList.add('connected');
        liveBadge.textContent = 'LIVE';
        console.log('WebSocket connected');
    };

    socket.onclose = () => {
        statusIndicator.classList.remove('connected');
        liveBadge.textContent = 'OFFLINE';
        console.log('WebSocket disconnected. Reconnecting in 3s...');
        setTimeout(connectWebSocket, 3000);
    };

    socket.onerror = () => {
        statusIndicator.classList.remove('connected');
    };

    socket.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.type === 'data') {
                if (!state.liveDataEnabled) return; // Drop packet if paused for offline analysis
                state.latestData = data;
                updateDashboard(data);
            } else if (data.type === 'offline_data') {
                state.latestData = data;
                updateDashboard(data);
            } else if (data.type === 'bearing_result') {
                handleBearingResult(data.data);
            } else if (data.type === 'wav_status') {
                handleWavStatus(data);
            }
        } catch (e) {
            console.error('Parse error:', e);
        }
    };
}

// ── Dashboard Update ───────────────────────────────────────────
function flashValue(el) {
    el.classList.remove('value-updated');
    void el.offsetWidth;
    el.classList.add('value-updated');
}

function fmt(v, digits = 4) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    const num = Number(v);
    const abs = Math.abs(num);
    if (abs > 0 && abs < 0.001) {
        return num.toExponential(2);
    }
    return num.toFixed(digits);
}

function fmtSci(v) {
    return fmt(v, 4); // now redundant since fmt does it, but kept for compatibility
}

function updateDashboard(data) {
    updateStat(valAcq, data.acq_num ?? '—');
    updateStat(valFs, data.fs ? `${data.fs} Hz` : '—');

    if (data.stats) {
        const s = data.stats;
        updateStat(valPeak, fmt(s.peak, 4));
        updateStat(valRms, fmt(s.rms, 4));
        updateStat(valCrest, fmt(s.crest_factor, 2));
        updateStat(valPP, fmt(s.peak_to_peak, 4));
        updateStat(valKurtosis, fmt(s.kurtosis, 2));

        updateStat(statSkewness, fmt(s.skewness, 3));
        updateStat(statKurtosis, fmt(s.kurtosis, 3));
        updateStat(statEntropy, fmt(s.entropy, 3));
        updateStat(statSNR, fmt(s.snr, 1) + ' dB');
        updateStat(statTHD, fmt(s.thd, 4));
        updateStat(statNoise, fmtSci(s.noise_floor));
        updateStat(statDC, fmtSci(s.dc_offset));
        updateStat(statEnergy, fmtSci(s.total_energy));
    }

    // WAV recording — update from data broadcast (secondary source)
    if (data.wav_recording !== undefined) {
        updateRecordingUI(data.wav_recording, data.wav_duration || 0);
    }

    updateCharts(data);
}

function updateStat(el, value) {
    if (el && el.textContent !== String(value)) {
        el.textContent = value;
        flashValue(el);
    }
}

// ── Chart Updates ──────────────────────────────────────────────
function updateCharts(data) {
    const view = state.activeView;

    if (view === 'fft' && data.freq_axis && data.mag_db) {
        updateFFTChart('fft-chart', data);
    }
    else if (view === 'time' && data.time_data && data.fs) {
        updateTimeChart('time-chart', data);
    }
    else if (view === 'dual') {
        if (data.time_data && data.fs) updateTimeChart('dual-time-chart', data);
        if (data.freq_axis && data.mag_db) updateFFTChart('dual-fft-chart', data);
    }
    else if (view === 'waterfall' && data.waterfall) {
        updateWaterfallChart(data);
    }
}

function updateFFTChart(chartId, data) {
    const el = document.getElementById(chartId);
    if (!el || !el.data) return;

    // Remove old overlay traces (keep only trace 0)
    while (el.data.length > 1) {
        Plotly.deleteTraces(chartId, el.data.length - 1);
    }

    // Update main trace
    Plotly.update(chartId, { x: [data.freq_axis], y: [data.mag_db] }, {}, [0]);

    // Add overlay traces
    for (let i = 0; i < 4; i++) {
        if (state.overlays[i] && state.overlayVisible[i]) {
            Plotly.addTraces(chartId, {
                x: state.overlays[i].freq_axis,
                y: state.overlays[i].mag_db,
                type: 'scatter',
                mode: 'lines',
                line: { color: OVERLAY_COLORS[i], width: 1, dash: 'dot' },
                name: `Overlay ${i + 1}`,
                hovertemplate: `%{x:.1f} Hz<br>%{y:.1f} dB<extra>Overlay ${i + 1}</extra>`
            });
        }
    }

    // Build shapes for cursors, harmonics, bearing faults
    const shapes = [];
    const annotations = [];

    if (state.cursors.c1.enabled && state.cursors.c1.freq > 0) {
        shapes.push(makeCursorShape(state.cursors.c1.freq, '#d97706'));
        annotations.push(makeCursorAnnotation(state.cursors.c1.freq, 'C1', '#d97706'));
    }
    if (state.cursors.c2.enabled && state.cursors.c2.freq > 0) {
        shapes.push(makeCursorShape(state.cursors.c2.freq, '#dc2626'));
        annotations.push(makeCursorAnnotation(state.cursors.c2.freq, 'C2', '#dc2626'));
    }

    // Harmonic markers
    if (state.harmonics.enabled && state.harmonics.count > 0 && state.cursors.c1.enabled && state.cursors.c1.freq > 0) {
        const fundamental = state.cursors.c1.freq;
        for (let h = 2; h <= state.harmonics.count + 1; h++) {
            const hf = fundamental * h;
            shapes.push(makeCursorShape(hf, 'rgba(124,58,237,0.5)', 'dot'));
            annotations.push(makeCursorAnnotation(hf, `${h}×`, '#7c3aed', 10));
        }
    }

    // Bearing fault frequency lines
    if (state.bearing.frequencies) {
        const bf = state.bearing.frequencies;
        const faultTypes = ['faultC1', 'faultC2', 'faultHarm'];
        const faultColors = { 'BPFO': '#dc2626', 'BPFI': '#d97706', 'BSF': '#0d9488', 'FTF': '#7c3aed' };

        faultTypes.forEach(ft => {
            const faultType = state.bearing[ft];
            if (faultType !== 'off' && bf.harmonics && bf.harmonics[faultType]) {
                const color = faultColors[faultType] || '#888';
                bf.harmonics[faultType].slice(0, 5).forEach((freq, idx) => {
                    shapes.push({
                        type: 'line', xref: 'x', yref: 'paper',
                        x0: freq, x1: freq, y0: 0, y1: 1,
                        line: { color: color, width: 1.5, dash: 'dashdot' },
                        opacity: 0.7
                    });
                    if (idx === 0) {
                        annotations.push({
                            x: freq, y: 1, xref: 'x', yref: 'paper',
                            text: faultType, showarrow: false,
                            font: { size: 9, color: color, family: 'JetBrains Mono' },
                            yshift: 10
                        });
                    }
                });
            }
        });
    }

    let layoutUpdate = { shapes: shapes, annotations: annotations };
    if (axisLock.x && !isNaN(parseFloat($('axis-freq-min').value)) && !isNaN(parseFloat($('axis-freq-max').value))) {
        layoutUpdate['xaxis.range'] = [parseFloat($('axis-freq-min').value), parseFloat($('axis-freq-max').value)];
        layoutUpdate['xaxis.autorange'] = false;
    }
    if (axisLock.y && !isNaN(parseFloat($('axis-db-min').value)) && !isNaN(parseFloat($('axis-db-max').value))) {
        layoutUpdate['yaxis.range'] = [parseFloat($('axis-db-min').value), parseFloat($('axis-db-max').value)];
        layoutUpdate['yaxis.autorange'] = false;
    }

    Plotly.relayout(chartId, layoutUpdate);
}

function updateTimeChart(chartId, data) {
    const timeAxis = Array.from({ length: data.time_data.length }, (_, i) => i / data.fs);
    Plotly.update(chartId, { x: [timeAxis], y: [data.time_data] }, {}, [0]);

    const shapes = [];
    if (state.cursors.c1.enabled && state.cursors.c1.freq > 0 && data.fs > 0) {
        const tPos = state.cursors.c1.index >= 0 ? state.cursors.c1.index / data.fs : 0;
        if (tPos > 0) shapes.push(makeCursorShape(tPos, '#d97706'));
    }
    Plotly.relayout(chartId, { shapes });
}

function updateWaterfallChart(data) {
    if (!data.waterfall || data.waterfall.length === 0) return;
    Plotly.update('waterfall-chart', { z: [data.waterfall] }, {}, [0]);
}

// ── Cursor Helpers ─────────────────────────────────────────────
function makeCursorShape(xVal, color, dash = 'solid') {
    return {
        type: 'line', xref: 'x', yref: 'paper',
        x0: xVal, x1: xVal, y0: 0, y1: 1,
        line: { color: color, width: 1.5, dash: dash },
        opacity: 0.8
    };
}

function makeCursorAnnotation(xVal, label, color, yshift = 14) {
    return {
        x: xVal, y: 1, xref: 'x', yref: 'paper',
        text: label, showarrow: false,
        font: { size: 10, color: color, family: 'JetBrains Mono' },
        yshift: yshift,
        bgcolor: 'rgba(255,255,255,0.85)',
        borderpad: 2
    };
}

function handleChartClick(point, chartType) {
    if (!state.cursors.c1.enabled && !state.cursors.c2.enabled) return;

    const freq = point.x;
    const db = point.y;
    const idx = point.pointIndex;

    if (state.cursors.c1.enabled && (!state.cursors.c2.enabled || state.cursors.c1.freq === 0)) {
        state.cursors.c1.freq = freq;
        state.cursors.c1.db = db;
        state.cursors.c1.index = idx;
    } else if (state.cursors.c2.enabled) {
        state.cursors.c2.freq = freq;
        state.cursors.c2.db = db;
        state.cursors.c2.index = idx;
    }

    updateCursorReadouts();
    if (state.latestData) updateCharts(state.latestData);
}

function updateCursorReadouts() {
    const c1 = state.cursors.c1;
    const c2 = state.cursors.c2;

    cursor1Freq.textContent = c1.enabled && c1.freq > 0 ? `${c1.freq.toFixed(1)} Hz` : '— Hz';
    cursor1Db.textContent = c1.enabled && c1.freq > 0 ? `${c1.db.toFixed(1)} dB` : '— dB';
    cursor2Freq.textContent = c2.enabled && c2.freq > 0 ? `${c2.freq.toFixed(1)} Hz` : '— Hz';
    cursor2Db.textContent = c2.enabled && c2.freq > 0 ? `${c2.db.toFixed(1)} dB` : '— dB';

    if (c1.enabled && c2.enabled && c1.freq > 0 && c2.freq > 0) {
        cursorDeltaFreq.textContent = `${Math.abs(c2.freq - c1.freq).toFixed(1)} Hz`;
        cursorDeltaDb.textContent = `${(c2.db - c1.db).toFixed(1)} dB`;
    } else {
        cursorDeltaFreq.textContent = '— Hz';
        cursorDeltaDb.textContent = '— dB';
    }
}

$('cursor1-enable').addEventListener('change', (e) => {
    state.cursors.c1.enabled = e.target.checked;
    if (!e.target.checked) { state.cursors.c1.freq = 0; state.cursors.c1.db = 0; }
    updateCursorReadouts();
    if (state.latestData) updateCharts(state.latestData);
});

$('cursor2-enable').addEventListener('change', (e) => {
    state.cursors.c2.enabled = e.target.checked;
    if (!e.target.checked) { state.cursors.c2.freq = 0; state.cursors.c2.db = 0; }
    updateCursorReadouts();
    if (state.latestData) updateCharts(state.latestData);
});

// ── Harmonic Marker ────────────────────────────────────────────
$('harmonic-enable').addEventListener('change', (e) => {
    state.harmonics.enabled = e.target.checked;
    if (state.latestData) updateCharts(state.latestData);
});

$('harmonic-count').addEventListener('change', (e) => {
    state.harmonics.count = parseInt(e.target.value) || 0;
    if (state.latestData) updateCharts(state.latestData);
});

$('btn-calc-rpm').addEventListener('click', () => {
    if (state.cursors.c1.enabled && state.cursors.c1.freq > 0) {
        const rpm = state.cursors.c1.freq * 60;
        $('bearing-rpm').value = rpm.toFixed(0);
        state.bearing.rpm = rpm;
        calculateBearing();
    }
});

// ── DSP Controls ───────────────────────────────────────────────
$('fft-size-select').addEventListener('change', (e) => {
    state.fftSize = parseInt(e.target.value);
    sendCommand({ cmd: 'set_fft_size', value: state.fftSize });
});

$('window-select').addEventListener('change', (e) => {
    state.windowFn = e.target.value;
    sendCommand({ cmd: 'set_window', value: state.windowFn });
});

$('avg-select').addEventListener('change', (e) => {
    state.avgMode = e.target.value;
    sendCommand({ cmd: 'set_averaging', mode: state.avgMode });
});

// ── FFT Overlay Control ────────────────────────────────────────
document.querySelectorAll('.overlay-set-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const idx = parseInt(btn.dataset.idx);
        if (state.latestData && state.latestData.freq_axis && state.latestData.mag_db) {
            state.overlays[idx] = {
                freq_axis: [...state.latestData.freq_axis],
                mag_db: [...state.latestData.mag_db]
            };
            state.overlayVisible[idx] = true;
            updateOverlayButtons();
            if (state.latestData) updateCharts(state.latestData);
        }
    });
});

document.querySelectorAll('.overlay-toggle').forEach(btn => {
    btn.addEventListener('click', () => {
        const idx = parseInt(btn.dataset.idx);
        if (state.overlays[idx]) {
            state.overlayVisible[idx] = !state.overlayVisible[idx];
            updateOverlayButtons();
            if (state.latestData) updateCharts(state.latestData);
        }
    });
});

function updateOverlayButtons() {
    document.querySelectorAll('.overlay-toggle').forEach(btn => {
        const idx = parseInt(btn.dataset.idx);
        const isActive = state.overlays[idx] && state.overlayVisible[idx];
        btn.classList.toggle('active', isActive);
        btn.textContent = isActive ? 'On' : 'Off';
    });
}

// ── Axis Controls ──────────────────────────────────────────────
$('btn-apply-axis').addEventListener('click', () => {
    const fMin = parseFloat($('axis-freq-min').value);
    const fMax = parseFloat($('axis-freq-max').value);
    const dbMin = parseFloat($('axis-db-min').value);
    const dbMax = parseFloat($('axis-db-max').value);

    const layout = {};
    if (!isNaN(fMin) && !isNaN(fMax) && fMax > fMin) {
        layout['xaxis.range'] = [fMin, fMax];
    }
    if (!isNaN(dbMin) && !isNaN(dbMax) && dbMax > dbMin) {
        layout['yaxis.range'] = [dbMin, dbMax];
    }

    if (Object.keys(layout).length > 0) {
        const chartIds = state.activeView === 'dual' ? ['dual-fft-chart'] : ['fft-chart'];
        chartIds.forEach(id => {
            const el = document.getElementById(id);
            if (el && el.data) Plotly.relayout(id, layout);
        });
    }
});

$('btn-reset-axis').addEventListener('click', () => {
    const layout = { 'xaxis.autorange': true, 'yaxis.autorange': true };
    const chartIds = state.activeView === 'dual' ? ['dual-fft-chart'] : ['fft-chart'];
    chartIds.forEach(id => {
        const el = document.getElementById(id);
        if (el && el.data) Plotly.relayout(id, layout);
    });
    $('axis-freq-min').value = '0';
    $('axis-freq-max').value = '';
    $('axis-db-min').value = '';
    $('axis-db-max').value = '';
});

// ── Bearing Fault Calculator ───────────────────────────────────
function calculateBearing() {
    state.bearing.rpm = parseFloat($('bearing-rpm').value) || 0;
    state.bearing.balls = parseInt($('bearing-balls').value) || 0;
    state.bearing.ballDia = parseFloat($('bearing-ball-dia').value) || 0;
    state.bearing.pitchDia = parseFloat($('bearing-pitch-dia').value) || 0;
    state.bearing.contactAngle = parseFloat($('bearing-contact-angle').value) || 0;

    const rpm = state.bearing.rpm;
    const n = state.bearing.balls;
    const bd = state.bearing.ballDia;
    const pd = state.bearing.pitchDia;
    const ca = state.bearing.contactAngle * Math.PI / 180;

    if (pd <= 0 || bd <= 0 || n <= 0) return;

    const fs = rpm / 60;
    const dD = bd / pd;
    const cosA = Math.cos(ca);

    const ftf = fs * 0.5 * (1.0 - dD * cosA);
    const bpfo = fs * 0.5 * n * (1.0 - dD * cosA);
    const bpfi = fs * 0.5 * n * (1.0 + dD * cosA);
    const bsf = fs * 0.5 * (pd / bd) * (1.0 - Math.pow(dD * cosA, 2));

    const harmonics = {
        shaft: Array.from({ length: 10 }, (_, i) => fs * (i + 1)),
        FTF: Array.from({ length: 10 }, (_, i) => ftf * (i + 1)),
        BPFO: Array.from({ length: 10 }, (_, i) => bpfo * (i + 1)),
        BPFI: Array.from({ length: 10 }, (_, i) => bpfi * (i + 1)),
        BSF: Array.from({ length: 10 }, (_, i) => bsf * (i + 1))
    };

    state.bearing.frequencies = {
        shaft_hz: fs, BPFO: bpfo, BPFI: bpfi, BSF: bsf, FTF: ftf,
        harmonics: harmonics
    };

    bearingBPFO.textContent = `${bpfo.toFixed(2)} Hz`;
    bearingBPFI.textContent = `${bpfi.toFixed(2)} Hz`;
    bearingBSF.textContent = `${bsf.toFixed(2)} Hz`;
    bearingFTF.textContent = `${ftf.toFixed(2)} Hz`;

    if (state.latestData) updateCharts(state.latestData);
}

$('btn-calc-bearing').addEventListener('click', calculateBearing);

function zoomToFault(faultType) {
    if (faultType === 'off' || !state.bearing.frequencies || !state.bearing.frequencies.harmonics || !state.bearing.frequencies.harmonics[faultType]) return;
    const maxFreq = state.bearing.frequencies.harmonics[faultType][4]; // 5th harmonic
    if (maxFreq) {
        const xMax = Math.max(maxFreq * 1.2, 500); // Give some padding, minimum 500Hz
        const layout = { 'xaxis.range': [0, xMax], 'xaxis.autorange': false };
        const chartIds = state.activeView === 'dual' ? ['dual-fft-chart'] : ['fft-chart'];
        chartIds.forEach(id => {
            const el = document.getElementById(id);
            if (el && el.data) Plotly.relayout(id, layout);
        });
        if ($('axis-freq-min')) $('axis-freq-min').value = '0';
        if ($('axis-freq-max')) $('axis-freq-max').value = xMax.toFixed(0);
    }
}

document.querySelectorAll('input[name="fault-c1"]').forEach(r => {
    r.addEventListener('change', (e) => {
        state.bearing.faultC1 = e.target.value;
        zoomToFault(e.target.value);
        if (state.latestData) updateCharts(state.latestData);
    });
});
document.querySelectorAll('input[name="fault-c2"]').forEach(r => {
    r.addEventListener('change', (e) => {
        state.bearing.faultC2 = e.target.value;
        zoomToFault(e.target.value);
        if (state.latestData) updateCharts(state.latestData);
    });
});
document.querySelectorAll('input[name="fault-harm"]').forEach(r => {
    r.addEventListener('change', (e) => {
        state.bearing.faultHarm = e.target.value;
        zoomToFault(e.target.value);
        if (state.latestData) updateCharts(state.latestData);
    });
});

function handleBearingResult(data) {
    state.bearing.frequencies = data;
    bearingBPFO.textContent = `${data.BPFO.toFixed(2)} Hz`;
    bearingBPFI.textContent = `${data.BPFI.toFixed(2)} Hz`;
    bearingBSF.textContent = `${data.BSF.toFixed(2)} Hz`;
    bearingFTF.textContent = `${data.FTF.toFixed(2)} Hz`;
    if (state.latestData) updateCharts(state.latestData);
}

// ══════════════════════════════════════════════════════════════
// WAV RECORDING — Fixed flow
// ══════════════════════════════════════════════════════════════
const recBtn = $('btn-rec');
const recTimer = $('rec-timer');
const dlBtn = $('btn-download-wav');

function updateRecordingUI(isRecording, duration) {
    state.recording = isRecording;
    recBtn.classList.toggle('recording', isRecording);

    if (isRecording) {
        recTimer.style.display = '';
        const mins = Math.floor(duration / 60).toString().padStart(2, '0');
        const secs = Math.floor(duration % 60).toString().padStart(2, '0');
        recTimer.textContent = `${mins}:${secs}`;
    } else {
        recTimer.style.display = 'none';
    }

    // Show download if we have any recorded data
    if (duration > 0) {
        state.recordingHasData = true;
    }
    dlBtn.style.display = state.recordingHasData ? '' : 'none';
}

function handleWavStatus(data) {
    // Immediate acknowledgment from server — this is the primary state source
    updateRecordingUI(data.recording, data.duration || 0);
}

recBtn.addEventListener('click', () => {
    if (state.recording) {
        // Stop recording
        sendCommand({ cmd: 'wav_stop' });
        // Optimistically update UI immediately (server ack will confirm)
        state.recording = false;
        recBtn.classList.remove('recording');
        recTimer.style.display = 'none';
    } else {
        // Start new recording
        sendCommand({ cmd: 'wav_start' });
        // Optimistically update UI
        state.recording = true;
        state.recordingHasData = false;
        recBtn.classList.add('recording');
        recTimer.style.display = '';
        recTimer.textContent = '00:00';
        dlBtn.style.display = 'none';
    }
});

dlBtn.addEventListener('click', () => {
    window.open('/download_wav', '_blank');
});

// ══════════════════════════════════════════════════════════════
// OFFLINE WAV UPLOAD
// ══════════════════════════════════════════════════════════════
const liveToggle = $('live-data-toggle');
const btnUploadWav = $('btn-upload-wav');
const wavUploadInput = $('wav-upload-input');

let offlineAudioBuffer = null;
let timelineInterval = null;
let timelineCurrent = 0;
let timelineDuration = 0;

function formatTime(s) { return s.toFixed(1) + 's'; }

function updateTimelineUI() {
    $('timeline-current').textContent = formatTime(timelineCurrent);
    $('timeline-slider').value = timelineCurrent;
}

function stopTimeline() {
    if (timelineInterval) clearInterval(timelineInterval);
    timelineInterval = null;
    $('btn-timeline-play').querySelector('.material-icons-round').textContent = 'play_arrow';
    if (isAudioPlaying) stopAudioSignal();
}

$('btn-timeline-play').addEventListener('click', () => {
    if (timelineInterval) {
        stopTimeline();
    } else {
        if (timelineCurrent >= timelineDuration) timelineCurrent = 0;
        
        $('btn-timeline-play').querySelector('.material-icons-round').textContent = 'pause';
        
        if (offlineAudioBuffer) {
            playAudioSignal(offlineAudioBuffer, timelineCurrent);
        }
        
        timelineInterval = setInterval(() => {
            const speed = parseFloat($('audio-speed').value);
            timelineCurrent += 0.05 * speed; 
            
            if (timelineCurrent >= timelineDuration) {
                timelineCurrent = timelineDuration;
                stopTimeline();
            }
            
            updateTimelineUI();
            sendCommand({ cmd: 'playback_seek', time: timelineCurrent });
        }, 50); // 20 updates per second
    }
});

$('btn-timeline-rwd').addEventListener('click', () => {
    timelineCurrent = 0;
    updateTimelineUI();
    sendCommand({ cmd: 'playback_seek', time: timelineCurrent });
    if (isAudioPlaying && offlineAudioBuffer) {
        stopAudioSignal();
        playAudioSignal(offlineAudioBuffer, timelineCurrent);
    }
});

$('timeline-slider').addEventListener('input', (e) => {
    timelineCurrent = parseFloat(e.target.value);
    $('timeline-current').textContent = formatTime(timelineCurrent);
});

$('timeline-slider').addEventListener('change', (e) => {
    timelineCurrent = parseFloat(e.target.value);
    sendCommand({ cmd: 'playback_seek', time: timelineCurrent });
    if (isAudioPlaying && offlineAudioBuffer) {
        stopAudioSignal();
        playAudioSignal(offlineAudioBuffer, timelineCurrent);
    }
});

liveToggle.addEventListener('change', (e) => {
    state.liveDataEnabled = e.target.checked;
    if (state.liveDataEnabled) {
        liveBadge.textContent = 'LIVE';
        liveBadge.style.background = 'var(--accent-green)';
        liveBadge.style.color = 'white';
    } else {
        liveBadge.textContent = 'PAUSED';
        liveBadge.style.background = 'var(--bg-tertiary)';
        liveBadge.style.color = 'var(--text-secondary)';
    }
});

btnUploadWav.addEventListener('click', () => {
    wavUploadInput.click();
});

wavUploadInput.addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    btnUploadWav.querySelector('.btn-label').textContent = 'Uploading...';
    
    // Decode audio for offline playback syncing
    try {
        const ctx = ensureAudioContext();
        const arrayBuffer = await file.arrayBuffer();
        offlineAudioBuffer = await ctx.decodeAudioData(arrayBuffer);
    } catch (err) {
        console.error("Audio decode error", err);
    }
    
    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('/upload_wav', {
            method: 'POST',
            body: formData
        });
        
        const data = await response.json();
        if (data.error) {
            alert('Upload failed: ' + data.error);
        } else if (data.type === 'playback_init') {
            state.liveDataEnabled = false;
            liveToggle.checked = false;
            liveToggle.dispatchEvent(new Event('change'));
            
            // Setup timeline UI
            timelineDuration = data.duration;
            timelineCurrent = 0;
            $('timeline-divider').style.display = '';
            $('timeline-player').style.display = 'flex';
            $('timeline-slider').max = timelineDuration;
            $('timeline-total').textContent = formatTime(timelineDuration);
            updateTimelineUI();
            
            sendCommand({ cmd: 'playback_seek', time: 0 });
        }
    } catch (err) {
        console.error('Upload error:', err);
        alert('Failed to upload WAV file.');
    } finally {
        btnUploadWav.querySelector('.btn-label').textContent = 'Upload WAV';
        wavUploadInput.value = ''; 
    }
});

// ══════════════════════════════════════════════════════════════
// AUDIO PLAYBACK — Web Audio API
// ══════════════════════════════════════════════════════════════
let audioCtx = null;
let currentAudioSource = null;
let currentGainNode = null;
let isAudioPlaying = false;

function ensureAudioContext() {
    if (!audioCtx) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    }
    if (audioCtx.state === 'suspended') {
        audioCtx.resume();
    }
    return audioCtx;
}

function playAudioSignal(customBuffer = null, startTime = 0) {
    if (!customBuffer && (!state.latestData || !state.latestData.raw_audio || !state.latestData.fs)) return;
    
    stopAudioSignal(); // stop any existing playback
    const ctx = ensureAudioContext();
    
    let audioBuffer;
    
    if (customBuffer) {
        audioBuffer = customBuffer;
    } else {
        const rawSamples = state.latestData.raw_audio;
        const fs = state.latestData.fs;
        
        let maxAbs = 0;
        for (let i = 0; i < rawSamples.length; i++) {
            if (Math.abs(rawSamples[i]) > maxAbs) maxAbs = Math.abs(rawSamples[i]);
        }
        
        audioBuffer = ctx.createBuffer(1, rawSamples.length, fs);
        const channelData = audioBuffer.getChannelData(0);
        
        const normFactor = maxAbs > 0 ? (1.0 / maxAbs) * 0.9 : 1.0;
        for (let i = 0; i < rawSamples.length; i++) {
            channelData[i] = rawSamples[i] * normFactor;
        }
    }
    
    currentAudioSource = ctx.createBufferSource();
    currentAudioSource.buffer = audioBuffer;
    
    // Setup Pitch/Speed (Heterodyne equivalent)
    const speed = parseFloat($('audio-speed').value);
    currentAudioSource.playbackRate.value = speed;
    
    currentGainNode = ctx.createGain();
    const volume = parseFloat($('audio-volume').value) / 100;
    currentGainNode.gain.value = volume;
    
    // Connect and Play
    currentAudioSource.connect(currentGainNode);
    currentGainNode.connect(ctx.destination);
    
    currentAudioSource.start(0, startTime);
    
    isAudioPlaying = true;
    $('btn-audio-play').classList.add('audio-active');
    $('btn-audio-play').querySelector('.material-icons-round').textContent = 'stop';
    $('audio-status').style.display = '';
}

function stopAudioSignal() {
    if (currentAudioSource) {
        try { currentAudioSource.stop(); } catch (e) {}
        currentAudioSource.disconnect();
        currentAudioSource = null;
    }
    isAudioPlaying = false;
    $('btn-audio-play').classList.remove('audio-active');
    $('btn-audio-play').querySelector('.material-icons-round').textContent = 'play_arrow';
    $('audio-status').style.display = 'none';
}

$('btn-audio-play').addEventListener('click', () => {
    if (isAudioPlaying) {
        stopAudioSignal();
    } else {
        playAudioSignal();
    }
});

// Update volume live while playing
$('audio-volume').addEventListener('input', () => {
    if (isAudioPlaying && currentGainNode) {
        const vol = parseFloat($('audio-volume').value) / 100;
        currentGainNode.gain.setValueAtTime(vol, audioCtx.currentTime);
    }
    $('audio-vol-label').textContent = $('audio-volume').value + '%';
});

// Update speed (pitch) live while playing
$('audio-speed').addEventListener('input', () => {
    if (isAudioPlaying && currentAudioSource) {
        const speed = parseFloat($('audio-speed').value);
        currentAudioSource.playbackRate.setValueAtTime(speed, audioCtx.currentTime);
    }
    $('audio-speed-label').textContent = $('audio-speed').value + 'x';
});

// ── Export ──────────────────────────────────────────────────────
$('btn-export-png').addEventListener('click', () => {
    const charts = getActiveChartIds();
    if (charts.length > 0) {
        Plotly.downloadImage(charts[0], {
            format: 'png',
            width: 1920,
            height: 800,
            filename: `vibration_${state.activeView}_${Date.now()}`
        });
    }
});

$('btn-export-csv').addEventListener('click', () => {
    if (!state.latestData) return;

    let csv = '';
    const d = state.latestData;

    if (d.freq_axis && d.mag_db) {
        csv += 'Frequency (Hz),Amplitude (dB)\n';
        for (let i = 0; i < d.freq_axis.length; i++) {
            csv += `${d.freq_axis[i]},${d.mag_db[i]}\n`;
        }
    }

    if (d.time_data && d.fs) {
        csv += '\nTime (s),Acceleration (g)\n';
        for (let i = 0; i < d.time_data.length; i++) {
            csv += `${(i / d.fs).toFixed(6)},${d.time_data[i]}\n`;
        }
    }

    if (d.stats) {
        csv += '\nStatistic,Value\n';
        Object.entries(d.stats).forEach(([k, v]) => {
            csv += `${k},${v}\n`;
        });
    }

    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `vibration_data_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
});

// ── Annotation ─────────────────────────────────────────────────
$('btn-add-annotation').addEventListener('click', () => {
    const text = $('annotation-text').value.trim();
    if (!text) return;

    const charts = getActiveChartIds();
    if (charts.length === 0) return;

    const chartId = charts[0];
    const el = document.getElementById(chartId);
    if (!el || !el.layout) return;

    const existingAnnotations = el.layout.annotations || [];
    const x = state.cursors.c1.enabled && state.cursors.c1.freq > 0
        ? state.cursors.c1.freq
        : (el.layout.xaxis && el.layout.xaxis.range
            ? (el.layout.xaxis.range[0] + el.layout.xaxis.range[1]) / 2
            : 500);

    existingAnnotations.push({
        x: x, y: 0.9, xref: 'x', yref: 'paper',
        text: text,
        showarrow: true,
        arrowhead: 2,
        ax: 0, ay: -30,
        font: { size: 11, color: '#1e293b', family: 'Inter' },
        bgcolor: 'rgba(37,99,235,0.12)',
        bordercolor: '#2563eb',
        borderpad: 4,
        borderwidth: 1
    });

    Plotly.relayout(chartId, { annotations: existingAnnotations });
    $('annotation-text').value = '';
});

// ── Window Resize ──────────────────────────────────────────────
let resizeTimer;
window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
        getActiveChartIds().forEach(id => {
            const el = document.getElementById(id);
            if (el && el.data) Plotly.Plots.resize(id);
        });
    }, 150);
});

// ── Start ──────────────────────────────────────────────────────
const initC1 = document.querySelector('input[name="fault-c1"]:checked');
if (initC1) state.bearing.faultC1 = initC1.value;
const initC2 = document.querySelector('input[name="fault-c2"]:checked');
if (initC2) state.bearing.faultC2 = initC2.value;
const initHarm = document.querySelector('input[name="fault-harm"]:checked');
if (initHarm) state.bearing.faultHarm = initHarm.value;

calculateBearing();
connectWebSocket();
