@extends('layouts.app')
@use('App\Support\Display')

@section('title', Display::patientName($patient))
@section('heading', Display::patientName($patient))
@section('subheading', ($patient['display_code'] ?? '').' · '.Display::label($patient['monitoring_status'] ?? null).' · Sex: '.Display::label($patient['sex'] ?? null).' · Discharged '.($patient['discharge_date'] ?? 'date not recorded'))
@section('actions')
    <a href="{{ route('patients.edit', $patientId) }}" class="btn btn-secondary py-1.5 text-xs"><x-icon name="edit" class="h-4 w-4" /> Edit details</a>
@endsection

@section('content')
<x-backend-error :message="$error" />

@if (session('analysis'))
    <div class="mb-4 rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-900" role="status">
        <p class="font-medium">ECG analysis pipeline completed</p>
        <ol class="mt-1 list-decimal pl-5 text-teal-800">@foreach (session('analysis') as $s)<li>{{ $s }}</li>@endforeach</ol>
    </div>
@endif

@php
    $activeAlerts = collect($monitoring['active_alerts'] ?? [])->sortBy(fn ($a) => [in_array($a['priority'], ['high', 'critical'], true) ? 0 : 1, $a['status'] === 'open' ? 0 : 1])->values();
    $recentSymptoms = array_slice($symptoms, 0, 3);
    $triage = Display::triage($monitoring);
@endphp

<div id="patient-live" data-live-url="{{ route('live.patient', $patientId) }}" data-ecg-url="{{ route('live.ecg', '__ID__') }}" data-poll-seconds="{{ $pollSeconds }}">

    {{-- Four independent status indicators: API ≠ wearable ≠ signal ≠ freshness --}}
    <section aria-label="Monitoring status" class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div class="status-tile" aria-live="polite">
            <p class="text-xs font-medium text-slate-500">Dashboard ↔ backend API</p>
            <p class="mt-1 flex items-center gap-2 text-sm"><span data-live-dot class="h-2.5 w-2.5 shrink-0 rounded-full bg-slate-300" aria-hidden="true"></span><span data-live-state class="font-semibold text-slate-600">Connecting…</span></p>
            <p class="mt-0.5 text-xs text-slate-500">Last poll <span data-field="fetched_at">—</span></p>
        </div>
        <div class="status-tile">
            <p class="text-xs font-medium text-slate-500">Wearable connection</p>
            <p class="mt-1 text-sm"><span data-field="connectivity" class="font-semibold">—</span></p>
            <p class="mt-0.5 text-xs text-slate-500"><span data-field="device_id" class="font-mono">—</span> · battery <span data-field="battery_percent" data-unit="%">—</span></p>
        </div>
        <div class="status-tile">
            <p class="text-xs font-medium text-slate-500">Signal quality (latest reading)</p>
            <p class="mt-1 text-sm"><span data-field="signal_quality" class="font-semibold">—</span></p>
            <p class="mt-0.5 text-xs text-slate-500">Origin: <span data-field="data_origin">—</span></p>
        </div>
        <div class="status-tile">
            <p class="text-xs font-medium text-slate-500">Reading freshness</p>
            <p class="mt-1 text-sm"><span data-field="freshness" class="font-semibold">—</span></p>
            <p class="mt-0.5 text-xs text-slate-500"><span data-field="measured_at">—</span></p>
        </div>
    </section>

    {{-- What needs the clinician's attention --}}
    <section class="panel mt-4" aria-labelledby="attention-heading">
        <div class="panel-head">
            <div class="flex items-center gap-2"><h2 id="attention-heading" class="panel-title">Needs attention</h2><x-badge :tone="$triage['tone']">{{ $triage['label'] }}</x-badge></div>
            <a href="{{ route('alerts.index', ['status' => 'open']) }}" class="text-sm font-medium text-teal-700 hover:underline">Alert centre</a>
        </div>
        <div class="grid gap-0 lg:grid-cols-5">
            <div class="border-slate-100 lg:col-span-3 lg:border-r">
                <h3 class="px-5 pt-3 text-xs font-semibold tracking-wide text-slate-500 uppercase">Active monitoring alerts ({{ $activeAlerts->count() }})</h3>
                @forelse ($activeAlerts as $a)
                    <div class="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-3 last:border-0" data-active-alert="{{ $a['alert_id'] }}">
                        <div class="min-w-0 flex-1">
                            <p class="flex flex-wrap items-center gap-1.5 text-sm font-semibold text-navy-900">
                                <x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }}</x-badge>
                                <x-badge :tone="Display::alertStatusTone($a['status'])">{{ ucfirst($a['status']) }}</x-badge>
                                {{ $a['title'] }}
                            </p>
                            <p class="mt-1 text-sm text-slate-600">{{ $a['reason'] }}</p>
                            <p class="mt-0.5 text-xs text-slate-500">Raised {{ Display::time($a['created_at']) }}</p>
                        </div>
                        <div class="flex shrink-0 gap-2">
                            @if ($a['status'] === 'open')
                                <form method="POST" action="{{ route('alerts.acknowledge', $a['alert_id']) }}">@csrf
                                    <button class="btn btn-secondary py-1.5 text-xs"><x-icon name="check" class="h-3.5 w-3.5" /> Acknowledge</button>
                                </form>
                            @endif
                            <a href="{{ route('alerts.index', ['alert' => $a['alert_id']]) }}" class="btn btn-secondary py-1.5 text-xs">Resolve / audit</a>
                        </div>
                    </div>
                @empty
                    <p class="px-5 py-4 text-sm text-slate-500">No active alerts. The contextual policy has not raised an open or acknowledged alert for this patient; this is not evidence of clinical stability.</p>
                @endforelse
            </div>
            <div class="lg:col-span-2">
                <h3 class="px-5 pt-3 text-xs font-semibold tracking-wide text-slate-500 uppercase">Recent patient-reported symptoms</h3>
                @forelse ($recentSymptoms as $s)
                    @php $sev = Display::severity($s['severity'] ?? null); @endphp
                    <div class="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-3 last:border-0">
                        <div><p class="text-sm font-semibold text-navy-900">{{ Display::label($s['symptom_code']) }}</p>@if ($s['notes'])<p class="text-sm text-slate-600">“{{ $s['notes'] }}”</p>@endif<p class="text-xs text-slate-500">{{ Display::time($s['reported_at']) }}</p></div>
                        <x-badge :tone="$sev['tone']">{{ $sev['label'] }}</x-badge>
                    </div>
                @empty
                    <p class="px-5 py-4 text-sm text-slate-500">No symptoms reported from Heart Guard.</p>
                @endforelse
                @if (count($symptoms) > 3)<a href="#tab-reports" data-open-tab="tab-reports" class="block px-5 py-2 text-sm font-medium text-teal-700 hover:underline">All {{ count($symptoms) }} reports</a>@endif
            </div>
        </div>
    </section>

    {{-- Latest physiological readings --}}
    @php
        $cards = [
            ['heart_rate_bpm', 'Heart rate', 'heart', 'bpm', 'heart_rate'],
            ['spo2_percent', 'SpO₂', 'droplet', '%', 'spo2'],
            ['temperature_c', 'Skin temperature', 'thermo', '°C', 'skin_temperature'],
            ['activity_class', 'Activity', 'activity', '', 'activity'],
        ];
    @endphp
    <section aria-labelledby="vitals-heading" class="mt-6">
        <h2 id="vitals-heading" class="mb-2 text-sm font-semibold text-navy-900">Latest readings <span class="font-normal text-slate-500">· measured <span data-field="measured_at">—</span></span></h2>
        <div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
            @foreach ($cards as [$key, $label, $icon, $unit, $sensor])
                <div class="panel px-4 py-3.5" data-card="{{ $key }}">
                    <div class="flex items-center justify-between text-sm font-medium text-slate-600">{{ $label }} <x-icon :name="$icon" class="h-4 w-4 text-slate-500" /></div>
                    <p class="metric-value mt-1.5"><span data-field="{{ $key }}" data-unit="{{ $unit }}" class="text-slate-300">—</span></p>
                    <p class="mt-0.5 text-xs text-slate-500" data-sensor="{{ $sensor }}">Sensor status unknown</p>
                </div>
            @endforeach
        </div>
    </section>

    {{-- ECG --}}
    <section class="panel mt-6" aria-labelledby="ecg-heading">
        <div class="panel-head">
            <div>
                <h2 id="ecg-heading" class="panel-title">ECG waveform</h2>
                <p class="text-xs text-slate-500">Stored recording samples drawn exactly as received — no synthetic animation.</p>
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
                <canvas data-chart="ecg" aria-label="ECG waveform chart of the selected stored recording" role="img"></canvas>
                <div data-ecg-empty class="absolute inset-0 flex items-center justify-center text-sm text-slate-600">Loading ECG…</div>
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

    {{-- Experimental classification — concise first, research detail on demand --}}
    <section id="ai" class="panel mt-6" aria-labelledby="ai-heading">
        <div class="panel-head">
            <div>
                <h2 id="ai-heading" class="panel-title">Experimental AI classification · ECG</h2>
                <p class="text-xs text-slate-500">Frozen research model trained on PTB-XL MI-associated ECG patterns · not a diagnosis, risk probability or prediction of a future cardiac event</p>
            </div>
        </div>
        @if (! $modelResult)
            <x-empty icon="sparkles" title="No classification yet">Select a stored ECG recording above and run the frozen-model classification.</x-empty>
        @elseif ($modelResult['score'] === null)
            <x-empty icon="alert" title="Recording not classified">Status: {{ Display::label($modelResult['status'] ?? null) }}. The model did not produce a score for this recording (for example, insufficient ECG quality).</x-empty>
        @else
            @php
                $above = (int) ($modelResult['predicted_class'] ?? 0) === 1;
                $factors = collect($shap['payload']['top_features'] ?? [])->take(3);
            @endphp
            <div class="grid gap-5 p-5 lg:grid-cols-5">
                <div class="rounded-xl border p-4 lg:col-span-2 {{ $above ? 'border-red-200 bg-red-50' : 'border-slate-200 bg-slate-50' }}" data-testid="classification-result">
                    <p class="text-xs font-semibold tracking-wide uppercase {{ $above ? 'text-red-800' : 'text-slate-600' }}">Result for the latest classified recording</p>
                    <p class="mt-1 text-xl font-semibold {{ $above ? 'text-red-800' : 'text-navy-900' }}">{{ $above ? 'Above model threshold — review ECG' : 'Below model threshold' }}</p>
                    <p class="mt-2 text-sm leading-relaxed {{ $above ? 'text-red-900' : 'text-slate-700' }}">
                        {{ $above
                            ? 'The research model flagged an MI-associated ECG pattern in this recording. Please review the waveform; this flag is not a diagnosis.'
                            : 'The research model did not flag an MI-associated ECG pattern in this recording. This is not evidence of medical safety.' }}
                    </p>
                    <p class="mt-3 flex flex-wrap gap-1.5 text-xs">
                        <x-badge :tone="Display::qualityTone($prediction['signal_quality'] ?? null)">Signal: {{ Display::label($prediction['signal_quality'] ?? null) }}</x-badge>
                        <x-origin-badge :origin="$prediction['data_origin'] ?? null" />
                        <x-badge>{{ Display::time($prediction['created_at'] ?? null) }}</x-badge>
                    </p>
                </div>
                <div class="lg:col-span-3">
                    <h3 class="text-sm font-semibold text-navy-900">Factors influencing the model output</h3>
                    @if ($factors->isEmpty())
                        <p class="mt-2 text-sm text-slate-500">No SHAP explanation is stored for this classification.</p>
                    @else
                        <ol class="mt-2 space-y-2" data-testid="model-factors">
                            @foreach ($factors as $f)
                                @php $up = ($f['contribution'] ?? 0) >= 0; @endphp
                                <li class="flex items-start gap-3 rounded-lg border border-slate-200 px-3 py-2">
                                    <span class="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold {{ $up ? 'bg-red-100 text-red-800' : 'bg-teal-100 text-teal-800' }}" aria-hidden="true">{{ $up ? '↑' : '↓' }}</span>
                                    <div class="text-sm">
                                        <p class="font-medium text-navy-900">{{ Display::featureName($f) }} @if (is_numeric($f['value'] ?? null))<span class="font-normal text-slate-500">({{ number_format($f['value'], 3) }} {{ $f['unit'] ?? '' }})</span>@endif</p>
                                        <p class="text-slate-600">{{ $up ? 'Raised' : 'Lowered' }} the model output @if (! empty($f['lead']))· lead {{ trim(strtok($f['lead'], '(')) }} @endif</p>
                                    </div>
                                </li>
                            @endforeach
                        </ol>
                        <p class="mt-2 text-xs text-slate-500">Top SHAP attributions from the frozen model for this prediction. They describe model behaviour, not physiological causes.</p>
                    @endif
                </div>
            </div>

            <div class="space-y-2 border-t border-slate-100 p-5">
                <details class="disclosure">
                    <summary>Score, threshold and model details</summary>
                    @php $pct = max(0, min(100, ($modelResult['score'] ?? 0) * 100)); $thrPct = max(0, min(100, ($modelResult['threshold'] ?? 0) * 100)); @endphp
                    <div class="grid gap-5 border-t border-slate-100 p-4 lg:grid-cols-3">
                        <div>
                            <div class="relative mt-2 h-2.5 rounded-full bg-slate-200" aria-hidden="true">
                                <div class="h-2.5 rounded-full {{ $above ? 'bg-red-500' : 'bg-slate-500' }}" style="width: {{ $pct }}%"></div>
                                <div class="absolute -top-1 h-4.5 w-0.5 bg-navy-900" style="left: {{ $thrPct }}%"></div>
                            </div>
                            <p class="mt-1 text-xs text-slate-600">Bar: calibrated score · marker: frozen threshold</p>
                        </div>
                        <dl class="grid grid-cols-2 gap-x-4 gap-y-2.5 text-sm lg:col-span-2">
                            <div><dt class="text-xs text-slate-500">Frozen model</dt><dd class="font-mono text-xs">{{ $modelResult['model_id'] }}</dd></div>
                            <div><dt class="text-xs text-slate-500">Model version</dt><dd class="text-xs">{{ $prediction['model_version'] ?? 'Unavailable' }}</dd></div>
                            <div><dt class="text-xs text-slate-500">Calibrated classification score</dt><dd class="font-mono tabular-nums">{{ number_format($modelResult['score'], 4) }}</dd></div>
                            <div><dt class="text-xs text-slate-500">Classification threshold (frozen)</dt><dd class="font-mono tabular-nums">{{ number_format($modelResult['threshold'], 4) }}</dd></div>
                            <div><dt class="text-xs text-slate-500">Prediction time</dt><dd class="text-xs">{{ Display::time($prediction['created_at'] ?? null) }}</dd></div>
                            <div><dt class="text-xs text-slate-500">Processing duration</dt><dd class="text-xs">{{ isset($prediction['processing_duration_ms']) ? number_format($prediction['processing_duration_ms'], 1).' ms' : 'Unavailable' }}</dd></div>
                        </dl>
                    </div>
                </details>

                <details id="xai" class="disclosure">
                    <summary>SHAP explanation — all contributions</summary>
                    <div class="border-t border-slate-100 p-4">
                        @if ($shap)
                            @include('patients._explanation', ['explanation' => $shap])
                        @else
                            <x-empty icon="sparkles" title="No SHAP explanation for the latest classification">Run classification + SHAP on a stored ECG recording.</x-empty>
                        @endif
                    </div>
                </details>

                <details id="lime" class="disclosure" @if ($lime) open @endif>
                    <summary>LIME comparison (local surrogate)</summary>
                    <div class="border-t border-slate-100 p-4">
                        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
                            <p class="text-sm text-slate-600">LIME is generated on request for the latest prediction. It is an approximation with limited fidelity and may disagree with SHAP.</p>
                            <form method="POST" action="{{ route('predictions.lime', $modelResult['prediction_id']) }}">
                                @csrf <input type="hidden" name="patient_id" value="{{ $patientId }}">
                                <button class="btn btn-secondary py-1.5 text-xs" data-busy-label="Generating LIME…">{{ $lime ? 'Regenerate LIME' : 'Generate LIME comparison' }}</button>
                            </form>
                        </div>
                        @if ($lime)
                            @include('patients._explanation', ['explanation' => $lime])
                        @endif
                    </div>
                </details>

                <details class="disclosure">
                    <summary>Research limitations</summary>
                    <div class="border-t border-slate-100 p-4 text-sm leading-relaxed text-slate-700">
                        <p>{{ $modelResult['label_note'] ?? 'Experimental classification of PTB-XL MI-associated ECG patterns.' }}</p>
                        <p class="mt-2">The score is not a probability of a future cardiac event and has not been clinically validated for post-discharge ACS deterioration. SHAP attributes the uncalibrated model output; the result above uses the separately calibrated score compared with the frozen threshold.</p>
                    </div>
                </details>
            </div>
        @endif
    </section>

    {{-- Physiological history --}}
    <section class="panel mt-6" aria-labelledby="history-heading">
        <div class="panel-head">
            <h2 id="history-heading" class="panel-title">Physiological history</h2>
            <p class="text-xs text-slate-500">Most recent <span data-field="history_count">0</span> stored readings · gaps are unavailable measurements</p>
        </div>
        <div class="grid gap-4 p-5 lg:grid-cols-3">
            <div><p class="mb-1 text-sm font-medium text-slate-600">Heart rate (bpm)</p><div class="h-44"><canvas data-chart="history" data-series="heart_rate_bpm" data-color="#dc2626" role="img" aria-label="Heart rate history chart"></canvas></div></div>
            <div><p class="mb-1 text-sm font-medium text-slate-600">SpO₂ (%)</p><div class="h-44"><canvas data-chart="history" data-series="spo2_percent" data-color="#0d9488" role="img" aria-label="SpO2 history chart"></canvas></div></div>
            <div><p class="mb-1 text-sm font-medium text-slate-600">Skin temperature (°C)</p><div class="h-44"><canvas data-chart="history" data-series="temperature_c" data-color="#d97706" role="img" aria-label="Skin temperature history chart"></canvas></div></div>
        </div>
    </section>
</div>

{{-- Records: tabs keep the page short --}}
<section class="panel mt-6" aria-labelledby="records-heading">
    <div class="panel-head"><h2 id="records-heading" class="panel-title">Patient records</h2></div>
    <div class="tab-list" role="tablist" aria-label="Patient records" data-tabs>
        <a href="#panel-alerts" id="tab-alerts" role="tab" aria-controls="panel-alerts" aria-selected="true" class="tab">Alert history ({{ count($alerts) }})</a>
        <a href="#panel-reports" id="tab-reports" role="tab" aria-controls="panel-reports" aria-selected="false" class="tab">Symptoms &amp; weight</a>
        <a href="#panel-device" id="tab-device" role="tab" aria-controls="panel-device" aria-selected="false" class="tab">Wearable &amp; profile</a>
        <a href="#panel-classifications" id="tab-classifications" role="tab" aria-controls="panel-classifications" aria-selected="false" class="tab">Classification history ({{ count($predictions) }})</a>
    </div>

    <div id="panel-alerts" role="tabpanel" aria-labelledby="tab-alerts" tabindex="0">
        @forelse ($alerts as $a)
            <div class="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-3 last:border-0">
                <div class="min-w-0 flex-1">
                    <p class="text-sm font-medium text-navy-900">{{ $a['title'] }}</p>
                    <p class="text-sm text-slate-600">{{ $a['reason'] }}</p>
                    <p class="mt-0.5 text-xs text-slate-500">{{ Display::time($a['created_at']) }} · {{ $a['details']['reason_code'] ?? $a['category'] }}</p>
                </div>
                <div class="flex items-center gap-1.5">
                    <x-badge :tone="Display::priorityTone($a['priority'])">{{ ucfirst($a['priority']) }}</x-badge>
                    <x-badge :tone="Display::alertStatusTone($a['status'])">{{ ucfirst($a['status']) }}</x-badge>
                    <a href="{{ route('alerts.index', ['alert' => $a['id']]) }}" class="ml-1 text-sm font-medium text-teal-700 hover:underline">Audit trail</a>
                </div>
            </div>
        @empty
            <x-empty icon="check-circle" title="No alerts recorded for this patient" />
        @endforelse
    </div>

    <div id="panel-reports" role="tabpanel" aria-labelledby="tab-reports" tabindex="0" class="grid gap-0 xl:grid-cols-2">
        <div class="xl:border-r xl:border-slate-100">
            <h3 class="px-5 pt-4 text-sm font-semibold text-navy-900">Patient-reported symptoms <span class="font-normal text-slate-500">· from Heart Guard</span></h3>
            @forelse ($symptoms as $s)
                <div class="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-2.5 last:border-0">
                    <div><p class="text-sm font-medium text-navy-900">{{ Display::label($s['symptom_code']) }}</p>@if ($s['notes'])<p class="text-sm text-slate-600">{{ $s['notes'] }}</p>@endif</div>
                    <div class="text-right">@php $sev = Display::severity($s['severity'] ?? null); @endphp<x-badge :tone="$sev['tone']">{{ $sev['label'] }}</x-badge><p class="mt-0.5 text-xs text-slate-500">{{ Display::time($s['reported_at']) }}</p></div>
                </div>
            @empty
                <x-empty icon="clipboard" title="No symptom reports" />
            @endforelse
        </div>
        <div>
            <h3 class="px-5 pt-4 text-sm font-semibold text-navy-900">Weight history</h3>
            @if (empty($weights))
                <x-empty icon="scale" title="No weight measurements" />
            @else
                <div class="p-5">
                    <div class="h-40"><canvas data-chart="series" data-label="Weight (kg)" data-color="#1b3761" role="img" aria-label="Weight history chart" data-points='@json(collect($weights)->reverse()->values()->map(fn ($w) => ['t' => $w['measured_at'], 'v' => $w['weight_kg']]))'></canvas></div>
                    <table class="table-base mt-3"><thead><tr><th>Measured</th><th>Weight</th><th>Notes</th></tr></thead><tbody class="divide-y divide-slate-100">
                        @foreach (array_slice($weights, 0, 6) as $w)<tr><td class="text-xs">{{ Display::time($w['measured_at']) }}</td><td class="tabular-nums">{{ number_format($w['weight_kg'], 1) }} kg</td><td class="text-xs text-slate-500">{{ $w['notes'] ?? '' }}</td></tr>@endforeach
                    </tbody></table>
                </div>
            @endif
        </div>
    </div>

    <div id="panel-device" role="tabpanel" aria-labelledby="tab-device" tabindex="0" class="p-5">
        @php $assigned = collect($devices)->firstWhere('assigned_patient_id', $patientId); @endphp
        <div class="grid gap-6 lg:grid-cols-2">
            <div>
                <p class="text-sm text-slate-600">Assigned wearable:
                    @if ($assigned)<span class="font-mono text-navy-900">{{ $assigned['device_id'] }}</span> <x-badge :tone="$assigned['is_simulated'] ? 'violet' : 'teal'">{{ $assigned['is_simulated'] ? 'Simulated device' : 'Physical prototype' }}</x-badge>
                    @else <span class="text-slate-500">none</span> @endif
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
            </div>
            <div>
                <dl class="grid grid-cols-2 gap-2 text-sm">
                    <dt class="text-slate-500">Contact phone</dt><dd>{{ $patient['contact_phone'] ?? 'Not recorded' }}</dd>
                    <dt class="text-slate-500">Discharge date</dt><dd>{{ $patient['discharge_date'] ?? 'Not recorded' }}</dd>
                    <dt class="text-slate-500">Record source</dt><dd>{{ Display::label($patient['data_source'] ?? null) }}</dd>
                </dl>
                @if (! empty($patient['clinical_notes']))<p class="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">{{ $patient['clinical_notes'] }}</p>@endif
            </div>
        </div>
    </div>

    <div id="panel-classifications" role="tabpanel" aria-labelledby="tab-classifications" tabindex="0">
        @if (empty($predictions))
            <x-empty icon="sparkles" title="No classifications recorded" />
        @else
        <div class="overflow-x-auto"><table class="table-base">
            <thead><tr><th>Time</th><th>Result</th><th>Score</th><th>Threshold</th><th>Signal</th><th>Duration</th><th>Origin</th><th>Model</th></tr></thead>
            <tbody class="divide-y divide-slate-100">
            @foreach ($predictions as $p)
                <tr>
                    <td class="text-xs">{{ Display::time($p['created_at']) }}</td>
                    <td>@if ($p['predicted_class'] !== null)<x-badge :tone="$p['predicted_class'] ? 'red' : 'slate'">{{ $p['predicted_class'] ? 'Above threshold' : 'Below threshold' }}</x-badge>@else <x-badge>{{ Display::label($p['status']) }}</x-badge> @endif</td>
                    <td class="font-mono tabular-nums">{{ $p['score'] !== null ? number_format($p['score'], 4) : '—' }}</td>
                    <td class="font-mono tabular-nums">{{ $p['threshold'] !== null ? number_format($p['threshold'], 4) : '—' }}</td>
                    <td class="text-xs">{{ Display::label($p['signal_quality']) }}</td>
                    <td class="text-xs tabular-nums">{{ $p['processing_duration_ms'] !== null ? number_format($p['processing_duration_ms'], 1).' ms' : '—' }}</td>
                    <td><x-origin-badge :origin="$p['data_origin']" /></td>
                    <td class="font-mono text-xs">{{ $p['model_id'] }}</td>
                </tr>
            @endforeach
            </tbody>
        </table></div>
        @endif
    </div>
</section>
@endsection
