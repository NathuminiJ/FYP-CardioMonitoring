@props(['icon' => 'info', 'title' => 'Nothing to show yet'])
<div {{ $attributes->merge(['class' => 'flex flex-col items-center justify-center gap-2 px-6 py-10 text-center']) }}>
    <span class="rounded-full bg-slate-100 p-2.5 text-slate-500"><x-icon :name="$icon" class="h-5 w-5" /></span>
    <p class="text-sm font-medium text-slate-700">{{ $title }}</p>
    @if (trim($slot) !== '')<p class="max-w-md text-xs text-slate-500">{{ $slot }}</p>@endif
</div>
