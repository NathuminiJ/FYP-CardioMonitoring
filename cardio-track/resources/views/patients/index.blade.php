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
            <x-icon name="search" class="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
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
    <button class="btn btn-secondary">Apply</button>
    @if ($filters)<a href="{{ route('patients.index') }}" class="text-sm text-slate-500 hover:underline">Clear</a>@endif
</form>

<div class="panel overflow-hidden">
    @if (empty($patients))
        <x-empty icon="users" title="No patients match">Adjust the search or register a new patient.</x-empty>
    @else
    <div class="overflow-x-auto">
        <table class="table-base">
            <thead><tr><th>Patient</th><th>Code</th><th>Sex</th><th>Status</th><th>Assigned device</th><th>Data source</th><th></th></tr></thead>
            <tbody class="divide-y divide-slate-100">
            @foreach ($patients as $p)
                @php $dev = ($devicesByPatient[$p['patient_id']] ?? collect())->first(); @endphp
                <tr class="hover:bg-slate-50/70">
                    <td><a href="{{ route('patients.show', $p['patient_id']) }}" class="font-medium text-navy-900 hover:text-teal-700">{{ Display::patientName($p) }}</a></td>
                    <td class="font-mono text-xs">{{ $p['display_code'] }}</td>
                    <td>{{ Display::label($p['sex']) }}</td>
                    <td><x-badge :tone="$p['monitoring_status'] === 'active' ? 'teal' : 'slate'">{{ Display::label($p['monitoring_status']) }}</x-badge></td>
                    <td>
                        @if ($dev)
                            <span class="font-mono text-xs">{{ $dev['device_id'] }}</span>
                            @php $c = Display::connectivity($dev); @endphp<x-badge :tone="$c['tone']" class="ml-1">{{ $c['label'] }}</x-badge>
                        @else <span class="text-xs text-slate-400">Unassigned</span> @endif
                    </td>
                    <td class="text-xs text-slate-500">{{ Display::label($p['data_source']) }}</td>
                    <td class="text-right"><a href="{{ route('patients.show', $p['patient_id']) }}" class="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">Monitor <x-icon name="arrow-right" class="h-3.5 w-3.5" /></a></td>
                </tr>
            @endforeach
            </tbody>
        </table>
    </div>
    @endif
</div>
@endsection
