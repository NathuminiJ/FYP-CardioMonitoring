import {
    BarController,
    BarElement,
    CategoryScale,
    Chart,
    Filler,
    Legend,
    LinearScale,
    LineController,
    LineElement,
    PointElement,
    Tooltip,
} from 'chart.js';

// Register only the Chart.js components in use so the bundle stays small.
Chart.register(BarController, BarElement, CategoryScale, LinearScale, LineController, LineElement, PointElement, Filler, Legend, Tooltip);
Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.color = '#64748b';

const NAVY = '#0b1b33';
const TEAL = '#0d9488';
const RED = '#dc2626';

function parseJson(text, fallback) {
    try {
        return JSON.parse(text ?? '');
    } catch {
        return fallback;
    }
}

// Backend timestamps are naive ISO strings in UTC; append Z so browsers do not read them as local time.
function parseTs(iso) {
    if (!iso) return new Date(NaN);
    const str = String(iso);
    return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(str) ? str : `${str}Z`);
}

function sourceLabel(ref) {
    if (!ref) return '—';
    if (typeof ref === 'string') return ref;
    if (ref.ecg_id != null) return `PTB-XL ecg_id ${ref.ecg_id}`;
    return ref.topic ?? '—';
}

function timeLabel(iso) {
    if (!iso) return '';
    const d = parseTs(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function dateTimeLabel(iso) {
    if (!iso) return 'Unavailable';
    const d = parseTs(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function relativeLabel(iso) {
    if (!iso) return 'Unavailable';
    const s = Math.round((Date.now() - parseTs(iso).getTime()) / 1000);
    if (Number.isNaN(s)) return iso;
    if (s < 60) return `${Math.max(s, 0)} s ago`;
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
}

const ORIGINS = {
    simulated: 'Simulated telemetry',
    public_dataset: 'PTB-XL public dataset replay',
    physical_sensor: 'Physical sensor',
    manual_entry: 'Manual entry',
};
const originLabel = (o) => ORIGINS[o] ?? (o ? o.replaceAll('_', ' ') : 'Unknown origin');
// Mirrors App\Support\Display::connectivity(): connected only when active with a recent heartbeat.
const HEARTBEAT_STALE_SECONDS = 300;
function connectivity(d) {
    if (!d || !d.device_id) return { label: 'No device assigned', cls: 'text-slate-500' };
    if (d.status === 'inactive') return { label: `Offline · last seen ${relativeLabel(d.last_seen_at)}`, cls: 'text-red-600 font-medium' };
    if (d.status !== 'active') return { label: titleCase(d.status), cls: 'text-slate-500' };
    if (!d.last_seen_at) return { label: 'Never connected', cls: 'text-slate-500' };
    const age = (Date.now() - parseTs(d.last_seen_at).getTime()) / 1000;
    return age > HEARTBEAT_STALE_SECONDS
        ? { label: `No recent heartbeat · last seen ${relativeLabel(d.last_seen_at)}`, cls: 'text-amber-700 font-medium' }
        : { label: `Connected · heartbeat ${relativeLabel(d.last_seen_at)}`, cls: 'text-teal-700 font-medium' };
}
// Mirrors App\Support\Display::freshness(): readings older than 5 minutes are not current.
const READING_STALE_SECONDS = 300;
function freshness(iso) {
    if (!iso) return { label: 'No readings received', cls: 'font-semibold text-slate-500' };
    const age = (Date.now() - parseTs(iso).getTime()) / 1000;
    return age > READING_STALE_SECONDS
        ? { label: `Not current · ${relativeLabel(iso)}`, cls: 'font-semibold text-amber-700' }
        : { label: `Current · ${relativeLabel(iso)}`, cls: 'font-semibold text-teal-700' };
}
const titleCase = (v) => (v ? String(v).charAt(0).toUpperCase() + String(v).slice(1).replaceAll('_', ' ') : 'Unavailable');

/* ---------- System status latency chart (existing) ---------- */
document.querySelectorAll('canvas[data-chart="health-latency"]').forEach((canvas) => {
    const points = parseJson(canvas.dataset.chartPoints, []);
    new Chart(canvas, {
        type: 'bar',
        data: {
            labels: points.map((p) => p.label),
            datasets: [{ label: 'Check latency (ms)', data: points.map((p) => p.latency_ms), backgroundColor: 'rgba(13, 148, 136, 0.75)' }],
        },
        options: { responsive: true, maintainAspectRatio: false, animation: false, scales: { y: { beginAtZero: true, title: { display: true, text: 'milliseconds' } } } },
    });
});

/* ---------- SHAP / LIME horizontal contribution charts ---------- */
document.querySelectorAll('canvas[data-chart="contributions"]').forEach((canvas) => {
    const points = parseJson(canvas.dataset.points, []);
    new Chart(canvas, {
        type: 'bar',
        data: {
            labels: points.map((p) => p.label),
            datasets: [{
                label: 'Contribution',
                data: points.map((p) => p.value),
                backgroundColor: points.map((p) => (p.value >= 0 ? 'rgba(220, 38, 38, 0.8)' : 'rgba(13, 148, 136, 0.85)')),
                borderRadius: 3,
            }],
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { label: (ctx) => `contribution ${ctx.raw >= 0 ? '+' : ''}${Number(ctx.raw).toFixed(4)}` } },
            },
            scales: {
                x: { title: { display: true, text: 'Contribution to model output' }, grid: { color: '#eef2f7' } },
                y: { ticks: { autoSkip: false, font: { size: 11 } }, grid: { display: false } },
            },
        },
    });
});

/* ---------- Generic time series (e.g. weight history) ---------- */
document.querySelectorAll('canvas[data-chart="series"]').forEach((canvas) => {
    const points = parseJson(canvas.dataset.points, []);
    new Chart(canvas, {
        type: 'line',
        data: {
            labels: points.map((p) => dateTimeLabel(p.t)),
            datasets: [{ label: canvas.dataset.label, data: points.map((p) => p.v), borderColor: canvas.dataset.color ?? NAVY, backgroundColor: 'transparent', pointRadius: 3, tension: 0.2 }],
        },
        options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } }, scales: { x: { ticks: { maxTicksLimit: 6 } } } },
    });
});

/* ---------- Patient live monitoring ---------- */
function initPatientLive(root) {
    const liveUrl = root.dataset.liveUrl;
    const ecgUrl = (id) => root.dataset.ecgUrl.replace('__ID__', encodeURIComponent(id));
    const pollMs = Math.max(2, Number(root.dataset.pollSeconds || 5)) * 1000;
    const $ = (sel) => root.querySelector(sel);
    const field = (name) => root.querySelectorAll(`[data-field="${name}"]`);
    const setField = (name, text, cls) => field(name).forEach((el) => {
        el.textContent = text;
        if (cls !== undefined) el.className = cls;
    });

    const historyCharts = [...root.querySelectorAll('canvas[data-chart="history"]')].map((canvas) => ({
        key: canvas.dataset.series,
        chart: new Chart(canvas, {
            type: 'line',
            data: { labels: [], datasets: [{ data: [], borderColor: canvas.dataset.color, backgroundColor: 'transparent', borderWidth: 1.6, pointRadius: 0, spanGaps: false, tension: 0.15 }] },
            options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } }, scales: { x: { ticks: { maxTicksLimit: 5, font: { size: 10 } } }, y: { grace: '5%' } } },
        }),
    }));

    const ecgCanvas = $('canvas[data-chart="ecg"]');
    const ecgChart = new Chart(ecgCanvas, {
        type: 'line',
        data: { datasets: [{ data: [], borderColor: NAVY, borderWidth: 1.1, pointRadius: 0, tension: 0 }] },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            parsing: false,
            plugins: { legend: { display: false }, tooltip: { enabled: false } },
            scales: {
                x: { type: 'linear', title: { display: true, text: 'seconds' }, grid: { color: 'rgba(220,38,38,0.12)' } },
                y: { title: { display: true, text: 'mV' }, grid: { color: 'rgba(220,38,38,0.12)' } },
            },
        },
    });
    const ecgEmpty = $('[data-ecg-empty]');
    const ecgSelect = $('[data-ecg-select]');
    const analyseInput = $('[data-analyse-recording]');
    const analyseButton = $('[data-analyse-button]');
    let currentEcg = null;
    let userPickedEcg = false;
    let knownEcgIds = '';

    function setEcgMeta(meta) {
        root.querySelector('[data-ecg="lead"]').textContent = meta.lead ?? '—';
        root.querySelector('[data-ecg="fs"]').textContent = meta.fs ?? '—';
        root.querySelector('[data-ecg="origin"]').textContent = meta.origin ?? '—';
        root.querySelector('[data-ecg="source"]').textContent = meta.source ?? '—';
        root.querySelector('[data-ecg="quality"]').textContent = meta.quality ?? '—';
        root.querySelector('[data-ecg="time"]').textContent = meta.time ?? '—';
    }

    async function loadEcg(id) {
        currentEcg = id;
        analyseInput.value = id ?? '';
        analyseButton.disabled = !id;
        if (!id) {
            ecgChart.data.datasets[0].data = [];
            ecgChart.update();
            ecgEmpty.textContent = 'No ECG recording has been received for this patient.';
            ecgEmpty.hidden = false;
            setEcgMeta({});
            return;
        }
        ecgEmpty.textContent = 'Loading ECG samples…';
        ecgEmpty.hidden = false;
        try {
            const res = await fetch(ecgUrl(id), { headers: { Accept: 'application/json' } });
            if (res.status === 401) return window.location.reload();
            const data = await res.json();
            if (!data.ok || !data.available) throw new Error(data.error ?? 'No samples stored for this recording.');
            const fs = Number(data.sampling_frequency_hz) || 100;
            ecgChart.data.datasets[0].data = data.values.map((v, i) => ({ x: i / fs, y: v }));
            ecgChart.options.scales.y.title.text = data.units ?? 'mV';
            ecgChart.update();
            ecgEmpty.hidden = true;
            setEcgMeta({
                lead: `Lead ${data.lead}`,
                fs: `${fs} Hz · ${data.values.length} samples`,
                origin: originLabel(data.data_origin) + (data.delivery_mode ? ` (${data.delivery_mode})` : ''),
                source: sourceLabel(data.source_ref),
                quality: titleCase(data.signal_quality),
                time: dateTimeLabel(data.measured_at),
            });
        } catch (e) {
            ecgChart.data.datasets[0].data = [];
            ecgChart.update();
            ecgEmpty.textContent = `ECG unavailable: ${e.message}`;
            ecgEmpty.hidden = false;
        }
    }

    ecgSelect.addEventListener('change', () => {
        userPickedEcg = true;
        loadEcg(ecgSelect.value || null);
    });
    root.querySelector('[data-analyse-form]')?.addEventListener('submit', () => {
        analyseButton.disabled = true;
        analyseButton.textContent = 'Running inference, SHAP and contextual review…';
    });

    function renderEcgList(list) {
        const ids = list.map((r) => r.recording_id).join(',');
        if (ids === knownEcgIds) return;
        knownEcgIds = ids;
        ecgSelect.innerHTML = '';
        if (!list.length) {
            ecgSelect.add(new Option('No recordings', ''));
            loadEcg(null);
            return;
        }
        list.forEach((r) => {
            const label = `${dateTimeLabel(r.measured_at)} · ${originLabel(r.data_origin)} · ${r.prediction_id ? 'classified' : 'not classified'}`;
            ecgSelect.add(new Option(label, r.recording_id));
        });
        const keep = userPickedEcg && list.some((r) => r.recording_id === currentEcg) ? currentEcg : list[0].recording_id;
        ecgSelect.value = keep;
        if (keep !== currentEcg) loadEcg(keep);
    }

    function setLiveState(ok, text) {
        const dot = $('[data-live-dot]');
        dot.className = `h-2.5 w-2.5 rounded-full ${ok ? 'bg-teal-500' : 'bg-red-500'}`;
        const label = $('[data-live-state]');
        label.textContent = text;
        label.className = `font-medium ${ok ? 'text-teal-700' : 'text-red-600'}`;
    }

    function renderMonitoring(payload) {
        const m = payload.monitoring ?? {};
        const r = m.latest_reading ?? {};
        const d = m.device ?? null;
        const avail = r.sensor_availability ?? {};
        const missing = r.missing_reasons ?? {};
        const valueCls = (v) => `${v === null || v === undefined ? 'text-base font-medium text-slate-400' : ''}`;
        const fmt = (v, unit, dp = 0) => (v === null || v === undefined ? 'Unavailable' : `${Number(v).toFixed(dp)}${unit ? ` ${unit}` : ''}`);

        setField('heart_rate_bpm', fmt(r.heart_rate_bpm, 'bpm'), valueCls(r.heart_rate_bpm));
        setField('spo2_percent', fmt(r.spo2_percent, '%'), valueCls(r.spo2_percent));
        setField('temperature_c', fmt(r.temperature_c, '°C', 1), valueCls(r.temperature_c));
        setField('activity_class', r.activity_class ? titleCase(r.activity_class) : 'Unavailable', valueCls(r.activity_class));
        const battery = r.battery_percent ?? d?.battery_percent ?? null;
        setField('battery_percent', fmt(battery, '%'), `${valueCls(battery)} ${battery !== null && battery < 20 ? 'text-amber-600' : ''}`);
        const sq = r.signal_quality ?? null;
        const sqTone = { good: 'text-teal-700', fair: 'text-amber-600', poor: 'text-red-600', unusable: 'text-red-600' }[sq] ?? '';
        setField('signal_quality', sq ? titleCase(sq) : 'Unavailable', `font-semibold ${sq ? sqTone : 'text-slate-400'}`);

        root.querySelectorAll('[data-sensor]').forEach((el) => {
            const key = el.dataset.sensor;
            if (!(key in avail)) {
                el.textContent = key === 'activity' && r.movement_index !== null && r.movement_index !== undefined ? `Movement index ${Number(r.movement_index).toFixed(2)}` : 'Sensor status not reported';
                el.className = 'mt-0.5 text-[11px] text-slate-400';
                return;
            }
            el.textContent = avail[key] ? 'Sensor available' : `Sensor unavailable${missing[key] ? ` · ${String(missing[key]).replaceAll('_', ' ')}` : ''}`;
            el.className = `mt-0.5 text-[11px] ${avail[key] ? 'text-teal-700' : 'text-red-600'}`;
        });

        setField('device_id', d?.device_id ?? 'None assigned');
        const c = connectivity(d);
        setField('connectivity', c.label, c.cls);
        setField('measured_at', r.measured_at ? `${dateTimeLabel(r.measured_at)} (${relativeLabel(r.measured_at)})` : 'No readings yet');
        const f = freshness(r.measured_at);
        setField('freshness', f.label, f.cls);
        setField('data_origin', r.data_origin ? originLabel(r.data_origin) : 'Unavailable');
        setField('fetched_at', `updated ${timeLabel(payload.fetched_at)}`);

        const rows = payload.telemetry ?? [];
        setField('history_count', String(rows.length));
        historyCharts.forEach(({ key, chart }) => {
            chart.data.labels = rows.map((row) => timeLabel(row.measured_at));
            chart.data.datasets[0].data = rows.map((row) => row[key] ?? null);
            chart.update();
        });
        renderEcgList(payload.ecg_recordings ?? []);
    }

    let failures = 0;
    async function poll() {
        try {
            const res = await fetch(liveUrl, { headers: { Accept: 'application/json' } });
            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }
            const data = await res.json();
            if (!data.ok) throw new Error(data.error ?? 'Backend error');
            failures = 0;
            setLiveState(true, 'Connected · polling every ' + pollMs / 1000 + ' s');
            renderMonitoring(data);
        } catch (e) {
            failures += 1;
            setLiveState(false, `Backend unavailable — showing last received data (${e.message})`);
        } finally {
            setTimeout(poll, failures ? Math.min(pollMs * 2 ** failures, 30000) : pollMs);
        }
    }
    poll();
}

document.querySelectorAll('#patient-live').forEach(initPatientLive);

/* ---------- Busy state for long-running server actions ---------- */
document.querySelectorAll('button[data-busy-label]').forEach((button) => {
    button.form?.addEventListener('submit', () => {
        button.disabled = true;
        button.textContent = button.dataset.busyLabel;
    });
});

/* ---------- Mobile sidebar toggle ---------- */
document.querySelectorAll('[data-toggle-sidebar]').forEach((btn) => {
    btn.addEventListener('click', () => {
        const sidebar = document.getElementById('sidebar');
        sidebar?.classList.toggle('hidden');
        sidebar?.classList.toggle('flex');
        btn.setAttribute('aria-expanded', sidebar?.classList.contains('flex') ? 'true' : 'false');
    });
});

/* ---------- Accessible tabs (WAI-ARIA tabs pattern: click, arrow keys, Home/End) ---------- */
document.querySelectorAll('[data-tabs]').forEach((group) => {
    const tabs = [...group.querySelectorAll('[role="tab"]')];
    const select = (tab, focus = false) => {
        tabs.forEach((t) => {
            const on = t === tab;
            t.setAttribute('aria-selected', on ? 'true' : 'false');
            t.tabIndex = on ? 0 : -1;
            const panel = document.getElementById(t.getAttribute('aria-controls'));
            if (panel) panel.hidden = !on;
        });
        if (focus) tab.focus();
        if (group.dataset.tabsHash !== undefined) history.replaceState(null, '', `#${tab.id}`);
    };
    tabs.forEach((tab, i) => {
        tab.addEventListener('click', (e) => {
            e.preventDefault();
            select(tab);
        });
        tab.addEventListener('keydown', (e) => {
            const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
            if (next === undefined) return;
            e.preventDefault();
            select(tabs[(next + tabs.length) % tabs.length], true);
        });
    });
    const fromHash = tabs.find((t) => `#${t.id}` === window.location.hash);
    select(fromHash ?? tabs.find((t) => t.getAttribute('aria-selected') === 'true') ?? tabs[0]);
});

/* Links such as "#tab-alerts" elsewhere on the page activate the matching tab. */
document.querySelectorAll('a[data-open-tab]').forEach((link) => {
    link.addEventListener('click', () => {
        const tab = document.getElementById(link.dataset.openTab);
        if (tab) {
            tab.click();
            tab.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    });
});

// Deep links such as #xai (from the alert centre) open the collapsed research disclosure they target.
const openHashDisclosure = () => {
    const target = window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    if (target instanceof HTMLDetailsElement) {
        target.open = true;
        target.scrollIntoView({ block: 'start' });
    }
};
openHashDisclosure();
window.addEventListener('hashchange', openHashDisclosure);
