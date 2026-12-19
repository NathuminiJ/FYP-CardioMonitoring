<?php

namespace App\Support;

use Carbon\CarbonImmutable;

/** Presentation helpers. Missing values are always shown as unavailable, never estimated. */
final class Display
{
    public const UNAVAILABLE = 'Unavailable';

    /** A device is only shown as connected when it is active AND has sent a heartbeat recently. */
    public const HEARTBEAT_STALE_SECONDS = 300;

    /** @return array{label: string, tone: string, online: bool} */
    public static function connectivity(?array $device): array
    {
        if (! $device || empty($device['device_id'])) {
            return ['label' => 'No device', 'tone' => 'slate', 'online' => false];
        }
        if (($device['status'] ?? null) === 'inactive') {
            return ['label' => 'Offline', 'tone' => 'red', 'online' => false];
        }
        if (($device['status'] ?? null) !== 'active') {
            return ['label' => self::label($device['status'] ?? null), 'tone' => 'slate', 'online' => false];
        }
        if (empty($device['last_seen_at'])) {
            return ['label' => 'Never connected', 'tone' => 'slate', 'online' => false];
        }
        $age = self::parseUtc($device['last_seen_at'])->diffInSeconds(CarbonImmutable::now(), true);

        return $age > self::HEARTBEAT_STALE_SECONDS
            ? ['label' => 'No recent heartbeat', 'tone' => 'amber', 'online' => false]
            : ['label' => 'Connected', 'tone' => 'teal', 'online' => true];
    }

    /** Backend timestamps are naive ISO strings in UTC; an explicit offset, if present, wins. */
    public static function parseUtc(string $iso): CarbonImmutable
    {
        return CarbonImmutable::parse($iso, 'UTC');
    }

    public static function value(mixed $value, string $unit = '', int $decimals = 0): string
    {
        if ($value === null || $value === '') {
            return self::UNAVAILABLE;
        }
        if (is_numeric($value)) {
            $value = number_format((float) $value, $decimals);
        }

        return trim($value.' '.$unit);
    }

    public static function time(?string $iso, bool $relative = false): string
    {
        if (! $iso) {
            return self::UNAVAILABLE;
        }
        try {
            $t = self::parseUtc($iso)->setTimezone(config('cardiomon.display_timezone'));
        } catch (\Throwable) {
            return $iso;
        }

        return $relative ? $t->diffForHumans() : $t->format('d M Y, H:i:s');
    }

    /** Human label distinguishing simulated telemetry, public-dataset replay and physical sensors. */
    public static function origin(?string $origin): string
    {
        return match ($origin) {
            'simulated' => 'Simulated telemetry',
            'public_dataset' => 'PTB-XL public dataset replay',
            'physical_sensor', 'physical_device', 'sensor' => 'Physical sensor',
            'manual_entry' => 'Manual entry',
            'patient_reported' => 'Patient reported',
            null, '' => 'Unknown origin',
            default => ucfirst(str_replace('_', ' ', $origin)),
        };
    }

    public static function label(?string $value): string
    {
        return $value ? ucfirst(str_replace('_', ' ', $value)) : self::UNAVAILABLE;
    }

    /**
     * Patient-reported severity is stored as an integer 1-3 (Heart Guard: mild/moderate/severe).
     *
     * @return array{label: string, tone: string}
     */
    public static function severity(mixed $severity): array
    {
        return match ((int) $severity) {
            1 => ['label' => 'Mild', 'tone' => 'slate'],
            2 => ['label' => 'Moderate', 'tone' => 'amber'],
            3 => ['label' => 'Severe', 'tone' => 'red'],
            default => ['label' => $severity === null ? 'Severity not given' : 'Severity '.$severity, 'tone' => 'slate'],
        };
    }

    public static function priorityTone(?string $priority): string
    {
        return match ($priority) {
            'critical', 'high' => 'red',
            'medium' => 'amber',
            default => 'slate',
        };
    }

    public static function qualityTone(?string $quality): string
    {
        return match ($quality) {
            'good' => 'teal',
            'fair', 'acceptable' => 'amber',
            'poor', 'unusable' => 'red',
            default => 'slate',
        };
    }

    public static function patientName(?array $p): string
    {
        if (! $p) {
            return 'Unknown patient';
        }
        $name = trim(($p['given_name'] ?? '').' '.($p['family_name'] ?? ''));

        return $name !== '' ? $name : ($p['display_code'] ?? 'Patient');
    }
}
