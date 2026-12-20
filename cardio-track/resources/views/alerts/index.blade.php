@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'Alerts')
@section('heading', 'Monitoring alerts')
@section('subheading', 'Contextual research monitoring events · acknowledgement and resolution are audited')

@section('content')
<x-backend-error :message="$error" />
<div class="mb-4 flex flex-wrap gap-1.5" aria-label="Alert status filter" role="navigation">
    @foreach ([null => 'All', 'open' => 'Open', 'acknowledged' => 'Acknowledged', 'resolved' => 'Resolved'] as $v => $l)
        <a href="{{ route('alerts.index', array_filter(['status' => $v ?: null])) }}" @if ($status === ($v ?: null)) aria-current="page" @endif
           @class(['rounded-lg px-3 py-1.5 text-sm font-medium', 'bg-navy-900 text-white' => $status === ($v ?: null), 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50' => $status !== ($v ?: null)])>{{ $l }}</a>
    @endforeach
</div>

<div class="grid gap-6 xl:grid-cols-5">
    <section class="panel overflow-hidden xl:col-span-3" aria-label="Alert list">
        @if ($alerts->isEmpty())
            <x-empty icon="check-circle" title="No alerts in this view" />
        @else
        <div class="overflow-x-auto"><table class="table-base">
            <thead><tr><th>Alert</th><th>Patient</th><th>Priority</th><th>Status</th><th>Raised</th></tr></thead>
            <tbody class="divide-y divide-slate-100">
            @foreach ($alerts as $a)
                <tr @class(['cursor-pointer hover:bg-slate-50', 'bg-teal-50/60' => ($selected['id'] ?? null) === $a['id']])>
                    <td>
                        <a href="{{ route('alerts.index', array_filter(['status' => $status, 'alert' => $a['id']])) }}" class="font-medium text-navy-900 hover:text-teal-700">{{ $a['title'] }}</a>
                        <p class="text-xs text-slate-500">{{ Display::label($a['category']) }} · {{ $a['details']['reason_code'] ?? 'n/a' }}</p>
                    </td>
                    <td class="text-xs">@if (isset($patients[$a['patient_id']]))<a class="hover:underline" href="{{ route('patients.show', $a['patient_id']) }}">{{ Display::patientName($patients[$a['patient_id']]) }}</a>@else — @endif</td>
                    <td><x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }}</x-badge></td>
                    <td><x-badge :tone="Display::alertStatusTone($a['status'])">{{ ucfirst($a['status']) }}</x-badge></td>
                    <td class="text-xs text-slate-500">{{ Display::time($a['created_at'], true) }}</td>
                </tr>
            @endforeach
            </tbody>
        </table></div>
        @endif
    </section>

    <section class="panel xl:col-span-2" aria-label="Alert detail">
        @if (! $selected)
            <x-empty icon="bell" title="Select an alert">Choose an alert to review its contextual reasons, model evidence and audit history.</x-empty>
        @else
            @php $d = $selected['details'] ?? []; $ev = $d['evidence'] ?? []; $ctx = $d['context'] ?? []; @endphp
            <div class="panel-head">
                <div><h2 class="panel-title">{{ $selected['title'] }}</h2><p class="text-xs text-slate-500">{{ Display::patientName($patients[$selected['patient_id']] ?? null) }} · {{ Display::time($selected['created_at']) }}</p></div>
                <div class="flex gap-1"><x-badge :tone="Display::priorityTone($selected['priority'])">{{ ucfirst($selected['priority']) }}</x-badge><x-badge>{{ ucfirst($selected['status']) }}</x-badge></div>
            </div>
            @php
                $steps = ['open' => 'Raised', 'acknowledged' => 'Acknowledged', 'resolved' => 'Resolved'];
                $reached = ['open' => 0, 'acknowledged' => 1, 'resolved' => 2][$selected['status']] ?? 0;
                $autoResolvable = in_array($selected['category'], ['device_connectivity', 'device_maintenance', 'insufficient_ecg_signal_quality', 'missing_physiological_data', 'sensor_disconnection', 'stale_monitoring_data'], true);
            @endphp
            <ol class="flex items-center gap-2 border-b border-slate-100 px-5 py-3 text-xs" aria-label="Alert workflow progress" data-testid="alert-workflow">
                @foreach (array_values($steps) as $i => $step)
                    <li class="flex items-center gap-2" @if ($i === $reached) aria-current="step" @endif>
                        <span @class(['inline-flex h-6 w-6 items-center justify-center rounded-full font-semibold', 'bg-teal-700 text-white' => $i <= $reached, 'bg-slate-100 text-slate-500' => $i > $reached])>{{ $i < $reached ? '✓' : $i + 1 }}</span>
                        <span @class(['font-medium', 'text-navy-900' => $i <= $reached, 'text-slate-500' => $i > $reached])>{{ $step }}</span>
                        @if ($i < 2)<span class="h-px w-6 bg-slate-300" aria-hidden="true"></span>@endif
                    </li>
                @endforeach
            </ol>
            <div class="space-y-4 p-5 text-sm">
                <div>
                    <p class="label">Contextual reason</p>
                    <p class="text-slate-700">{{ $selected['reason'] }}</p>
                    <p class="mt-1 text-xs text-slate-500">Reason code <span class="font-mono">{{ $d['reason_code'] ?? 'n/a' }}</span> · policy <span class="font-mono">{{ $d['rule_version'] ?? 'n/a' }}</span> · repeats {{ $history['repeat_count'] ?? ($d['repeat_count'] ?? 1) }}</p>
                </div>
                @if ($ctx)
                <div>
                    <p class="label">Monitoring context</p>
                    <div class="flex flex-wrap gap-1.5">
                        <x-badge>Activity: {{ Display::label($ctx['activity_class'] ?? null) }}</x-badge>
                        <x-badge :tone="Display::qualityTone($ctx['signal_quality'] ?? null)">Signal: {{ Display::label($ctx['signal_quality'] ?? null) }}</x-badge>
                        <x-badge :tone="($ctx['device_state'] ?? '') === 'offline' ? 'red' : 'teal'">Device: {{ Display::label($ctx['device_state'] ?? null) }}</x-badge>
                        <x-origin-badge :origin="$ctx['data_origin'] ?? null" />
                    </div>
                </div>
                @endif
                @if (! empty($d['observations']))
                <div>
                    <p class="label">Observations</p>
                    <dl class="grid grid-cols-2 gap-x-3 gap-y-1 rounded-lg bg-slate-50 p-3 text-xs">
                        @foreach ($d['observations'] as $k => $v)
                            <dt class="text-slate-500">{{ Display::label($k) }}</dt><dd class="font-mono break-all">{{ match (true) { $v === null => 'Unavailable', is_bool($v) => ($v ? 'Yes' : 'No'), is_scalar($v) => (string) $v, default => json_encode($v) } }}</dd>
                        @endforeach
                    </dl>
                </div>
                @endif
                @if (! empty($ev['prediction_id']))
                <div>
                    <p class="label">Model evidence</p>
                    <p class="text-xs text-slate-600">Prediction <span class="font-mono">{{ $ev['prediction_id'] }}</span>@if (! empty($ev['explanation_id'])) · SHAP explanation <span class="font-mono">{{ $ev['explanation_id'] }}</span>@endif</p>
                    <a href="{{ route('patients.show', $selected['patient_id']) }}#xai" class="mt-1 inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">View classification and SHAP contributions <x-icon name="arrow-right" class="h-3.5 w-3.5" /></a>
                    @if (! empty($d['separation']['model_explanation']))<p class="mt-1 text-xs text-slate-500">{{ $d['separation']['model_explanation'] }} Contextual reasons are separate.</p>@endif
                </div>
                @endif

                @if ($selected['status'] !== 'resolved')
                <div class="flex flex-col gap-3 border-t border-slate-100 pt-4">
                    @if ($selected['status'] === 'open')
                        <form method="POST" action="{{ route('alerts.acknowledge', $selected['id']) }}">@csrf
                            <button class="btn btn-secondary w-full"><x-icon name="check" class="h-4 w-4" /> Acknowledge alert</button>
                        </form>
                    @endif
                    <p class="rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600" data-testid="resolution-policy">
                        @if ($autoResolvable)
                            Monitoring-condition alert: the contextual engine closes it automatically once the condition is no longer observed. A clinician can also resolve it manually with a note.
                        @else
                            This alert is <span class="font-semibold">never closed automatically</span> — it stays open until a clinician reviews it and records a manual resolution note (ECG classification and symptom alerts).
                        @endif
                    </p>
                    <form method="POST" action="{{ route('alerts.resolve', $selected['id']) }}" class="space-y-2">@csrf
                        <label for="notes" class="label">Resolution notes (required)</label>
                        <textarea id="notes" name="notes" rows="3" required minlength="3" maxlength="1000" class="input" placeholder="e.g. ECG reviewed; patient contacted; no further action in this research demo.">{{ old('notes') }}</textarea>
                        @error('notes')<p class="text-xs text-red-600">{{ $message }}</p>@enderror
                        <button class="btn btn-primary w-full">Resolve manually</button>
                        <p class="text-xs text-slate-500">Resolution records a reviewer decision. It does not imply clinical recovery.</p>
                    </form>
                </div>
                @endif

                <div class="border-t border-slate-100 pt-4">
                    <p class="label">Audit history</p>
                    @if ($history && ! empty($history['transitions']))
                        <ol class="relative ml-2 space-y-3 border-l border-slate-200 pl-4">
                            @foreach ($history['transitions'] as $t)
                                <li class="text-xs"><span class="absolute -left-1.5 mt-1 h-3 w-3 rounded-full border-2 border-white bg-teal-500"></span>
                                    <p class="font-medium text-navy-900">{{ Display::label($t['action'] ?? null) }}</p>
                                    <p class="text-slate-500">{{ Display::time($t['at'] ?? null) }}@if (! empty($t['previous_status'])) · from {{ $t['previous_status'] }}@endif · {{ ! empty($t['actor_user_id']) ? 'by clinician account' : 'by monitoring engine' }}</p>
                                    @if (! empty($t['note']))<p class="text-slate-600">“{{ $t['note'] }}”</p>@endif
                                </li>
                            @endforeach
                        </ol>
                        @if (! empty($history['resolution_notes']))<p class="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><span class="font-medium">Resolution notes:</span> {{ $history['resolution_notes'] }}</p>@endif
                    @else
                        <p class="text-xs text-slate-500">No recorded transitions.</p>
                    @endif
                </div>
            </div>
        @endif
    </section>
</div>
@endsection
