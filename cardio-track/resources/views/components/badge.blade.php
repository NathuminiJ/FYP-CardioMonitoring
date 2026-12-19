@props(['tone' => 'slate'])
@php
$tones = [
    'slate' => 'bg-slate-100 text-slate-700 ring-slate-200',
    'teal' => 'bg-teal-50 text-teal-800 ring-teal-200',
    'amber' => 'bg-amber-50 text-amber-800 ring-amber-200',
    'red' => 'bg-red-50 text-red-700 ring-red-200',
    'navy' => 'bg-navy-900 text-white ring-navy-900',
    'blue' => 'bg-sky-50 text-sky-800 ring-sky-200',
    'violet' => 'bg-violet-50 text-violet-800 ring-violet-200',
];
@endphp
<span {{ $attributes->merge(['class' => 'inline-flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset '.($tones[$tone] ?? $tones['slate'])]) }}>{{ $slot }}</span>
