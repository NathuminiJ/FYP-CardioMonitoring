@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'Overview')
@section('heading', 'Patient review dashboard')
@section('subheading', 'Patients ordered by monitoring priority · data retrieved from the backend at '.now(config('cardiomon.display_timezone'))->format('H:i:s'))
@section('actions')
    <a href="{{ route('overview') }}" class="btn btn-secondary py-1.5 text-xs">Refresh</a>
@endsection

@section('content')
<x-backend-error :message="$error" />

@php
    $online = collect($devices)->filter(fn ($d) => Display::connectivity($d)['online'])->count();
    $kpis = [
        ['High priority', $counts['high'], 'patients with an open high-priority alert', 'red', 'alert'],
        ['Review needed', $counts['medium'], 'patients with an open medium-priority alert', 'amber', 'bell'],
        ['Monitoring issues', $counts['issues'], 'no open alert, but device, data or signal needs checking', 'blue', 'wifi-off'],
        ['Wearables connected', $online.' / '.count($devices), 'heartbeat within the last 5 minutes', 'teal', 'wifi'],
    ];
    $toneText = ['red' => 'text-red-700', 'amber' => 'text-amber-700', 'blue' => 'text-sky-800', 'teal' => 'text-teal-800'];
    $toneBar = ['red' => 'bg-red-500', 'amber' => 'bg-amber-500', 'blue' => 'bg-sky-500', 'teal' => 'bg-teal-500'];
@endphp
<section aria-label="Monitoring summary" class="grid grid-cols-2 gap-3 xl:grid-cols-4">
    @foreach ($kpis as [$label, $value, $help, $tone, $icon])
        <div class="panel relative overflow-hidden px-5 py-4" data-kpi="{{ \Illuminate\Support\Str::slug($label) }}">
            <span class="absolute inset-y-0 left-0 w-1 {{ $toneBar[$tone] }}" aria-hidden="true"></span>
            <div class="flex items-center justify-between gap-2">
                <p class="text-sm font-medium text-slate-600">{{ $label }}</p>
                <x-icon :name="$icon" class="h-4 w-4 {{ $toneText[$tone] }}" />
            </div>
            <p class="metric-value mt-1 {{ $toneText[$tone] }}">{{ $value }}</p>
            <p class="mt-0.5 text-xs text-slate-500">{{ $help }}</p>
        </div>
    @endforeach
</section>

<section class="panel mt-6" aria-labelledby="queue-heading">
    <div class="panel-head">
        <div>
            <h2 id="queue-heading" class="panel-title">Review queue</h2>
            <p class="text-xs text-slate-500">Order: open high-priority alert → open medium-priority alert → device, data or signal issue → no open alerts. Ordering is a display aid; it is not a clinical risk score.</p>
        </div>
        <a href="{{ route('patients.index') }}" class="text-sm font-medium text-teal-700 hover:underline">All patients</a>
    </div>
    @if ($queue->isEmpty())
        <x-empty icon="users" title="No patients available">Seed demonstration data with <code>scripts/demo_control.sh seed</code>.</x-empty>
    @else
    <ol class="divide-y divide-slate-100" data-testid="review-queue">
        @foreach ($queue as $id => $row)
            @php
                $p = $row['patient']; $m = $row['monitoring']; $t = $row['triage'];
                $r = $m['latest_reading'] ?? []; $d = ! empty($m['device']['device_id']) ? $m['device'] : null;
                $mr = ! empty($m['latest_model_result']['prediction_id']) ? $m['latest_model_result'] : null;
                $c = Display::connectivity($d); $f = Display::freshness($r['measured_at'] ?? null);
            @endphp
            <li class="relative grid gap-3 px-5 py-4 hover:bg-slate-50/70 md:grid-cols-12 md:items-center" data-priority-rank="{{ $t['rank'] }}">
                <span class="absolute inset-y-0 left-0 w-1 {{ $toneBar[$t['tone']] ?? 'bg-teal-500' }}" aria-hidden="true"></span>
                <div class="md:col-span-4">
                    <div class="flex flex-wrap items-center gap-2">
                        <x-badge :tone="$t['tone']">{{ $t['label'] }}</x-badge>
                        <a href="{{ route('patients.show', $id) }}" class="text-base font-semibold text-navy-900 hover:text-teal-700">{{ Display::patientName($p) }}</a>
                        <span class="font-mono text-xs text-slate-500">{{ $p['display_code'] }}</span>
                    </div>
                    <ul class="mt-1.5 space-y-0.5 text-sm text-slate-600">
                        @foreach (array_slice($t['reasons'], 0, 3) as $reason)<li class="flex gap-1.5"><span aria-hidden="true" class="text-slate-500">•</span>{{ $reason }}</li>@endforeach
                        @if (count($t['reasons']) > 3)<li class="text-xs text-slate-500">+ {{ count($t['reasons']) - 3 }} more</li>@endif
                    </ul>
                </div>
                <dl class="grid grid-cols-3 gap-2 text-sm md:col-span-4">
                    <div><dt class="text-xs text-slate-500">Heart rate</dt><dd class="font-semibold tabular-nums {{ isset($r['heart_rate_bpm']) ? 'text-navy-900' : 'text-slate-500' }}">{{ Display::value($r['heart_rate_bpm'] ?? null, 'bpm') }}</dd></div>
                    <div><dt class="text-xs text-slate-500">SpO₂</dt><dd class="font-semibold tabular-nums {{ isset($r['spo2_percent']) ? 'text-navy-900' : 'text-slate-500' }}">{{ Display::value($r['spo2_percent'] ?? null, '%') }}</dd></div>
                    <div><dt class="text-xs text-slate-500">Skin temp.</dt><dd class="font-semibold tabular-nums {{ isset($r['temperature_c']) ? 'text-navy-900' : 'text-slate-500' }}">{{ Display::value($r['temperature_c'] ?? null, '°C', 1) }}</dd></div>
                    <div class="col-span-3"><dd><x-badge :tone="$f['tone']"><x-icon name="clock" class="h-3 w-3" /> {{ $f['label'] }}</x-badge> @if (! empty($r['data_origin']))<x-origin-badge :origin="$r['data_origin']" />@endif</dd></div>
                </dl>
                <div class="space-y-1.5 text-sm md:col-span-3">
                    <p><span class="text-xs text-slate-500">Wearable</span><br><x-badge :tone="$c['tone']"><x-icon :name="$c['online'] ? 'wifi' : 'wifi-off'" class="h-3 w-3" /> {{ $c['label'] }}</x-badge> @if ($d)<span class="text-xs text-slate-500">battery {{ Display::value($d['battery_percent'] ?? null, '%') }}</span>@endif</p>
                    <p><span class="text-xs text-slate-500">Experimental ECG classification</span><br>
                        @if ($mr && $mr['score'] !== null)
                            <x-badge :tone="$mr['predicted_class'] ? 'red' : 'slate'">{{ $mr['predicted_class'] ? 'Above model threshold' : 'Below model threshold' }}</x-badge>
                        @else <span class="text-xs text-slate-500">No classification yet</span> @endif
                    </p>
                </div>
                <div class="md:col-span-1 md:text-right">
                    <a href="{{ route('patients.show', $id) }}" class="btn btn-secondary py-1.5 text-xs" aria-label="Review {{ Display::patientName($p) }}">Review <x-icon name="arrow-right" class="h-3.5 w-3.5" /></a>
                </div>
            </li>
        @endforeach
    </ol>
    @endif
</section>

<div class="mt-6 grid gap-6 xl:grid-cols-2">
    <section class="panel" aria-labelledby="alerts-heading">
        <div class="panel-head">
            <h2 id="alerts-heading" class="panel-title">Latest open alerts</h2>
            <a href="{{ route('alerts.index', ['status' => 'open']) }}" class="text-sm font-medium text-teal-700 hover:underline">Alert centre</a>
        </div>
        @forelse ($alerts as $a)
            <a href="{{ route('alerts.index', ['alert' => $a['id']]) }}" class="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-3 last:border-0 hover:bg-slate-50">
                <div>
                    <p class="text-sm font-medium text-navy-900">{{ $a['title'] }}</p>
                    <p class="mt-0.5 text-xs text-slate-500">{{ Display::patientName($patients[$a['patient_id']] ?? null) }} · raised {{ Display::time($a['created_at'], true) }}</p>
                </div>
                <x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }} priority</x-badge>
            </a>
        @empty
            <x-empty icon="check-circle" title="No open alerts">The contextual monitoring policy has not raised any open research alerts. This is not evidence that patients are clinically well.</x-empty>
        @endforelse
    </section>

    <section class="panel" aria-labelledby="devices-heading">
        <div class="panel-head">
            <h2 id="devices-heading" class="panel-title">Wearable connectivity</h2>
            <a href="{{ route('devices.index') }}" class="text-sm font-medium text-teal-700 hover:underline">Devices</a>
        </div>
        <ul class="divide-y divide-slate-100">
            @forelse ($devices as $d)
                @php $c = Display::connectivity($d); @endphp
                <li class="flex items-center justify-between gap-3 px-5 py-3">
                    <div class="min-w-0">
                        <p class="truncate text-sm font-medium text-navy-900">{{ ! empty($d['assigned_patient_id']) ? Display::patientName($patients[$d['assigned_patient_id']] ?? null) : 'Unassigned' }} <span class="font-mono text-xs font-normal text-slate-500">{{ $d['device_id'] }}</span></p>
                        <p class="text-xs text-slate-500">Last heartbeat {{ Display::time($d['last_seen_at'], true) }} · battery {{ Display::value($d['battery_percent'], '%') }}</p>
                    </div>
                    <x-badge :tone="$c['tone']"><x-icon :name="$c['online'] ? 'wifi' : 'wifi-off'" class="h-3 w-3" /> {{ $c['label'] }}</x-badge>
                </li>
            @empty
                <li><x-empty icon="cpu" title="No devices registered" /></li>
            @endforelse
        </ul>
    </section>
</div>
@endsection
