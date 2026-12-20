@use('App\Support\Display')
{{-- Renders a genuine stored SHAP or LIME explanation payload. --}}
@php
    $payload = $explanation['payload'] ?? [];
    $features = $payload['top_features'] ?? [];
    $isLime = strtoupper($explanation['method'] ?? '') === 'LIME';
    $chartPoints = collect($features)->map(fn ($f) => [
        'label' => ($f['description'] ?? $f['feature_name']).(! empty($f['lead']) ? ' ['.trim(strtok($f['lead'], '(')).']' : ''),
        'value' => $f['contribution'],
    ])->values();
@endphp
<div class="grid gap-5 lg:grid-cols-5">
    <div class="lg:col-span-3">
        <div class="mb-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <x-badge :tone="($explanation['status'] ?? '') === 'completed' ? 'teal' : 'amber'">{{ Display::label($explanation['status'] ?? null) }}</x-badge>
            <span>Output space: <span class="font-mono">{{ $explanation['output_space'] ?? 'n/a' }}</span></span>
            @if (isset($payload['explanation_duration_ms']))<span>· {{ number_format($payload['explanation_duration_ms'], 1) }} ms</span>@endif
            @if ($explanation['cache_hit'] ?? false)<span>· cached</span>@endif
        </div>
        @if ($chartPoints->isEmpty())
            <x-empty icon="sparkles" title="No feature contributions stored">{{ $explanation['failure_reason'] ?? 'The explanation did not complete.' }}</x-empty>
        @else
            <div class="h-80"><canvas data-chart="contributions" data-points='@json($chartPoints)' aria-label="{{ $isLime ? 'LIME' : 'SHAP' }} feature contribution chart" role="img"></canvas></div>
            <p class="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-500">
                <span class="inline-flex items-center gap-1"><span class="h-2.5 w-2.5 rounded-sm bg-red-500"></span> Pushes towards the MI-associated pattern class</span>
                <span class="inline-flex items-center gap-1"><span class="h-2.5 w-2.5 rounded-sm bg-teal-600"></span> Pushes away from it</span>
            </p>
        @endif
    </div>
    <div class="space-y-3 lg:col-span-2">
        @if (! empty($payload['clinician_summary']))
            <div class="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm leading-relaxed text-slate-700">
                <p class="mb-1 text-xs font-semibold text-navy-900 uppercase">Clinician summary</p>
                {{ $payload['clinician_summary'] }}
            </div>
        @endif
        <dl class="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
            @isset($payload['base_value'])<dt class="text-slate-500">Base value</dt><dd class="font-mono tabular-nums">{{ number_format($payload['base_value'], 4) }}</dd>@endisset
            @isset($payload['prediction_score_uncalibrated'])<dt class="text-slate-500">Uncalibrated model output</dt><dd class="font-mono tabular-nums">{{ number_format($payload['prediction_score_uncalibrated'], 4) }}</dd>@endisset
            @isset($payload['prediction_score_calibrated'])<dt class="text-slate-500">Calibrated classification score</dt><dd class="font-mono tabular-nums">{{ number_format($payload['prediction_score_calibrated'], 4) }}</dd>@endisset
            @isset($payload['classification_threshold'])<dt class="text-slate-500">Classification threshold</dt><dd class="font-mono tabular-nums">{{ number_format($payload['classification_threshold'], 4) }}</dd>@endisset
            @if ($isLime && isset(($explanation['fidelity'] ?? [])['local_fidelity_abs_error']))
                <dt class="text-slate-500">LIME local fidelity error</dt><dd class="font-mono tabular-nums">{{ number_format($explanation['fidelity']['local_fidelity_abs_error'], 4) }}</dd>
            @endif
        </dl>
        <p class="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
            @if ($isLime)
                LIME fits a local surrogate around this input; it is an approximation whose fidelity is limited (see the reported fidelity error) and may disagree with SHAP.
            @else
                SHAP values attribute the <strong>uncalibrated</strong> model output (they sum from the base value to the uncalibrated output). The classification result uses the separately <strong>calibrated</strong> score compared with the frozen threshold.
            @endif
        </p>
    </div>
</div>
@if (! empty($features))
<div class="mt-4 overflow-x-auto rounded-lg border border-slate-200">
    <table class="table-base">
        <thead><tr><th>#</th><th>Feature</th><th>Lead</th><th>Value</th><th>Contribution</th><th>Direction</th></tr></thead>
        <tbody class="divide-y divide-slate-100">
        @foreach ($features as $f)
            <tr>
                <td class="text-xs text-slate-500">{{ $f['rank'] ?? $loop->iteration }}</td>
                <td><p class="font-medium text-navy-900">{{ $f['description'] ?? $f['feature_name'] }}</p><p class="font-mono text-[11px] text-slate-500">{{ $f['feature_name'] }}</p></td>
                <td class="text-xs" title="{{ $f['lead'] ?? '' }}">{{ ! empty($f['lead']) ? trim(strtok($f['lead'], '(')) : '—' }}</td>
                <td class="font-mono text-xs tabular-nums">
                    @if (is_numeric($f['value'] ?? null))
                        {{ number_format($f['value'], 3) }} {{ $f['unit'] ?? '' }}
                    @elseif (! empty($f['feature_condition']))
                        <span title="LIME discretised feature condition (raw value not reported by LIME)">{{ $f['feature_condition'] }}</span>
                    @else
                        {{ Display::UNAVAILABLE }}
                    @endif
                </td>
                <td class="font-mono text-xs tabular-nums {{ ($f['contribution'] ?? 0) >= 0 ? 'text-red-600' : 'text-teal-700' }}">{{ sprintf('%+.4f', $f['contribution'] ?? 0) }}</td>
                <td class="text-xs">{{ Display::label($f['direction'] ?? null) }}</td>
            </tr>
        @endforeach
        </tbody>
    </table>
</div>
@endif
@if (! empty($payload['limitations']))
    <details class="mt-3 text-xs text-slate-600">
        <summary class="cursor-pointer font-medium text-slate-700">Documented limitations ({{ count($payload['limitations']) }})</summary>
        <ul class="mt-2 list-disc space-y-1 pl-5">@foreach ($payload['limitations'] as $l)<li>{{ $l }}</li>@endforeach</ul>
    </details>
@endif
