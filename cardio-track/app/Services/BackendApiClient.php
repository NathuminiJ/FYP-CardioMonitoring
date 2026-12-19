<?php

namespace App\Services;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Response;
use Illuminate\Support\Facades\Http;

/**
 * HTTP client for the CardioMonitoring Flask backend (the system of record).
 *
 * Tokens are passed in by the caller (CardioMonSession) and never reach the browser.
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
     * Generic JSON call. Connection failures are returned as an "unreachable" result, never thrown.
     *
     * @param  array<string, mixed>  $payload
     */
    public function call(string $method, string $path, array $payload = [], ?string $token = null, ?float $timeout = null): ApiResult
    {
        $request = Http::acceptJson()->timeout($timeout ?? $this->timeoutSeconds);
        if ($token !== null) {
            $request = $request->withToken($token);
        }
        $url = $this->baseUrl.'/'.ltrim($path, '/');
        try {
            /** @var Response $response */
            $response = match (strtoupper($method)) {
                'GET' => $request->get($url, $payload),
                'POST' => $request->asJson()->post($url, (object) $payload),
                'PATCH' => $request->asJson()->patch($url, (object) $payload),
                default => throw new \InvalidArgumentException("Unsupported method {$method}"),
            };
        } catch (ConnectionException) {
            return ApiResult::unreachable();
        }

        $envelope = $response->json();
        if (! is_array($envelope) || ! array_key_exists('success', $envelope)) {
            return new ApiResult(false, $response->status(), null, 'The backend returned an unexpected response.', 'UNEXPECTED_RESPONSE');
        }
        if ($envelope['success']) {
            return new ApiResult(true, $response->status(), $envelope['data'] ?? null);
        }

        return new ApiResult(
            false,
            $response->status(),
            null,
            $envelope['error']['message'] ?? 'The backend reported an error.',
            $envelope['error']['code'] ?? null,
            is_array($envelope['error']['details'] ?? null) ? $envelope['error']['details'] : null,
        );
    }

    /**
     * Query GET /health and normalise the standard response envelope.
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
