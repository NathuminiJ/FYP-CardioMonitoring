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

];
