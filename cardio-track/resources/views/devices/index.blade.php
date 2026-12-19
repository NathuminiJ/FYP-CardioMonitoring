@extends('layouts.app')
@use('App\Support\Display')

@section('title', 'Devices')
@section('heading', 'Wearable devices')
@section('subheading', 'Connectivity, battery and sensor availability reported via MQTT')

@section('content')
<x-backend-error :message="$error" />
<div class="grid gap-6 xl:grid-cols-4">
    <section class="panel overflow-hidden xl:col-span-3">
        @if (empty($devices))
            <x-empty icon="cpu" title="No devices registered" />
        @else
        <div class="overflow-x-auto"><table class="table-base">
            <thead><tr><th>Device</th><th>Assigned patient</th><th>Connectivity</th><th>Battery</th><th>Last heartbeat</th><th>Sensor availability</th><th>Data origin</th></tr></thead>
            <tbody class="divide-y divide-slate-100">
            @foreach ($devices as $d)
                @php $pid = $d['assigned_patient_id']; $lt = $pid ? ($latest[$pid] ?? null) : null; $sa = $lt['sensor_availability'] ?? null; @endphp
                <tr>
                    <td><p class="font-mono text-sm text-navy-900">{{ $d['device_id'] }}</p><p class="text-xs text-slate-500">{{ $d['name'] ?? Display::label($d['device_type']) }}</p></td>
                    <td class="text-xs">@if ($pid && isset($patients[$pid]))<a class="font-medium hover:underline" href="{{ route('patients.show', $pid) }}">{{ Display::patientName($patients[$pid]) }}</a>@else <span class="text-slate-400">Unassigned</span> @endif</td>
                    @php $c = Display::connectivity($d); @endphp
                    <td><x-badge :tone="$c['tone']"><x-icon :name="$c['online'] ? 'wifi' : 'wifi-off'" class="h-3 w-3" /> {{ $c['label'] }}</x-badge></td>
                    <td class="tabular-nums">{{ Display::value($d['battery_percent'], '%') }}</td>
                    <td class="text-xs">{{ Display::time($d['last_seen_at']) }}<p class="text-slate-400">{{ Display::time($d['last_seen_at'], true) }}</p></td>
                    <td class="text-xs">
                        @if (is_array($sa) && $sa)
                            <div class="flex flex-wrap gap-1">@foreach ($sa as $sensor => $ok)<x-badge :tone="$ok ? 'teal' : 'red'">{{ Display::label($sensor) }}</x-badge>@endforeach</div>
                        @else <span class="text-slate-400">Unavailable</span> @endif
                    </td>
                    <td><x-badge :tone="$d['is_simulated'] ? 'violet' : 'teal'">{{ $d['is_simulated'] ? 'Simulated' : 'Physical prototype' }}</x-badge><p class="mt-0.5 text-[11px] text-slate-400">{{ Display::origin($d['data_source']) }}</p></td>
                </tr>
            @endforeach
            </tbody>
        </table></div>
        @endif
    </section>
    <section class="panel">
        <div class="panel-head"><h2 class="panel-title">Register device</h2></div>
        <form method="POST" action="{{ route('devices.store') }}" class="space-y-3 p-5">@csrf
            <div><label class="label" for="device_id">Device ID</label><input class="input font-mono" id="device_id" name="device_id" required maxlength="64" placeholder="cm-sim-000004" value="{{ old('device_id') }}">@error('device_id')<p class="mt-1 text-xs text-red-600">{{ $message }}</p>@enderror</div>
            <div><label class="label" for="name">Name</label><input class="input" id="name" name="name" maxlength="100" value="{{ old('name') }}"></div>
            <div><label class="label" for="device_type">Type</label><select class="input" id="device_type" name="device_type"><option value="simulator">Simulator</option><option value="wearable_prototype">ESP32 wearable prototype</option></select></div>
            <button class="btn btn-primary w-full">Register</button>
            <p class="text-[11px] text-slate-500">Physical prototype firmware and sensors have not been hardware-verified in this project.</p>
        </form>
    </section>
</div>
@endsection
