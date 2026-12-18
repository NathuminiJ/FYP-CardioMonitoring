<!DOCTYPE html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <meta name="robots" content="noindex, nofollow">
        <title>@yield('title', 'Dashboard') · {{ config('app.name') }}</title>
        @vite(['resources/css/app.css', 'resources/js/app.js'])
    </head>
    <body class="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <header class="border-b border-slate-200 bg-white">
            <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-4 sm:px-6">
                <a href="{{ route('system.status') }}" class="flex items-center gap-2 text-lg font-semibold text-rose-700">
                    <svg aria-hidden="true" viewBox="0 0 24 24" class="h-6 w-6" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M3 12h4l2-5 4 10 2-5h6" stroke-linecap="round" stroke-linejoin="round" />
                    </svg>
                    {{ config('app.name') }}
                </a>
                <span class="rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-800">Research prototype · not for clinical use</span>
            </div>
        </header>

        <main class="mx-auto max-w-6xl px-4 py-8 sm:px-6">
            @yield('content')
        </main>

        <footer class="mx-auto max-w-6xl px-4 pb-8 text-xs text-slate-500 sm:px-6">
            Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework · Final-year research project (CB012526)
        </footer>
    </body>
</html>
