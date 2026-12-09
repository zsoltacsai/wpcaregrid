<?php

namespace App\Notifications\Owner\Push;

/**
 * What a push carries: a title, a short text and a relative deep link. Nothing else: no customer
 * domain, no identifiers, no secret. The link is a path on this application's own origin.
 */
final class PushMessage
{
    public function __construct(
        public readonly string $title,
        public readonly string $body,
        public readonly string $url,
        public readonly ?string $topic = null,
    ) {}

    public function toJson(): string
    {
        return json_encode(['title' => $this->title, 'body' => $this->body, 'url' => $this->url], JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    }
}
