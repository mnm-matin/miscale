// Mi Scale S400 Dashboard

const API_BASE = '/api';

// State
let token = localStorage.getItem('miscale_token');
let measurements = [];
let weightChart = null;
let compositionChart = null;

// DOM Elements
const loginScreen = document.getElementById('login-screen');
const dashboardScreen = document.getElementById('dashboard-screen');
const loginForm = document.getElementById('login-form');
const loginError = document.getElementById('login-error');
const logoutBtn = document.getElementById('logout-btn');
const latestCard = document.getElementById('latest-card');
const historyTable = document.getElementById('history-table').querySelector('tbody');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    if (token) {
        showDashboard();
    } else {
        showLogin();
    }
});

// Auth
loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;

    try {
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        if (!res.ok) {
            throw new Error('Invalid credentials');
        }

        const data = await res.json();
        token = data.access_token;
        localStorage.setItem('miscale_token', token);
        loginError.textContent = '';
        showDashboard();
    } catch (err) {
        loginError.textContent = err.message;
    }
});

logoutBtn.addEventListener('click', () => {
    token = null;
    localStorage.removeItem('miscale_token');
    showLogin();
});

function showLogin() {
    loginScreen.classList.remove('hidden');
    dashboardScreen.classList.add('hidden');
}

function showDashboard() {
    loginScreen.classList.add('hidden');
    dashboardScreen.classList.remove('hidden');
    loadData();
}

// API
async function fetchWithAuth(url, options = {}) {
    const res = await fetch(url, {
        ...options,
        headers: {
            ...options.headers,
            'Authorization': `Bearer ${token}`
        }
    });

    if (res.status === 401) {
        token = null;
        localStorage.removeItem('miscale_token');
        showLogin();
        throw new Error('Unauthorized');
    }

    return res;
}

async function loadData() {
    try {
        const res = await fetchWithAuth(`${API_BASE}/measurements?limit=100`);
        measurements = await res.json();
        renderLatestCard();
        renderCharts();
        renderTable();
    } catch (err) {
        console.error('Failed to load data:', err);
        latestCard.innerHTML = '<p class="error">Failed to load data</p>';
    }
}

// Render Functions
function renderLatestCard() {
    if (!measurements.length) {
        latestCard.innerHTML = '<p>No measurements yet</p>';
        return;
    }

    const m = measurements[0];
    const date = new Date(m.timestamp * 1000).toLocaleDateString();

    latestCard.innerHTML = `
        <div class="metric primary">
            <div class="value">${m.weight_kg?.toFixed(1) || '-'}</div>
            <div class="label">Weight (kg)</div>
        </div>
        <div class="metric">
            <div class="value">${m.fat_percent?.toFixed(1) || '-'}%</div>
            <div class="label">Body Fat</div>
        </div>
        <div class="metric">
            <div class="value">${m.muscle_mass_kg?.toFixed(1) || '-'}</div>
            <div class="label">Muscle (kg)</div>
        </div>
        <div class="metric">
            <div class="value">${m.water_percent?.toFixed(1) || '-'}%</div>
            <div class="label">Water</div>
        </div>
        <div class="metric">
            <div class="value">${m.bmi?.toFixed(1) || '-'}</div>
            <div class="label">BMI</div>
        </div>
        <div class="metric">
            <div class="value">${m.heart_rate_bpm || '-'}</div>
            <div class="label">Heart Rate</div>
        </div>
        <div class="metric">
            <div class="value">${date}</div>
            <div class="label">Date</div>
        </div>
    `;
}

function renderCharts() {
    // Get last 30 measurements (oldest first for chart)
    const chartData = measurements.slice(0, 30).reverse();

    if (!chartData.length) return;

    const labels = chartData.map(m => {
        const d = new Date(m.timestamp * 1000);
        return `${d.getMonth() + 1}/${d.getDate()}`;
    });

    // Weight Chart
    const weightCtx = document.getElementById('weight-chart').getContext('2d');
    if (weightChart) weightChart.destroy();

    weightChart = new Chart(weightCtx, {
        type: 'line',
        data: {
            labels,
            datasets: [{
                label: 'Weight (kg)',
                data: chartData.map(m => m.weight_kg),
                borderColor: '#667eea',
                backgroundColor: 'rgba(102, 126, 234, 0.1)',
                fill: true,
                tension: 0.3
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    beginAtZero: false,
                    title: { display: true, text: 'kg' }
                }
            }
        }
    });

    // Body Composition Chart
    const compCtx = document.getElementById('composition-chart').getContext('2d');
    if (compositionChart) compositionChart.destroy();

    compositionChart = new Chart(compCtx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'Fat %',
                    data: chartData.map(m => m.fat_percent),
                    borderColor: '#e53e3e',
                    backgroundColor: 'transparent',
                    tension: 0.3
                },
                {
                    label: 'Water %',
                    data: chartData.map(m => m.water_percent),
                    borderColor: '#3182ce',
                    backgroundColor: 'transparent',
                    tension: 0.3
                },
                {
                    label: 'Muscle (kg)',
                    data: chartData.map(m => m.muscle_mass_kg),
                    borderColor: '#38a169',
                    backgroundColor: 'transparent',
                    tension: 0.3,
                    yAxisID: 'y1'
                }
            ]
        },
        options: {
            responsive: true,
            interaction: {
                mode: 'index',
                intersect: false
            },
            scales: {
                y: {
                    type: 'linear',
                    position: 'left',
                    title: { display: true, text: '%' }
                },
                y1: {
                    type: 'linear',
                    position: 'right',
                    title: { display: true, text: 'kg' },
                    grid: { drawOnChartArea: false }
                }
            }
        }
    });
}

function renderTable() {
    historyTable.innerHTML = measurements.map(m => {
        const date = new Date(m.timestamp * 1000).toLocaleDateString();
        return `
            <tr>
                <td>${date}</td>
                <td>${m.weight_kg?.toFixed(1) || '-'}</td>
                <td>${m.fat_percent?.toFixed(1) || '-'}</td>
                <td>${m.muscle_mass_kg?.toFixed(1) || '-'}</td>
                <td>${m.bmi?.toFixed(1) || '-'}</td>
                <td>${m.heart_rate_bpm || '-'}</td>
            </tr>
        `;
    }).join('');
}
