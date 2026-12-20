@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'Patients')
@section('heading', 'Patients')
@section('subheading', 'Post-discharge ACS research participants (fictional demonstration records)')
@section('actions')
    <a href="{{ route('patients.create') }}" class="btn btn-primary py-1.5 text-xs"><x-icon name="plus" class="h-4 w-4" /> Register patient</a>
@endsection

@section('content')
<x-backend-error :message="$error" />
<form method="GET" action="{{ route('patients.index') }}" class="panel mb-4 flex flex-wrap items-end gap-3 px-4 py-3" role="search">
    <div class="min-w-56 flex-1">
        <label for="search" class="label">Search</label>
        <div class="relative">
            <x-icon name="search" class="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
            <input id="search" name="search" value="{{ $filters['search'] ?? '' }}" placeholder="Name or patient code" class="input pl-9">
        </div>
    </div>
    <div>
        <label for="status" class="label">Monitoring status</label>
        <select id="status" name="status" class="input">
            <option value="">All</option>
            @foreach (['active' => 'Active', 'discharged_from_monitoring' => 'Discharged from monitoring', 'withdrawn' => 'Withdrawn'] as $v => $l)
                <option value="{{ $v }}" @selected(($filters['status'] ?? '') === $v)>{{ $l }}</option>
            @endforeach
        </select>
    </div>
    <div>
        <label for="review" class="label">Review status</label>
        <select id="review" name="review" class="input">
            <option value="">All patients</option>
            <option value="needs_review" @selected(($review ?? '') === 'needs_review')>Needs review (alerts or monitoring issues)</option>
        </select>
    </div>
    <button class="btn btn-secondary">Apply</button>
    @if ($filters || ($review ?? ''))<a href="{{ route('patients.index') }}" class="text-sm text-slate-500 hover:underline">Clear</a>@endif
</form>

<div class="panel overflow-hidden">
    @if (empty($patients))
        <x-empty icon="users" title="No patients match">Adjust the search or register a new patient.</x-empty>
    @else
    <div class="overflow-x-auto">
        <table class="table-base">
            <thead><tr><th>Patient</th><th>Review status</th><th>Last reading</th><th>Assigned wearable</th><th>Enrolment</th><th></th></tr></thead>
            <tbody class="divide-y divide-slate-100">
            @foreach ($patients as $p)
                @php $dev = ($devicesByPatient[$p['patient_id']] ?? collect())->first(); @endphp
                <tr class="hover:bg-slate-50/70">
                    @php $t = $p['_triage']; $fr = Display::freshness($p['_monitoring']['latest_reading']['measured_at'] ?? null); @endphp
                    <td>
                        <a href="{{ route('patients.show', $p['patient_id']) }}" class="font-medium text-navy-900 hover:text-teal-700">{{ Display::patientName($p) }}</a>
                        <p class="font-mono text-xs text-slate-500">{{ $p['display_code'] }} · {{ Display::label($p['sex']) }}</p>
                    </td>
                    <td data-priority-rank="{{ $t['rank'] }}">
                        <x-badge :tone="$t['tone']">{{ $t['label'] }}</x-badge>
                        @if ($t['reasons'])<p class="mt-0.5 max-w-64 text-xs text-slate-600">{{ $t['reasons'][0] }}@if (count($t['reasons']) > 1) (+{{ count($t['reasons']) - 1 }} more)@endif</p>@endif
                    </td>
                    <td><x-badge :tone="$fr['tone']">{{ $fr['label'] }}</x-badge></td>
                    <td>
                        @if ($dev)
                            <span class="font-mono text-xs">{{ $dev['device_id'] }}</span>
                            @php $c = Display::connectivity($dev); @endphp<x-badge :tone="$c['tone']" class="ml-1">{{ $c['label'] }}</x-badge>
                        @else <span class="text-xs text-slate-500">Unassigned</span> @endif
                    </td>
                    <td><x-badge :tone="$p['monitoring_status'] === 'active' ? 'teal' : 'slate'">{{ Display::label($p['monitoring_status']) }}</x-badge><p class="mt-0.5 text-xs text-slate-500">{{ Display::label($p['data_source']) }}</p></td>
                    <td class="text-right"><a aria-label="Review {{ Display::patientName($p) }}" href="{{ route('patients.show', $p['patient_id']) }}" class="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">Review <x-icon name="arrow-right" class="h-3.5 w-3.5" /></a></td>
                </tr>
            @endforeach
            </tbody>
        </table>
    </div>
    @endif
</div>
@endsection
