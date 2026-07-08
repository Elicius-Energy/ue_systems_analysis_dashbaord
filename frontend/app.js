const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
const wsUrl = `${wsProtocol}//${window.location.host}/ws`;
let socket = null;

const statusIndicator = document.getElementById('connection-status');
const valAcq = document.getElementById('val-acq');
const valFs = document.getElementById('val-fs');
const valPeak = document.getElementById('val-peak');
const valRms = document.getElementById('val-rms');
const valCrest = document.getElementById('val-crest');

// Common Plotly Layout Config
const plotConfig = {
    responsive: true,
    displayModeBar: false
};

const commonLayout = {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { color: '#94a3b8', family: 'Inter' },
    margin: { t: 10, r: 20, l: 50, b: 40 },
    xaxis: { 
        gridcolor: 'rgba(255,255,255,0.05)',
        zerolinecolor: 'rgba(255,255,255,0.1)'
    },
    yaxis: { 
        gridcolor: 'rgba(255,255,255,0.05)',
        zerolinecolor: 'rgba(255,255,255,0.1)'
    }
};

// Initialize empty charts
Plotly.newPlot('time-chart', [{
    y: [],
    type: 'scatter',
    mode: 'lines',
    line: { color: '#3b82f6', width: 1.5 }
}], {
    ...commonLayout,
    xaxis: { ...commonLayout.xaxis, title: 'Time (s)' },
    yaxis: { ...commonLayout.yaxis, title: 'Acceleration (g)' }
}, plotConfig);

Plotly.newPlot('fft-chart', [{
    x: [],
    y: [],
    type: 'scatter',
    mode: 'lines',
    line: { color: '#10b981', width: 1.5 },
    fill: 'tozeroy',
    fillcolor: 'rgba(16, 185, 129, 0.1)'
}], {
    ...commonLayout,
    xaxis: { ...commonLayout.xaxis, title: 'Frequency (Hz)' },
    yaxis: { ...commonLayout.yaxis, title: 'Amplitude (dB)' }
}, plotConfig);

function connectWebSocket() {
    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
        statusIndicator.classList.add('connected');
        console.log('WebSocket connected');
    };

    socket.onclose = () => {
        statusIndicator.classList.remove('connected');
        console.log('WebSocket disconnected. Reconnecting in 3s...');
        setTimeout(connectWebSocket, 3000);
    };

    socket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        
        if (data.type === 'data') {
            updateDashboard(data);
        }
    };
}

function updateDashboard(data) {
    // Update Stats
    valAcq.innerText = data.acq_num || '-';
    valFs.innerText = data.fs ? `${data.fs} Hz` : '-';
    
    if (data.stats) {
        valPeak.innerText = data.stats.peak_g ? data.stats.peak_g.toFixed(4) : '-';
        valRms.innerText = data.stats.rms_g ? data.stats.rms_g.toFixed(4) : '-';
        valCrest.innerText = data.stats.crest_factor ? data.stats.crest_factor.toFixed(2) : '-';
    }

    // Update Time Chart
    if (data.time_data && data.fs) {
        const timeAxis = Array.from({length: data.time_data.length}, (_, i) => i / data.fs);
        Plotly.update('time-chart', {
            x: [timeAxis],
            y: [data.time_data]
        });
    }

    // Update FFT Chart
    if (data.freq_axis && data.mag_db) {
        Plotly.update('fft-chart', {
            x: [data.freq_axis],
            y: [data.mag_db]
        });
    }
}

// Start connection
connectWebSocket();

// Handle window resize for Plotly
window.addEventListener('resize', () => {
    Plotly.Plots.resize('time-chart');
    Plotly.Plots.resize('fft-chart');
});
