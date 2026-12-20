@extends('layouts.app')

@section('title', 'Research results')
@section('heading', 'Research results (Phase 4 & 5)')
@section('subheading', 'Read-only view of generated, frozen experiment outputs · '.($experimentId ?? 'no experiment found'))

@section('content')
@if (! $available)
    <x-empty icon="flask" title="Research metrics not found">Expected generated files under <code>results/metrics/phase4</code>. They are not committed to Git and must be regenerated locally.</x-empty>
@else
@php
    $fmt = fn ($v) => is_numeric($v) ? number_format((float) $v, 3) : '—';
    $groups = collect($models)->groupBy('pathway');
@endphp
<div class="mb-4 rounded-lg border border-slate-200 bg-white p-4 text-xs leading-relaxed text-slate-600">
    Held-out test fold (fold 10) metrics loaded from <span class="font-mono">results/metrics/phase4/model_comparison.json</span>. Task: PTB-XL MI-associated ECG pattern classification, a research proxy — not post-discharge ACS deterioration prediction.
    @if ($selectionRule)<details class="mt-2"><summary class="cursor-pointer font-medium text-slate-700">Pre-registered model selection rule</summary><p class="mt-1">{{ $selectionRule }}</p></details>@endif
</div>

<div class="tab-list mb-4 rounded-t-lg bg-white" role="tablist" aria-label="Research results sections" data-tabs data-tabs-hash>
    <a href="#performance" id="tab-performance" role="tab" aria-controls="performance" aria-selected="true" class="tab">Model performance</a>
    <a href="#explainability" id="tab-explainability" role="tab" aria-controls="explainability" aria-selected="false" class="tab">Explainability evaluation</a>
    <a href="#figures" id="tab-figures" role="tab" aria-controls="figures" aria-selected="false" class="tab">Figures ({{ collect($figures)->flatten()->count() }})</a>
</div>
<div id="performance" role="tabpanel" aria-labelledby="tab-performance" tabindex="-1">
@foreach ($groups as $pathway => $rows)
<section class="panel mb-6 overflow-hidden">
    <div class="panel-head"><h2 class="panel-title">{{ $pathway === 'A_multilead' ? 'Pathway A · 12-lead clinical features' : 'Pathway B · single-lead wearable features' }}</h2><span class="font-mono text-xs text-slate-500">{{ $pathway }}</span></div>
    <div class="overflow-x-auto"><table class="table-base">
        <thead><tr><th>Model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>Specificity</th><th>F1</th><th>ROC-AUC</th><th>Avg. precision</th><th>PR-AUC (file)</th><th>Threshold</th><th>TP/FP/TN/FN</th></tr></thead>
        <tbody class="divide-y divide-slate-100">
        @foreach ($rows as $m)
            @php $isSel = in_array($m['model_id'], $selected, true); @endphp
            <tr @class(['bg-teal-50/60' => $isSel])>
                <td><span class="font-medium text-navy-900">{{ ucfirst(str_replace('_', ' ', $m['model_family'])) }}</span>@if ($isSel) <x-badge tone="teal">Selected</x-badge>@endif</td>
                <td class="tabular-nums">{{ $fmt($m['accuracy']) }}</td><td class="tabular-nums">{{ $fmt($m['precision']) }}</td>
                <td class="tabular-nums">{{ $fmt($m['recall']) }}</td><td class="tabular-nums">{{ $fmt($m['specificity']) }}</td>
                <td class="tabular-nums">{{ $fmt($m['f1']) }}</td><td class="tabular-nums font-semibold">{{ $fmt($m['roc_auc']) }}</td>
                <td class="tabular-nums">{{ $fmt($m['average_precision'] ?? null) }}</td><td class="tabular-nums">{{ $fmt($m['pr_auc'] ?? null) }}</td>
                <td class="font-mono text-xs tabular-nums">{{ is_numeric($m['threshold']) ? number_format($m['threshold'], 4) : '—' }}</td>
                <td class="font-mono text-xs">{{ $m['tp'] }}/{{ $m['fp'] }}/{{ $m['tn'] }}/{{ $m['fn'] }}</td>
            </tr>
        @endforeach
        </tbody>
    </table></div>
</section>
@endforeach
</div>
<div id="explainability" role="tabpanel" aria-labelledby="tab-explainability" tabindex="-1">

@if (! empty($benchmark['models']))
<section class="panel mb-6 overflow-hidden">
    <div class="panel-head"><h2 class="panel-title">Explanation latency (Phase 5)</h2><span class="text-xs text-slate-500">results/metrics/phase5/explanation_benchmark.json</span></div>
    <div class="overflow-x-auto"><table class="table-base">
        <thead><tr><th>Model</th><th>Role</th><th>SHAP single (median ms)</th><th>SHAP p95 (ms)</th><th>LIME single (median ms)</th><th>LIME p95 (ms)</th><th>LIME samples</th></tr></thead>
        <tbody class="divide-y divide-slate-100">
        @foreach ($benchmark['models'] as $id => $b)
            <tr><td class="font-mono text-xs">{{ $id }}</td><td>{{ ucfirst($b['model_role'] ?? '') }}</td>
                <td class="tabular-nums">{{ $fmt($b['shap_single_ms_median'] ?? null) }}</td><td class="tabular-nums">{{ $fmt($b['shap_single_ms_p95'] ?? null) }}</td>
                <td class="tabular-nums">{{ $fmt($b['lime_single_ms_median'] ?? null) }}</td><td class="tabular-nums">{{ $fmt($b['lime_single_ms_p95'] ?? null) }}</td>
                <td class="tabular-nums">{{ $b['lime_num_samples'] ?? '—' }}</td></tr>
        @endforeach
        </tbody>
    </table></div>
    @php $note = collect($benchmark['models'])->pluck('notes')->filter()->first(); @endphp
    @if ($note)<p class="px-5 py-3 text-xs text-slate-500">{{ $note }}</p>@endif
</section>
@endif

@if (! empty($fidelity))
@php
    $fidSummary = collect($fidelity)->groupBy(fn ($r) => $r['model_id'].'|'.$r['method'])->map(fn ($g) => ['n' => $g->count(), 'mean' => $g->avg(fn ($r) => (float) $r['abs_error']), 'max' => $g->max(fn ($r) => (float) $r['abs_error'])]);
    $agrSummary = collect($agreement)->groupBy(fn ($r) => $r['model_id'].'|top'.$r['top_k'])->map(fn ($g) => ['n' => $g->count(), 'jaccard' => $g->avg(fn ($r) => (float) $r['jaccard'])]);
@endphp
<div class="mb-6 grid gap-6 xl:grid-cols-2">
    <section class="panel overflow-hidden">
        <div class="panel-head"><h2 class="panel-title">Explanation fidelity (|reconstructed − model score|)</h2></div>
        <table class="table-base"><thead><tr><th>Model · method</th><th>Cases</th><th>Mean abs. error</th><th>Max abs. error</th></tr></thead><tbody class="divide-y divide-slate-100">
            @foreach ($fidSummary as $k => $s)<tr><td class="font-mono text-xs">{{ str_replace('|', ' · ', $k) }}</td><td>{{ $s['n'] }}</td><td class="tabular-nums">{{ sprintf('%.2e', $s['mean']) }}</td><td class="tabular-nums">{{ sprintf('%.2e', $s['max']) }}</td></tr>@endforeach
        </tbody></table>
        <p class="px-5 py-3 text-xs text-slate-500">Aggregated here from results/metrics/phase5/explanation_fidelity.csv (computed in Phase 5, in uncalibrated probability space).</p>
    </section>
    <section class="panel overflow-hidden">
        <div class="panel-head"><h2 class="panel-title">SHAP–LIME agreement (mean Jaccard of top-k features)</h2></div>
        <table class="table-base"><thead><tr><th>Model · k</th><th>Cases</th><th>Mean Jaccard</th></tr></thead><tbody class="divide-y divide-slate-100">
            @foreach ($agrSummary as $k => $s)<tr><td class="font-mono text-xs">{{ str_replace('|', ' · ', $k) }}</td><td>{{ $s['n'] }}</td><td class="tabular-nums">{{ number_format($s['jaccard'], 3) }}</td></tr>@endforeach
        </tbody></table>
        <p class="px-5 py-3 text-xs text-slate-500">Low agreement indicates SHAP and LIME highlight different features; LIME is a local surrogate approximation.</p>
    </section>
</div>
@endif
@if (empty($benchmark['models']) && empty($fidelity))<x-empty icon="sparkles" title="No explainability evaluation files found" />@endif
</div>
<div id="figures" role="tabpanel" aria-labelledby="tab-figures" tabindex="-1">

@foreach ($figures as $phase => $files)
<section class="panel mb-6">
    <div class="panel-head"><h2 class="panel-title">{{ strtoupper($phase) }} figures</h2><span class="text-xs text-slate-500">results/figures/{{ $phase }}</span></div>
    <div class="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-3">
        @foreach ($files as $f)
            <figure class="overflow-hidden rounded-lg border border-slate-200">
                <a href="{{ route('research.figure', [$phase, $f]) }}" target="_blank" rel="noopener"><img loading="lazy" src="{{ route('research.figure', [$phase, $f]) }}" alt="{{ str_replace(['_', '.png'], [' ', ''], $f) }}" class="h-48 w-full bg-white object-contain"></a>
                <figcaption class="border-t border-slate-100 px-3 py-1.5 font-mono text-xs text-slate-500">{{ $f }}</figcaption>
            </figure>
        @endforeach
    </div>
</section>
@endforeach
</div>
@endif
@endsection
