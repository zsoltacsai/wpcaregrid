{{--
    A homepage photo from resources/images/home (credits and licences: CREDITS.md there).
    WebP in three widths with a JPEG fallback; width and height reserve the space.
--}}
@props(['name', 'widths', 'width', 'height', 'alt', 'sizes', 'lazy' => true])

@php
    $asset = fn (string $file) => Vite::asset("resources/images/home/{$file}");
    $srcset = implode(', ', array_map(fn (int $w) => $asset("{$name}-{$w}.webp")." {$w}w", $widths));
@endphp

<picture>
    <source type="image/webp" srcset="{{ $srcset }}" sizes="{{ $sizes }}">
    <img src="{{ $asset("{$name}-720.jpg") }}" width="{{ $width }}" height="{{ $height }}" alt="{{ $alt }}" decoding="async" @if ($lazy) loading="lazy" @endif>
</picture>
