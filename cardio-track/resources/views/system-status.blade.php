@extends('layouts.guest')

@section('title', 'System status')

@php
    $report = $health['report'];
    $overall = ! $health['reachable'] ? 'unreachable' : ($report['status'] ?? 'unknown');
    $badge = [
        'healthy' => 'bg-emerald-100 text-emerald-800',
        'degraded' => 'bg-amber-100 text-amber-800',
        'unhealthy' => 'bg-red-100 text-red-800',
        'unreachable' => 'bg-red-100 text-red-800',
    ][$overall] ?? 'bg-slate-200 text-slate-800';
    $componentBadge = ['up' => 'text-emerald-700', 'down' => 'text-red-700', 'disabled' => 'text-slate-500'];
@endphp

@section('content')
    <div class="mb-6">
        <h1 class="text-2xl font-semibold">System status</h1>
        <p class="mt-1 text-sm text-slate-600">
            Phase 1 foundation. This page shows the <strong>live</strong> health of the CardioMonitoring backend API.
            Patient monitoring screens are implemented in later phases; no patient or physiological data is shown here.
        </p>
    </div>

    <section class="grid grid-cols-1 gap-6 md:grid-cols-3">
        <div class="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 class="text-sm font-medium text-slate-500">Backend API</h2>
            <p class="mt-2">
                <span data-testid="overall-status" class="inline-block rounded-full px-3 py-1 text-sm font-semibold {{ $badge }}">{{ $overall }}</span>
            </p>
            <dl class="mt-4 space-y-1 text-sm">
                <div class="flex justify-between gap-4"><dt class="shrink-0 text-slate-500">Endpoint</dt><dd class="min-w-0 truncate font-mono text-xs" title="{{ $apiBaseUrl }}/health">{{ $apiBaseUrl }}/health</dd></div>
                <div class="flex justify-between gap-4"><dt class="text-slate-500">HTTP status</dt><dd>{{ $health['http_status'] ?? '—' }}</dd></div>
                @if ($report)
                    <div class="flex justify-between gap-4"><dt class="text-slate-500">Service version</dt><dd>{{ $report['version'] ?? '—' }} (API {{ $report['api_version'] ?? '—' }})</dd></div>
                    <div class="flex justify-between gap-4"><dt class="text-slate-500">Environment</dt><dd>{{ $report['environment'] ?? '—' }}</dd></div>
                    <div><dt class="text-slate-500">Reported at (UTC)</dt><dd class="break-all font-mono text-xs">{{ $report['timestamp'] ?? '—' }}</dd></div>
                @endif
                @if ($health['request_id'])
                    <div><dt class="text-slate-500">Request ID</dt><dd class="break-all font-mono text-xs">{{ $health['request_id'] }}</dd></div>
                @endif
            </dl>
            @if ($health['error'])
                <p class="mt-4 rounded bg-red-50 p-3 text-sm text-red-800" role="alert">{{ $health['error'] }} Start it with <code>scripts/start_backend.sh</code>.</p>
            @endif
        </div>

        <div class="rounded-lg border border-slate-200 bg-white p-5 shadow-sm md:col-span-2">
            <h2 class="text-sm font-medium text-slate-500">Dependency checks</h2>
            @if ($report && ! empty($report['checks']))
                <div class="mt-3 overflow-x-auto">
                <table class="w-full text-left text-sm">
                    <thead class="text-xs uppercase text-slate-500">
                        <tr><th class="py-2">Component</th><th>Status</th><th>Critical</th><th>Check</th><th class="text-right">Latency (ms)</th></tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        @foreach ($report['checks'] as $name => $check)
                            <tr>
                                <td class="py-2 font-mono text-xs">{{ $name }}</td>
                                <td class="font-medium {{ $componentBadge[$check['status']] ?? '' }}">{{ $check['status'] }}</td>
                                <td>{{ ($check['critical'] ?? false) ? 'yes' : 'no' }}</td>
                                <td class="font-mono text-xs">{{ $check['check'] ?? '—' }}</td>
                                <td class="text-right tabular-nums">{{ isset($check['latency_ms']) ? number_format($check['latency_ms'], 3) : '—' }}</td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
                </div>

                @if (count($latencyPoints) > 0)
                    <div class="mt-6 h-48">
                        <canvas
                            data-chart="health-latency"
                            data-chart-points='@json($latencyPoints)'
                            aria-label="Measured dependency check latency in milliseconds"
                            role="img"
                        ></canvas>
                    </div>
                    <p class="mt-2 text-xs text-slate-500">Latencies measured by the backend for this request (Chart.js).</p>
                @endif
            @else
                <p class="mt-3 text-sm text-slate-600">No health report available.</p>
            @endif
        </div>
    </section>
@endsection
