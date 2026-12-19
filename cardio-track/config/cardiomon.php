<?php

/*
|--------------------------------------------------------------------------
| Cardio Track ↔ CardioMonitoring backend integration
|--------------------------------------------------------------------------
|
| Cardio Track is a server-rendered client of the Flask backend API, which is
| the single system of record (see documentation/architecture/
| technical-decision-records.md, TDR-003). Physiological data is never stored
| in the dashboard's own database.
|
*/

return [

    'api_base_url' => rtrim((string) env('CARDIOMON_API_BASE_URL', 'http://127.0.0.1:5001/api/v1'), '/'),

    'api_timeout_seconds' => (float) env('CARDIOMON_API_TIMEOUT_SECONDS', 3),

    // Read-only access to generated Phase 4/5 research metrics and figures (never modified here).
    'results_path' => env('CARDIOMON_RESULTS_PATH', dirname(__DIR__, 2).'/results'),

    // Backend timestamps are UTC; they are displayed in this timezone.
    'display_timezone' => env('CARDIOMON_DISPLAY_TIMEZONE', 'Asia/Colombo'),

    // Dashboard polling interval for live monitoring views.
    'poll_seconds' => (int) env('CARDIOMON_POLL_SECONDS', 5),

];
