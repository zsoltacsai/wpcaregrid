<?php

namespace App\Connector;

use App\Models\Website;
use App\Websites\WebsiteStatus;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\Rule;

/**
 * Stores a health report: the connector's overall status and every finding
 * behind it, so the platform can make its own judgement later.
 */
final class HealthIngest
{
    public const MAX_INBOUND_FINDINGS = 50;

    // One full inbound report plus the previous bounded Site Health item set.
    public const MAX_PERSISTED_FINDINGS = 100;

    /** @return array<string, mixed> */
    public static function rules(string $prefix = ''): array
    {
        return [
            "{$prefix}status" => ['required', Rule::enum(HealthStatus::class)],
            "{$prefix}findings" => ['present', 'array', 'max:'.self::MAX_INBOUND_FINDINGS],
            "{$prefix}findings.*.id" => ['required', 'string', 'max:64', 'regex:/^[a-z0-9_.-]+$/'],
            "{$prefix}findings.*.status" => ['required', Rule::in(['pass', 'warning', 'fail', 'unknown'])],
            "{$prefix}findings.*.label" => ['nullable', 'string', 'max:191'],
            "{$prefix}findings.*.message" => ['nullable', 'string', 'max:500'],
            "{$prefix}checked_at" => ['nullable', 'date'],
        ];
    }

    /** @param  array<string, mixed>  $health */
    public function store(Website $website, array $health): void
    {
        $data = Validator::make($health, self::rules())->validate();
        $status = HealthStatus::from($data['status']);

        DB::transaction(function () use ($website, $data, $status) {
            $current = Website::query()->whereKey($website->id)->lockForUpdate()->firstOrFail();
            $receivedAt = now();
            $checkedAt = isset($data['checked_at']) ? Carbon::parse($data['checked_at']) : $receivedAt;
            if ($checkedAt->greaterThan($receivedAt->copy()->addSeconds(max(0, (int) config('connector.health_max_future_skew_seconds'))))) {
                // Accept the report, but never let an untrusted future date grant indefinite freshness.
                $checkedAt = $receivedAt;
            }
            $findings = $data['findings'];
            $hasItems = false;
            foreach ($findings as &$finding) {
                if (str_starts_with($finding['id'], 'site_health.')) {
                    $hasItems = true;
                    // Always derive item time from the report, never a client item field.
                    $finding['checked_at'] = isset($data['checked_at']) ? $checkedAt->toIso8601String() : null;
                }
            }
            unset($finding);
            if (! $hasItems) {
                foreach ($current->health_findings ?? [] as $finding) {
                    if (str_starts_with($finding['id'], 'site_health.')) {
                        // Legacy rows lack a measured time; do not invent one.
                        $finding['checked_at'] ??= null;
                        $findings[] = $finding;
                    }
                }
            }

            if (count($findings) > self::MAX_PERSISTED_FINDINGS) {
                // Normal merges fit in 100; bound legacy/oversized rows without
                // displacing fail/warning entries with pass/unknown entries.
                $findings = collect($findings)
                    ->sortBy(fn (array $finding) => in_array($finding['status'], ['fail', 'warning'], true) ? 0 : 1)
                    ->take(self::MAX_PERSISTED_FINDINGS)->values()->all();
            }

            $current->update([
                'health_status' => $status,
                'health_findings' => $findings,
                'health_checked_at' => $checkedAt,
                'status' => match ($status) {
                    HealthStatus::Critical => WebsiteStatus::Critical,
                    HealthStatus::Attention => WebsiteStatus::Attention,
                    HealthStatus::Healthy, HealthStatus::Unknown => WebsiteStatus::Connected,
                },
            ]);
            $website->setRawAttributes($current->getAttributes(), true);
        });
    }
}
