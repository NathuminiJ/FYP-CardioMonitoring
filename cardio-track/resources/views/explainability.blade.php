@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'AI & explanations')
@section('heading', 'Experimental AI classification & explanations')
@section('subheading', 'Latest frozen-model result per patient · open a patient to view SHAP / LIME contributions')

@section('content')
<div class="mb-4 rounded-lg border border-slate-200 bg-white p-4 text-sm leading-relaxed text-slate-600">
    <p class="font-semibold text-navy-900">How to read these results</p>
    The wearable pathway uses the frozen <span class="font-mono text-xs">B_single_lead__random_forest__v1</span> model trained on PTB-XL to classify MI-associated ECG patterns. The <strong>calibrated classification score</strong> is compared with the frozen threshold selected on validation data. SHAP attributes the <strong>uncalibrated</strong> model output to input features. Neither is a probability of a future heart attack, and below-threshold results are not proof of medical safety.
</div>
<div class="panel overflow-hidden">
    @if ($rows->isEmpty())
        <x-empty icon="sparkles" title="No patients available" />
    @else
    <div class="overflow-x-auto"><table class="table-base">
        <thead><tr><th>Patient</th><th>Model</th><th>Calibrated score</th><th>Threshold</th><th>Result</th><th>Status</th><th>SHAP</th><th></th></tr></thead>
        <tbody class="divide-y divide-slate-100">
        @foreach ($rows as $row)
            @php $m = $row['model']; @endphp
            <tr>
                <td><p class="font-medium text-navy-900">{{ Display::patientName($row['patient']) }}</p><p class="text-xs text-slate-500">{{ $row['patient']['display_code'] }}</p></td>
                @if ($m)
                    <td class="font-mono text-[11px]">{{ $m['model_id'] }}</td>
                    <td class="font-mono tabular-nums">{{ $m['score'] !== null ? number_format($m['score'], 4) : '—' }}</td>
                    <td class="font-mono tabular-nums">{{ $m['threshold'] !== null ? number_format($m['threshold'], 4) : '—' }}</td>
                    <td>@if ($m['predicted_class'] !== null)<x-badge :tone="$m['predicted_class'] ? 'red' : 'teal'">{{ $m['predicted_class'] ? 'Above threshold' : 'Below threshold' }}</x-badge>@endif</td>
                    <td class="text-xs">{{ Display::label($m['status']) }}</td>
                    <td>@if ($m['shap_explanation_id'])<x-badge tone="teal">Available</x-badge>@else <x-badge>None</x-badge> @endif</td>
                @else
                    <td colspan="6" class="text-xs text-slate-400">No classification recorded for this patient.</td>
                @endif
                <td class="text-right"><a class="text-xs font-medium text-teal-700 hover:underline" href="{{ route('patients.show', $row['patient']['patient_id']) }}#ai">Open</a></td>
            </tr>
        @endforeach
        </tbody>
    </table></div>
    @endif
</div>
@endsection
