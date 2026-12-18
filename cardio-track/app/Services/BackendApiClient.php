<?php

namespace App\Services;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Http;

/**
 * HTTP client for the CardioMonitoring Flask backend (the system of record).
 */
class BackendApiClient
{
    public function __construct(
        private readonly string $baseUrl,
        private readonly float $timeoutSeconds,
    ) {}

    public function baseUrl(): string
    {
        return $this->baseUrl;
    }

    /**
     * Query GET /health and normalise the standard response envelope.
     *
     * Connection failures are reported as "unreachable" instead of being thrown,
     * so the dashboard can show the outage rather than an error page.
     *
     * @return array{reachable: bool, http_status: int|null, report: array<string, mixed>|null, request_id: string|null, error: string|null}
     */
    public function health(): array
    {
        try {
            $response = Http::acceptJson()
                ->timeout($this->timeoutSeconds)
                ->get($this->baseUrl.'/health');
        } catch (ConnectionException) {
            return $this->healthResult(false, null, null, null, 'The backend API is unreachable.');
        }

        $envelope = $response->json();
        if (! is_array($envelope) || ! array_key_exists('success', $envelope)) {
            return $this->healthResult(true, $response->status(), null, null, 'The backend returned an unexpected response.');
        }

        // A 503 "unhealthy" response carries the health report in error.details.
        $report = $envelope['success'] ? ($envelope['data'] ?? null) : ($envelope['error']['details'] ?? null);

        return $this->healthResult(
            true,
            $response->status(),
            is_array($report) ? $report : null,
            $envelope['meta']['request_id'] ?? null,
            $envelope['success'] ? null : ($envelope['error']['message'] ?? 'The backend reported an error.'),
        );
    }

    /**
     * @param  array<string, mixed>|null  $report
     * @return array{reachable: bool, http_status: int|null, report: array<string, mixed>|null, request_id: string|null, error: string|null}
     */
    private function healthResult(bool $reachable, ?int $status, ?array $report, ?string $requestId, ?string $error): array
    {
        return [
            'reachable' => $reachable,
            'http_status' => $status,
            'report' => $report,
            'request_id' => $requestId,
            'error' => $error,
        ];
    }
}
