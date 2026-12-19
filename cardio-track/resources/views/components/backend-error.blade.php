@props(['message'])
@if ($message)
<div class="mb-4 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" role="alert">
    <x-icon name="server" class="mt-0.5 h-4 w-4 shrink-0" />
    <div><p class="font-medium">Backend data unavailable</p><p class="text-amber-800">{{ $message }}</p></div>
</div>
@endif
