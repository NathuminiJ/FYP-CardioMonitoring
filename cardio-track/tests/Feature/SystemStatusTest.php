<?php

namespace Tests\Feature;

use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

class SystemStatusTest extends TestCase
{
    private function healthUrl(): string
    {
        return config('cardiomon.api_base_url').'/health';
    }

    /**
     * @return array<string, mixed>
     */
    private function healthReport(string $status, string $databaseStatus = 'up'): array
    {
        return [
            'status' => $status,
            'service' => 'cardiomonitoring-backend',
            'version' => '0.1.0',
            'api_version' => 'v1',
            'environment' => 'testing',
            'timestamp' => '2026-12-17T14:03:12.345678Z',
            'uptime_seconds' => 5.0,
            'checks' => [
                'database' => ['status' => $databaseStatus, 'critical' => true, 'check' => 'sql_select_1', 'latency_ms' => 0.41, 'detail' => null],
                'mqtt_broker' => ['status' => 'up', 'critical' => false, 'check' => 'tcp_connect', 'latency_ms' => 0.62, 'detail' => '127.0.0.1:1883'],
            ],
        ];
    }

    /**
     * @return array<string, mixed>
     */
    private function meta(): array
    {
        return ['request_id' => 'req-0123456789abcdef', 'timestamp' => '2026-12-17T14:03:12.345678Z', 'api_version' => 'v1'];
    }

    public function test_status_page_shows_live_backend_health_and_latency_chart(): void
    {
        Http::fake([
            $this->healthUrl() => Http::response(
                ['success' => true, 'data' => $this->healthReport('healthy'), 'error' => null, 'meta' => $this->meta()],
                200,
            ),
        ]);

        $this->get('/system-status')
            ->assertOk()
            ->assertSeeText('System status')
            ->assertSee('data-testid="overall-status"', false)
            ->assertSeeText('healthy')
            ->assertSeeText('mqtt_broker')
            ->assertSeeText('req-0123456789abcdef')
            ->assertSee('data-chart="health-latency"', false);

        Http::assertSent(fn (Request $request) => $request->url() === $this->healthUrl()
            && $request->hasHeader('Accept', 'application/json'));
    }

    public function test_status_page_shows_unhealthy_report_from_503_error_envelope(): void
    {
        Http::fake([
            $this->healthUrl() => Http::response([
                'success' => false,
                'data' => null,
                'error' => [
                    'code' => 'SERVICE_UNHEALTHY',
                    'message' => 'A critical dependency is unavailable.',
                    'details' => $this->healthReport('unhealthy', 'down'),
                ],
                'meta' => $this->meta(),
            ], 503),
        ]);

        $this->get('/system-status')
            ->assertOk()
            ->assertSeeText('unhealthy')
            ->assertSeeText('503')
            ->assertSeeText('A critical dependency is unavailable.');
    }

    public function test_status_page_reports_unreachable_backend_without_failing(): void
    {
        Http::fake([$this->healthUrl() => Http::failedConnection()]);

        $this->get('/system-status')
            ->assertOk()
            ->assertSeeText('unreachable')
            ->assertSeeText('The backend API is unreachable.')
            ->assertDontSee('data-chart="health-latency"', false);
    }

    public function test_status_page_handles_non_envelope_response(): void
    {
        Http::fake([$this->healthUrl() => Http::response('<html>proxy error</html>', 502)]);

        $this->get('/system-status')
            ->assertOk()
            ->assertSeeText('The backend returned an unexpected response.');
    }
}
