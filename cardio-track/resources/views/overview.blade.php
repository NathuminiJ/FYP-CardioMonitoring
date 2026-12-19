@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'Overview')
@section('heading', 'Monitoring overview')
@section('subheading', 'Live summary from the CardioMonitoring backend · refreshed '.now(config('cardiomon.display_timezone'))->format('H:i:s'))
@section('actions')
    <a href="{{ route('overview') }}" class="btn btn-secondary py-1.5 text-xs">Refresh</a>
@endsection

@section('content')
<x-backend-error :message="$error" />

@php
    $kpis = [
        ['Patients under monitoring', $totals['patients'] ?? null, 'users', 'text-navy-900', route('patients.index')],
        ['Active devices', $totals['active_devices'] ?? null, 'cpu', 'text-teal-700', route('devices.index')],
        ['Open monitoring alerts', $totals['open_alerts'] ?? null, 'bell', ($totals['open_alerts'] ?? 0) > 0 ? 'text-red-600' : 'text-navy-900', route('alerts.index', ['status' => 'open'])],
        ['Experimental classifications', $totals['predictions'] ?? null, 'sparkles', 'text-navy-900', route('explainability')],
    ];
@endphp
<div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
    @foreach ($kpis as [$label, $value, $icon, $tone, $href])
        <a href="{{ $href }}" class="panel group flex items-center justify-between gap-3 px-5 py-4 hover:border-teal-300">
            <div>
                <p class="text-xs font-medium text-slate-500">{{ $label }}</p>
                <p class="metric-value mt-1 {{ $tone }}">{{ $value ?? '—' }}</p>
            </div>
            <span class="rounded-lg bg-slate-50 p-2 text-slate-400 group-hover:text-teal-600"><x-icon :name="$icon" /></span>
        </a>
    @endforeach
</div>

<div class="mt-6 grid gap-6 xl:grid-cols-3">
    <section class="panel xl:col-span-2" aria-labelledby="patients-heading">
        <div class="panel-head">
            <h2 id="patients-heading" class="panel-title">Patients · latest physiological readings</h2>
            <a href="{{ route('patients.index') }}" class="text-xs font-medium text-teal-700 hover:underline">All patients</a>
        </div>
        @if ($patients->isEmpty())
            <x-empty icon="users" title="No patients available">Seed demonstration data with <code>scripts/demo_control.sh seed</code>.</x-empty>
        @else
        <div class="overflow-x-auto">
            <table class="table-base">
                <thead><tr><th>Patient</th><th>Heart rate</th><th>SpO₂</th><th>Temp.</th><th>Device</th><th>Experimental classification</th><th>Updated</th></tr></thead>
                <tbody class="divide-y divide-slate-100">
                @foreach ($patients as $id => $p)
                    @php $m = $monitoring[$id] ?? null; $r = $m['latest_reading'] ?? null; $d = ! empty($m['device']['device_id']) ? $m['device'] : null; $mr = $m['latest_model_result'] ?? null; @endphp
                    <tr class="hover:bg-slate-50/70">
                        <td>
                            <a href="{{ route('patients.show', $id) }}" class="font-medium text-navy-900 hover:text-teal-700">{{ Display::patientName($p) }}</a>
                            <p class="text-xs text-slate-500">{{ $p['display_code'] }}</p>
                            @if (count($m['active_alerts'] ?? []) > 0)<x-badge tone="red" class="mt-1">{{ count($m['active_alerts']) }} active alert(s)</x-badge>@endif
                        </td>
                        <td class="tabular-nums">{{ Display::value($r['heart_rate_bpm'] ?? null, 'bpm') }}</td>
                        <td class="tabular-nums">{{ Display::value($r['spo2_percent'] ?? null, '%') }}</td>
                        <td class="tabular-nums">{{ Display::value($r['temperature_c'] ?? null, '°C', 1) }}</td>
                        <td>
                            @if ($d)
                                @php $c = Display::connectivity($d); @endphp<x-badge :tone="$c['tone']">{{ $c['label'] }}</x-badge>
                                <p class="mt-1 text-xs text-slate-500">{{ $d['device_id'] }}</p>
                            @else <span class="text-xs text-slate-400">No device</span> @endif
                        </td>
                        <td>
                            @if ($mr && $mr['score'] !== null)
                                <x-badge :tone="$mr['predicted_class'] ? 'red' : 'teal'">{{ $mr['predicted_class'] ? 'Above threshold' : 'Below threshold' }}</x-badge>
                                <p class="mt-1 text-xs tabular-nums text-slate-500">score {{ number_format($mr['score'], 3) }} / thr {{ number_format($mr['threshold'], 3) }}</p>
                            @else <span class="text-xs text-slate-400">No classification</span> @endif
                        </td>
                        <td class="text-xs text-slate-500">{{ Display::time($r['measured_at'] ?? null, true) }}</td>
                    </tr>
                @endforeach
                </tbody>
            </table>
        </div>
        @endif
    </section>

    <section class="panel" aria-labelledby="alerts-heading">
        <div class="panel-head">
            <h2 id="alerts-heading" class="panel-title">Open monitoring alerts</h2>
            <a href="{{ route('alerts.index') }}" class="text-xs font-medium text-teal-700 hover:underline">Manage</a>
        </div>
        @forelse ($alerts as $a)
            <a href="{{ route('alerts.index', ['alert' => $a['id']]) }}" class="block border-b border-slate-100 px-5 py-3 last:border-0 hover:bg-slate-50">
                <div class="flex items-start justify-between gap-2">
                    <p class="text-sm font-medium text-navy-900">{{ $a['title'] }}</p>
                    <x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }}</x-badge>
                </div>
                <p class="mt-0.5 text-xs text-slate-500">{{ Display::patientName($patients[$a['patient_id']] ?? null) }} · {{ Display::time($a['created_at'], true) }}</p>
            </a>
        @empty
            <x-empty icon="check-circle" title="No open alerts">The contextual monitoring policy has not raised any open research alerts.</x-empty>
        @endforelse
    </section>
</div>

<section class="panel mt-6" aria-labelledby="devices-heading">
    <div class="panel-head">
        <h2 id="devices-heading" class="panel-title">Wearable devices</h2>
        <a href="{{ route('devices.index') }}" class="text-xs font-medium text-teal-700 hover:underline">Device management</a>
    </div>
    <div class="grid gap-px bg-slate-100 sm:grid-cols-2 xl:grid-cols-4">
        @forelse ($devices as $d)
            <div class="bg-white px-5 py-3">
                <div class="flex items-center justify-between">
                    <p class="text-sm font-medium text-navy-900">{{ $d['device_id'] }}</p>
                    @php $c = Display::connectivity($d); @endphp
                    <x-icon :name="$c['online'] ? 'wifi' : 'wifi-off'" class="h-4 w-4 {{ $c['online'] ? 'text-teal-600' : ($c['tone'] === 'red' ? 'text-red-500' : 'text-slate-400') }}" />
                </div>
                <p class="text-xs text-slate-500">{{ $c['label'] }} · battery {{ Display::value($d['battery_percent'], '%') }}</p>
                <p class="text-xs text-slate-400">Last seen {{ Display::time($d['last_seen_at'], true) }}</p>
            </div>
        @empty
            <div class="bg-white sm:col-span-2 xl:col-span-4"><x-empty icon="cpu" title="No devices registered" /></div>
        @endforelse
    </div>
</section>
@endsection
