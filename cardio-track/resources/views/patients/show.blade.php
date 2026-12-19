@extends('layouts.app')
@use('App\Support\Display')

@section('title', Display::patientName($patient))
@section('heading', Display::patientName($patient))
@section('subheading', ($patient['display_code'] ?? '').' · '.Display::label($patient['monitoring_status'] ?? null).' · Sex: '.Display::label($patient['sex'] ?? null))
@section('actions')
    <a href="{{ route('patients.edit', $patientId) }}" class="btn btn-secondary py-1.5 text-xs"><x-icon name="edit" class="h-4 w-4" /> Edit</a>
@endsection

@section('content')
<x-backend-error :message="$error" />

@if (session('analysis'))
    <div class="mb-4 rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-900" role="status">
        <p class="font-medium">ECG analysis pipeline completed</p>
        <ol class="mt-1 list-decimal pl-5 text-teal-800">@foreach (session('analysis') as $s)<li>{{ $s }}</li>@endforeach</ol>
    </div>
@endif

<div id="patient-live" data-live-url="{{ route('live.patient', $patientId) }}" data-ecg-url="{{ route('live.ecg', '__ID__') }}" data-poll-seconds="{{ $pollSeconds }}">

    {{-- Live status bar --}}
    <div class="panel mb-4 flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3 text-sm">
        <span class="flex items-center gap-2">
            <span class="relative flex h-2.5 w-2.5"><span data-live-dot class="h-2.5 w-2.5 rounded-full bg-slate-300"></span></span>
            <span data-live-state class="font-medium text-slate-600">Connecting to backend…</span>
        </span>
        <span class="flex items-center gap-1.5 text-slate-500"><x-icon name="cpu" class="h-4 w-4" /> Device <span data-field="device_id" class="font-mono text-slate-700">—</span></span>
        <span class="flex items-center gap-1.5 text-slate-500"><x-icon name="wifi" class="h-4 w-4" /> <span data-field="connectivity">—</span></span>
        <span class="flex items-center gap-1.5 text-slate-500"><x-icon name="clock" class="h-4 w-4" /> Last reading <span data-field="measured_at" class="text-slate-700">—</span></span>
        <span class="flex items-center gap-1.5 text-slate-500">Origin <span data-field="data_origin" class="text-slate-700">—</span></span>
        <span class="ml-auto text-xs text-slate-400">Polling every {{ $pollSeconds }} s · <span data-field="fetched_at">—</span></span>
    </div>

    {{-- Vital signs --}}
    @php
        $cards = [
            ['heart_rate_bpm', 'Heart rate', 'heart', 'bpm', 'heart_rate'],
            ['spo2_percent', 'SpO₂', 'droplet', '%', 'spo2'],
            ['temperature_c', 'Skin temperature', 'thermo', '°C', 'skin_temperature'],
            ['activity_class', 'Activity', 'activity', '', 'activity'],
            ['battery_percent', 'Battery', 'battery', '%', null],
            ['signal_quality', 'Signal quality', 'signal', '', null],
        ];
    @endphp
    <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        @foreach ($cards as [$key, $label, $icon, $unit, $sensor])
            <div class="panel px-4 py-3.5" data-card="{{ $key }}">
                <div class="flex items-center justify-between text-xs font-medium text-slate-500">
                    {{ $label }} <x-icon :name="$icon" class="h-4 w-4 text-slate-400" />
                </div>
                <p class="metric-value mt-1.5"><span data-field="{{ $key }}" data-unit="{{ $unit }}" class="text-slate-300">—</span></p>
                @if ($sensor)<p class="mt-0.5 text-[11px] text-slate-400" data-sensor="{{ $sensor }}">Sensor status unknown</p>@endif
            </div>
        @endforeach
    </div>

    {{-- ECG --}}
    <section class="panel mt-6" aria-labelledby="ecg-heading">
        <div class="panel-head">
            <div>
                <h2 id="ecg-heading" class="panel-title">ECG waveform</h2>
                <p class="text-xs text-slate-500">Stored recording samples rendered exactly as received. No synthetic animation.</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
                <label for="ecg-select" class="sr-only">ECG recording</label>
                <select id="ecg-select" class="input w-auto py-1.5 text-xs" data-ecg-select><option value="">Loading recordings…</option></select>
                <form method="POST" action="{{ route('predictions.analyse', $patientId) }}" data-analyse-form>
                    @csrf
                    <input type="hidden" name="recording_id" data-analyse-recording>
                    <button class="btn btn-primary py-1.5 text-xs" data-analyse-button disabled><x-icon name="play" class="h-3.5 w-3.5" /> Run classification + SHAP</button>
                </form>
            </div>
        </div>
        <div class="p-5">
            <div class="relative h-64 rounded-lg bg-[linear-gradient(#fde8e8_1px,transparent_1px),linear-gradient(90deg,#fde8e8_1px,transparent_1px)] bg-[size:20px_20px]">
                <canvas data-chart="ecg" aria-label="ECG waveform chart" role="img"></canvas>
                <div data-ecg-empty class="absolute inset-0 flex items-center justify-center text-sm text-slate-500">Loading ECG…</div>
            </div>
            <dl class="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 text-xs sm:grid-cols-3 xl:grid-cols-6">
                <div><dt class="text-slate-500">Lead</dt><dd data-ecg="lead">—</dd></div>
                <div><dt class="text-slate-500">Sampling</dt><dd data-ecg="fs">—</dd></div>
                <div><dt class="text-slate-500">Origin</dt><dd data-ecg="origin">—</dd></div>
                <div><dt class="text-slate-500">Source</dt><dd data-ecg="source" class="font-mono">—</dd></div>
                <div><dt class="text-slate-500">Signal quality</dt><dd data-ecg="quality">—</dd></div>
                <div><dt class="text-slate-500">Recorded</dt><dd data-ecg="time">—</dd></div>
            </dl>
        </div>
    </section>

    {{-- History --}}
    <section class="panel mt-6" aria-labelledby="history-heading">
        <div class="panel-head">
            <h2 id="history-heading" class="panel-title">Physiological history</h2>
            <p class="text-xs text-slate-500">Most recent <span data-field="history_count">0</span> stored readings · gaps indicate unavailable measurements</p>
        </div>
        <div class="grid gap-4 p-5 lg:grid-cols-3">
            <div><p class="mb-1 text-xs font-medium text-slate-600">Heart rate (bpm)</p><div class="h-44"><canvas data-chart="history" data-series="heart_rate_bpm" data-color="#dc2626"></canvas></div></div>
            <div><p class="mb-1 text-xs font-medium text-slate-600">SpO₂ (%)</p><div class="h-44"><canvas data-chart="history" data-series="spo2_percent" data-color="#0d9488"></canvas></div></div>
            <div><p class="mb-1 text-xs font-medium text-slate-600">Skin temperature (°C)</p><div class="h-44"><canvas data-chart="history" data-series="temperature_c" data-color="#d97706"></canvas></div></div>
        </div>
    </section>
</div>

{{-- AI classification --}}
<section id="ai" class="panel mt-6" aria-labelledby="ai-heading">
    <div class="panel-head">
        <div>
            <h2 id="ai-heading" class="panel-title">Experimental AI classification</h2>
            <p class="text-xs text-slate-500">PTB-XL MI-associated ECG pattern classifier · research output, not a diagnosis</p>
        </div>
    </div>
    @if (! $modelResult)
        <x-empty icon="sparkles" title="No classification yet">Select a stored ECG recording above and run the frozen-model classification.</x-empty>
    @else
        @php $above = (int) ($modelResult['predicted_class'] ?? 0) === 1; @endphp
        <div class="grid gap-5 p-5 lg:grid-cols-3">
            <div class="rounded-xl border {{ $above ? 'border-red-200 bg-red-50' : 'border-teal-200 bg-teal-50' }} p-4">
                <p class="text-xs font-semibold tracking-wide uppercase {{ $above ? 'text-red-700' : 'text-teal-800' }}">Classification result</p>
                <p class="mt-1 text-xl font-semibold {{ $above ? 'text-red-800' : 'text-teal-900' }}">{{ $above ? 'Above threshold' : 'Below threshold' }}</p>
                <p class="mt-1 text-xs {{ $above ? 'text-red-800' : 'text-teal-900' }}">{{ $above ? 'MI-associated ECG pattern flagged for clinician review.' : 'No MI-associated pattern flagged. This is not evidence of medical safety.' }}</p>
                @php $pct = max(0, min(100, ($modelResult['score'] ?? 0) * 100)); $thrPct = max(0, min(100, ($modelResult['threshold'] ?? 0) * 100)); @endphp
                <div class="relative mt-4 h-2 rounded-full bg-white/80" aria-hidden="true">
                    <div class="h-2 rounded-full {{ $above ? 'bg-red-500' : 'bg-teal-600' }}" style="width: {{ $pct }}%"></div>
                    <div class="absolute -top-1 h-4 w-0.5 bg-navy-900" style="left: {{ $thrPct }}%" title="Threshold"></div>
                </div>
                <p class="mt-1 text-[11px] text-slate-600">Bar: calibrated score · marker: frozen threshold</p>
            </div>
            <dl class="grid grid-cols-2 gap-x-4 gap-y-2.5 text-sm lg:col-span-2">
                <div><dt class="text-xs text-slate-500">Frozen model</dt><dd class="font-mono text-xs">{{ $modelResult['model_id'] }}</dd></div>
                <div><dt class="text-xs text-slate-500">Model version</dt><dd class="text-xs">{{ $prediction['model_version'] ?? 'Unavailable' }}</dd></div>
                <div><dt class="text-xs text-slate-500">Calibrated classification score</dt><dd class="font-mono tabular-nums">{{ number_format($modelResult['score'], 4) }}</dd></div>
                <div><dt class="text-xs text-slate-500">Classification threshold</dt><dd class="font-mono tabular-nums">{{ number_format($modelResult['threshold'], 4) }}</dd></div>
                <div><dt class="text-xs text-slate-500">Prediction time</dt><dd class="text-xs">{{ Display::time($prediction['created_at'] ?? null) }}</dd></div>
                <div><dt class="text-xs text-slate-500">Processing duration</dt><dd class="text-xs">{{ isset($prediction['processing_duration_ms']) ? number_format($prediction['processing_duration_ms'], 1).' ms' : 'Unavailable' }}</dd></div>
                <div><dt class="text-xs text-slate-500">Signal quality</dt><dd><x-badge :tone="Display::qualityTone($prediction['signal_quality'] ?? null)">{{ Display::label($prediction['signal_quality'] ?? null) }}</x-badge></dd></div>
                <div><dt class="text-xs text-slate-500">Input data</dt><dd><x-origin-badge :origin="$prediction['data_origin'] ?? null" /></dd></div>
                <div class="col-span-2 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
                    <span class="font-semibold text-slate-700">Research limitations.</span>
                    {{ $modelResult['label_note'] ?? 'Experimental classification of PTB-XL MI-associated ECG patterns.' }}
                    The score is not a probability of a future cardiac event and has not been clinically validated for post-discharge ACS deterioration.
                </div>
            </dl>
        </div>
    @endif
</section>

{{-- Explainable AI --}}
<section id="xai" class="panel mt-6" aria-labelledby="xai-heading">
    <div class="panel-head">
        <div>
            <h2 id="xai-heading" class="panel-title">Explainable AI · SHAP feature contributions</h2>
            <p class="text-xs text-slate-500">Generated by the backend from the frozen model for this exact prediction</p>
        </div>
        @if ($modelResult)
            <form method="POST" action="{{ route('predictions.lime', $modelResult['prediction_id']) }}">
                @csrf <input type="hidden" name="patient_id" value="{{ $patientId }}">
                <button class="btn btn-secondary py-1.5 text-xs" data-busy-label="Generating LIME…">{{ $lime ? 'Regenerate LIME' : 'Generate LIME comparison' }}</button>
            </form>
        @endif
    </div>
    <div class="p-5">
        @if ($shap)
            @include('patients._explanation', ['explanation' => $shap])
        @else
            <x-empty icon="sparkles" title="No SHAP explanation for the latest classification">Run classification + SHAP on a stored ECG recording.</x-empty>
        @endif
    </div>
    @if ($lime)
        <div class="border-t border-slate-100 p-5">
            <h3 class="mb-3 text-sm font-semibold text-navy-900">LIME local surrogate explanation</h3>
            @include('patients._explanation', ['explanation' => $lime])
        </div>
    @endif
</section>

<div class="mt-6 grid gap-6 xl:grid-cols-2">
    {{-- Alerts --}}
    <section class="panel" aria-labelledby="palerts-heading">
        <div class="panel-head"><h2 id="palerts-heading" class="panel-title">Monitoring alerts</h2><a class="text-xs font-medium text-teal-700 hover:underline" href="{{ route('alerts.index') }}">Alert centre</a></div>
        @forelse ($alerts as $a)
            <div class="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-3 last:border-0">
                <div>
                    <p class="text-sm font-medium text-navy-900">{{ $a['title'] }}</p>
                    <p class="text-xs text-slate-500">{{ $a['reason'] }}</p>
                    <p class="mt-0.5 text-[11px] text-slate-400">{{ Display::time($a['created_at']) }} · {{ $a['details']['reason_code'] ?? $a['category'] }}</p>
                </div>
                <div class="flex flex-col items-end gap-1">
                    <x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }}</x-badge>
                    <x-badge :tone="$a['status'] === 'open' ? 'red' : ($a['status'] === 'acknowledged' ? 'amber' : 'slate')">{{ ucfirst($a['status']) }}</x-badge>
                    <a href="{{ route('alerts.index', ['alert' => $a['id']]) }}" class="text-[11px] font-medium text-teal-700 hover:underline">Review</a>
                </div>
            </div>
        @empty
            <x-empty icon="check-circle" title="No alerts for this patient" />
        @endforelse
    </section>

    {{-- Device --}}
    <section class="panel" aria-labelledby="pdevice-heading">
        <div class="panel-head"><h2 id="pdevice-heading" class="panel-title">Wearable assignment</h2></div>
        <div class="p-5">
            @php $assigned = collect($devices)->firstWhere('assigned_patient_id', $patientId); @endphp
            <p class="text-sm text-slate-600">Currently assigned:
                @if ($assigned)<span class="font-mono text-navy-900">{{ $assigned['device_id'] }}</span> <x-badge :tone="$assigned['is_simulated'] ? 'violet' : 'teal'">{{ $assigned['is_simulated'] ? 'Simulated device' : 'Physical prototype' }}</x-badge>
                @else <span class="text-slate-400">none</span> @endif
            </p>
            <form method="POST" action="{{ route('patients.device', $patientId) }}" class="mt-4 flex flex-wrap items-end gap-2">
                @csrf
                <div class="min-w-48 flex-1">
                    <label class="label" for="device_id">Assign device</label>
                    <select class="input" id="device_id" name="device_id" required>
                        @foreach ($devices as $d)
                            <option value="{{ $d['device_id'] }}" @selected($assigned && $assigned['device_id'] === $d['device_id'])>{{ $d['device_id'] }} {{ $d['assigned_patient_id'] && $d['assigned_patient_id'] !== $patientId ? '(assigned elsewhere)' : '' }}</option>
                        @endforeach
                    </select>
                </div>
                <button class="btn btn-secondary">Assign</button>
            </form>
            <dl class="mt-5 grid grid-cols-2 gap-2 text-xs">
                <dt class="text-slate-500">Contact phone</dt><dd>{{ $patient['contact_phone'] ?? 'Not recorded' }}</dd>
                <dt class="text-slate-500">Discharge date</dt><dd>{{ $patient['discharge_date'] ?? 'Not recorded' }}</dd>
                <dt class="text-slate-500">Record source</dt><dd>{{ Display::label($patient['data_source'] ?? null) }}</dd>
            </dl>
            @if (! empty($patient['clinical_notes']))<p class="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">{{ $patient['clinical_notes'] }}</p>@endif
        </div>
    </section>

    {{-- Symptoms --}}
    <section class="panel" aria-labelledby="psym-heading">
        <div class="panel-head"><h2 id="psym-heading" class="panel-title">Patient-reported symptoms</h2><span class="text-xs text-slate-400">From Heart Guard</span></div>
        @forelse ($symptoms as $s)
            <div class="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-2.5 last:border-0">
                <div><p class="text-sm font-medium text-navy-900">{{ Display::label($s['symptom_code']) }}</p>@if ($s['notes'])<p class="text-xs text-slate-500">{{ $s['notes'] }}</p>@endif</div>
                <div class="text-right"><x-badge :tone="in_array($s['severity'], ['severe'], true) ? 'red' : (($s['severity'] ?? '') === 'moderate' ? 'amber' : 'slate')">{{ Display::label($s['severity']) }}</x-badge><p class="mt-0.5 text-[11px] text-slate-400">{{ Display::time($s['reported_at']) }}</p></div>
            </div>
        @empty
            <x-empty icon="clipboard" title="No symptom reports" />
        @endforelse
    </section>

    {{-- Weights --}}
    <section class="panel" aria-labelledby="pweight-heading">
        <div class="panel-head"><h2 id="pweight-heading" class="panel-title">Weight history</h2></div>
        @if (empty($weights))
            <x-empty icon="scale" title="No weight measurements" />
        @else
            <div class="p-5">
                <div class="h-40"><canvas data-chart="series" data-label="Weight (kg)" data-color="#1b3761" data-points='@json(collect($weights)->reverse()->values()->map(fn ($w) => ['t' => $w['measured_at'], 'v' => $w['weight_kg']]))'></canvas></div>
                <table class="table-base mt-3"><thead><tr><th>Measured</th><th>Weight</th><th>Notes</th></tr></thead><tbody class="divide-y divide-slate-100">
                    @foreach (array_slice($weights, 0, 6) as $w)<tr><td class="text-xs">{{ Display::time($w['measured_at']) }}</td><td class="tabular-nums">{{ number_format($w['weight_kg'], 1) }} kg</td><td class="text-xs text-slate-500">{{ $w['notes'] ?? '' }}</td></tr>@endforeach
                </tbody></table>
            </div>
        @endif
    </section>
</div>

<section class="panel mt-6" aria-labelledby="ppred-heading">
    <div class="panel-head"><h2 id="ppred-heading" class="panel-title">Classification history</h2></div>
    @if (empty($predictions))
        <x-empty icon="sparkles" title="No classifications recorded" />
    @else
    <div class="overflow-x-auto"><table class="table-base">
        <thead><tr><th>Time</th><th>Model</th><th>Score</th><th>Threshold</th><th>Result</th><th>Signal</th><th>Duration</th><th>Origin</th></tr></thead>
        <tbody class="divide-y divide-slate-100">
        @foreach ($predictions as $p)
            <tr>
                <td class="text-xs">{{ Display::time($p['created_at']) }}</td>
                <td class="font-mono text-[11px]">{{ $p['model_id'] }}</td>
                <td class="font-mono tabular-nums">{{ $p['score'] !== null ? number_format($p['score'], 4) : '—' }}</td>
                <td class="font-mono tabular-nums">{{ $p['threshold'] !== null ? number_format($p['threshold'], 4) : '—' }}</td>
                <td>@if ($p['predicted_class'] !== null)<x-badge :tone="$p['predicted_class'] ? 'red' : 'teal'">{{ $p['predicted_class'] ? 'Above' : 'Below' }}</x-badge>@else <x-badge>{{ Display::label($p['status']) }}</x-badge> @endif</td>
                <td class="text-xs">{{ Display::label($p['signal_quality']) }}</td>
                <td class="text-xs tabular-nums">{{ $p['processing_duration_ms'] !== null ? number_format($p['processing_duration_ms'], 1).' ms' : '—' }}</td>
                <td><x-origin-badge :origin="$p['data_origin']" /></td>
            </tr>
        @endforeach
        </tbody>
    </table></div>
    @endif
</section>
@endsection
