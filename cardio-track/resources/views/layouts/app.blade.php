<!DOCTYPE html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <meta name="robots" content="noindex, nofollow">
        <meta name="csrf-token" content="{{ csrf_token() }}">
        <title>@yield('title', 'Dashboard') · {{ config('app.name') }}</title>
        @vite(['resources/css/app.css', 'resources/js/app.js'])
    </head>
    <body class="min-h-screen bg-slate-100/70 text-slate-900 antialiased">
        <a href="#main-content" class="skip-link">Skip to main content</a>
        @php
            $nav = [
                ['overview', 'Review dashboard', 'grid', 'overview'],
                ['patients.index', 'Patients', 'users', 'patients.*'],
                ['alerts.index', 'Alerts', 'bell', 'alerts.*'],
                ['explainability', 'AI & explanations', 'sparkles', 'explainability'],
                ['devices.index', 'Devices', 'cpu', 'devices.*'],
                ['research', 'Research analytics', 'flask', 'research'],
            ];
        @endphp
        <div class="lg:flex">
            <aside id="sidebar" class="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col bg-navy-900 lg:flex">
                <div class="flex items-center gap-2.5 px-5 py-5">
                    <span class="rounded-lg bg-teal-500 p-1.5 text-white"><x-icon name="pulse" class="h-5 w-5" /></span>
                    <div>
                        <p class="text-base font-semibold text-white">Cardio Track</p>
                        <p class="text-xs text-navy-300">Clinician monitoring console</p>
                    </div>
                </div>
                <nav class="flex-1 space-y-1 px-3 py-2" aria-label="Main">
                    @foreach ($nav as [$route, $label, $icon, $pattern])
                        <a href="{{ route($route) }}" @class(['nav-link', 'active' => request()->routeIs($pattern)]) @if (request()->routeIs($pattern)) aria-current="page" @endif>
                            <x-icon :name="$icon" class="h-[18px] w-[18px]" /> {{ $label }}
                        </a>
                    @endforeach
                </nav>
                <div class="mx-3 mb-3 rounded-lg border border-navy-700 bg-navy-950/40 p-3 text-xs leading-relaxed text-navy-300">
                    <p class="mb-1 font-semibold text-amber-300">Research prototype</p>
                    Experimental PTB-XL MI-pattern classification. Not a diagnosis and not a clinically validated prediction of deterioration.
                </div>
                <div class="flex items-center justify-between gap-2 border-t border-navy-800 px-4 py-3">
                    <div class="min-w-0">
                        <p class="truncate text-sm font-medium text-white">{{ $currentUser['name'] ?? 'Signed in' }}</p>
                        <p class="truncate text-xs text-navy-300">{{ ucfirst($currentUser['role'] ?? '') }} · {{ $currentUser['email'] ?? '' }}</p>
                    </div>
                    <form method="POST" action="{{ route('logout') }}">@csrf
                        <button type="submit" class="rounded-md p-2 text-navy-300 hover:bg-navy-800 hover:text-white" title="Sign out" aria-label="Sign out"><x-icon name="logout" class="h-4 w-4" /></button>
                    </form>
                </div>
            </aside>

            <div class="min-w-0 flex-1 lg:pl-64">
                <header class="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
                    <div class="flex items-center justify-between gap-3 px-4 py-3 sm:px-6">
                        <div class="flex min-w-0 items-center gap-3">
                            <button type="button" class="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden" data-toggle-sidebar aria-controls="sidebar" aria-expanded="false" aria-label="Open navigation"><x-icon name="menu" /></button>
                            <div class="min-w-0">
                                <h1 class="truncate text-lg font-semibold text-navy-900">@yield('heading', 'Overview')</h1>
                                @hasSection('subheading')<p class="truncate text-xs text-slate-500">@yield('subheading')</p>@endif
                            </div>
                        </div>
                        <div class="flex items-center gap-2">
                            @yield('actions')
                            <span class="hidden rounded-md bg-amber-50 px-2 py-1 text-xs font-medium text-amber-900 ring-1 ring-amber-200 ring-inset sm:inline" title="Experimental research prototype. Not a diagnosis.">Research prototype · not for clinical use</span>
                        </div>
                    </div>
                </header>
                <main id="main-content" tabindex="-1" class="px-4 py-6 focus:outline-none sm:px-6">
                    <x-flash />
                    @yield('content')
                </main>
                <footer class="px-6 pb-6 text-xs text-slate-500">
                    Cardio Track · FYP research prototype (CB012526) · Data shown is retrieved live from the CardioMonitoring backend API ·
                    <a class="underline hover:text-slate-700" href="{{ route('system.status') }}">System status</a>
                </footer>
            </div>
        </div>
        @stack('scripts')
    </body>
</html>
