import { BarController, BarElement, CategoryScale, Chart, LinearScale, Tooltip } from 'chart.js';

// Register only the Chart.js components in use so the bundle stays small.
Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

function renderHealthLatencyChart(canvas) {
    let points;
    try {
        points = JSON.parse(canvas.dataset.chartPoints ?? '[]');
    } catch {
        console.error('Invalid chart data for', canvas);
        return;
    }

    new Chart(canvas, {
        type: 'bar',
        data: {
            labels: points.map((point) => point.label),
            datasets: [
                {
                    label: 'Check latency (ms)',
                    data: points.map((point) => point.latency_ms),
                    backgroundColor: 'rgba(190, 18, 60, 0.7)',
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            scales: {
                y: { beginAtZero: true, title: { display: true, text: 'milliseconds' } },
            },
        },
    });
}

document.querySelectorAll('canvas[data-chart="health-latency"]').forEach(renderHealthLatencyChart);
