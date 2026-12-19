<?php

namespace App\Services;

/**
 * Normalised result of a backend API call (the backend's {success,data,error,meta} envelope).
 */
final class ApiResult
{
    public function __construct(
        public readonly bool $ok,
        public readonly ?int $status,
        public readonly mixed $data,
        public readonly ?string $error = null,
        public readonly ?string $code = null,
        public readonly ?array $details = null,
    ) {}

    public static function unreachable(): self
    {
        return new self(false, null, null, 'The CardioMonitoring backend API is unreachable. Start it with scripts/start_all.sh.', 'BACKEND_UNREACHABLE');
    }

    public function unreachableBackend(): bool
    {
        return $this->code === 'BACKEND_UNREACHABLE';
    }

    /** @return array<int, mixed> */
    public function items(): array
    {
        return is_array($this->data) ? ($this->data['items'] ?? []) : [];
    }
}
