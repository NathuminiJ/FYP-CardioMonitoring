<?php

namespace App\Http\Controllers;

use App\Services\BackendApiClient;
use Illuminate\Contracts\View\View;

/**
 * Phase 1 foundation page: shows the live health of the backend API.
 * It displays no patient or physiological data.
 */
class SystemStatusController extends Controller
{
    public function __invoke(BackendApiClient $api): View
    {
        $health = $api->health();

        $latencyPoints = collect($health['report']['checks'] ?? [])
            ->filter(fn (array $check) => isset($check['latency_ms']))
            ->map(fn (array $check, string $name) => ['label' => $name, 'latency_ms' => $check['latency_ms']])
            ->values()
            ->all();

        return view('system-status', [
            'health' => $health,
            'latencyPoints' => $latencyPoints,
            'apiBaseUrl' => $api->baseUrl(),
        ]);
    }
}
