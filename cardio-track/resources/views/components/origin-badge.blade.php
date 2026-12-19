@props(['origin'])
@php
$tone = match ($origin) { 'simulated' => 'violet', 'public_dataset' => 'blue', 'physical_sensor' => 'teal', default => 'slate' };
@endphp
<x-badge :tone="$tone" {{ $attributes }}>{{ \App\Support\Display::origin($origin) }}</x-badge>
