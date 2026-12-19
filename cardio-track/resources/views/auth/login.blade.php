@extends('layouts.guest')

@section('title', 'Clinician sign in')

@section('content')
<div class="mx-auto grid max-w-4xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm md:grid-cols-2">
    <div class="hidden flex-col justify-between bg-navy-900 p-8 text-navy-300 md:flex">
        <div>
            <span class="inline-flex rounded-lg bg-teal-500 p-2 text-white"><x-icon name="pulse" class="h-6 w-6" /></span>
            <h2 class="mt-5 text-2xl font-semibold text-white">Cardio Track</h2>
            <p class="mt-2 text-sm leading-relaxed">Remote post-discharge cardiovascular monitoring console for clinicians: wearable telemetry, ECG review, explainable experimental classification and contextual monitoring alerts.</p>
        </div>
        <ul class="space-y-2 text-xs">
            <li class="flex gap-2"><x-icon name="check" class="h-4 w-4 text-teal-400" /> Live data from the CardioMonitoring API</li>
            <li class="flex gap-2"><x-icon name="check" class="h-4 w-4 text-teal-400" /> Genuine SHAP and LIME explanations</li>
            <li class="flex gap-2"><x-icon name="check" class="h-4 w-4 text-teal-400" /> Audited acknowledgement and resolution</li>
        </ul>
    </div>
    <div class="p-8">
        <h1 class="text-xl font-semibold text-navy-900">Clinician sign in</h1>
        <p class="mt-1 text-sm text-slate-500">Use your CardioMonitoring clinician or administrator account.</p>
        @if (session('status'))
            <div class="mt-4 rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-sm text-teal-900" role="status">{{ session('status') }}</div>
        @endif
        <form method="POST" action="{{ route('login.attempt') }}" class="mt-6 space-y-4" novalidate>
            @csrf
            <div>
                <label for="email" class="label">Email</label>
                <input id="email" name="email" type="email" autocomplete="username" required value="{{ old('email') }}" class="input" autofocus>
            </div>
            <div>
                <label for="password" class="label">Password</label>
                <input id="password" name="password" type="password" autocomplete="current-password" required class="input">
            </div>
            @if ($errors->any())
                <div class="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">
                    <x-icon name="alert" class="mt-0.5 h-4 w-4 shrink-0" /> {{ $errors->first() }}
                </div>
            @endif
            <button type="submit" class="btn btn-primary w-full py-2.5">Sign in</button>
        </form>
        <p class="mt-6 text-xs leading-relaxed text-slate-500">Research prototype. Fictional demonstration patients only. Experimental model outputs are not diagnoses or clinically validated predictions.</p>
    </div>
</div>
@endsection
