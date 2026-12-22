{{--
    Text split into letters for the hero animation. The parent element carries
    the full text as its accessible name; words never break inside.
--}}
@props(['text'])
@php
    $index = 0;
    $words = array_map(function (string $word) use (&$index): string {
        preg_match_all('/\X/u', $word, $letters);
        $spans = array_map(function (string $letter) use (&$index): string {
            return '<span class="hp-letter" style="--i:'.$index++.'">'.e($letter).'</span>';
        }, $letters[0]);

        return '<span class="hp-word" aria-hidden="true">'.implode('', $spans).'</span>';
    }, preg_split('/\s+/u', trim($text)));
@endphp
{!! implode(' ', $words) !!}
