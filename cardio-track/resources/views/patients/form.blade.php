@extends('layouts.app')

@php $editing = $patient !== null; @endphp
@section('title', $editing ? 'Edit patient' : 'Register patient')
@section('heading', $editing ? 'Edit patient' : 'Register patient')
@section('subheading', 'Use fictional data only in this research prototype')

@section('content')
<form method="POST" action="{{ $editing ? route('patients.update', $patient['patient_id']) : route('patients.store') }}" class="panel max-w-3xl p-6">
    @csrf
    @if ($editing) @method('PUT') @endif
    <div class="grid gap-4 sm:grid-cols-2">
        <div>
            <label class="label" for="given_name">Given name</label>
            <input class="input" id="given_name" name="given_name" required maxlength="100" value="{{ old('given_name', $patient['given_name'] ?? '') }}">
            @error('given_name')<p class="mt-1 text-xs text-red-600">{{ $message }}</p>@enderror
        </div>
        <div>
            <label class="label" for="family_name">Family name</label>
            <input class="input" id="family_name" name="family_name" required maxlength="100" value="{{ old('family_name', $patient['family_name'] ?? '') }}">
            @error('family_name')<p class="mt-1 text-xs text-red-600">{{ $message }}</p>@enderror
        </div>
        @if (! $editing)
        <div>
            <label class="label" for="display_code">Patient code</label>
            <input class="input font-mono" id="display_code" name="display_code" required maxlength="40" placeholder="CMP-2026-0004" value="{{ old('display_code') }}">
            @error('display_code')<p class="mt-1 text-xs text-red-600">{{ $message }}</p>@enderror
        </div>
        @else
        <div>
            <label class="label" for="monitoring_status">Monitoring status</label>
            <select class="input" id="monitoring_status" name="monitoring_status">
                @foreach (['active' => 'Active', 'discharged_from_monitoring' => 'Discharged from monitoring', 'withdrawn' => 'Withdrawn'] as $v => $l)
                    <option value="{{ $v }}" @selected(old('monitoring_status', $patient['monitoring_status']) === $v)>{{ $l }}</option>
                @endforeach
            </select>
        </div>
        @endif
        <div>
            <label class="label" for="sex">Sex</label>
            <select class="input" id="sex" name="sex">
                @foreach (['unknown' => 'Not recorded', 'female' => 'Female', 'male' => 'Male', 'other' => 'Other'] as $v => $l)
                    <option value="{{ $v }}" @selected(old('sex', $patient['sex'] ?? 'unknown') === $v)>{{ $l }}</option>
                @endforeach
            </select>
        </div>
        <div>
            <label class="label" for="contact_phone">Contact phone</label>
            <input class="input" id="contact_phone" name="contact_phone" maxlength="40" value="{{ old('contact_phone', $patient['contact_phone'] ?? '') }}">
        </div>
        <div class="sm:col-span-2">
            <label class="label" for="clinical_notes">Clinical notes</label>
            <textarea class="input" id="clinical_notes" name="clinical_notes" rows="4" maxlength="2000">{{ old('clinical_notes', $patient['clinical_notes'] ?? '') }}</textarea>
        </div>
    </div>
    <div class="mt-6 flex items-center gap-3">
        <button class="btn btn-primary">{{ $editing ? 'Save changes' : 'Register patient' }}</button>
        <a href="{{ $editing ? route('patients.show', $patient['patient_id']) : route('patients.index') }}" class="btn btn-secondary">Cancel</a>
    </div>
</form>
@endsection
