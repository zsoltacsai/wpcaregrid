{{--
    Text split into letters for the hero animation. The parent element carries
    the full text as its accessible name. Lines break at spaces and after a
    hyphen; inside a word only when it is wider than the whole line (.hp-word).
--}}
@props(['text'])
@php
    $index = 0;
    $part = function (string $word) use (&$index): string {
        preg_match_all('/\X/u', $word, $letters);
        $spans = array_map(function (string $letter) use (&$index): string {
            return '<span class="hp-letter" style="--i:'.$index++.'">'.e($letter).'</span>';
        }, $letters[0]);

        return '<span class="hp-word" aria-hidden="true">'.implode('', $spans).'</span>';
    };
    // A hyphen or dash inside a word starts a new part; two parts side by side may break between them.
    $words = array_map(
        fn (string $word): string => implode('', array_map($part, preg_split('/(?<=[\p{L}\p{N}][-\x{2010}\x{2013}\x{2014}])(?=\p{L})/u', $word))),
        preg_split('/\s+/u', trim($text)),
    );
@endphp
{!! implode(' ', $words) !!}
