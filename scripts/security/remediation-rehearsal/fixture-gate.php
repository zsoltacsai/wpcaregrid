<?php

/**
 * FIXTURE ONLY: a restore isolation gate for the throw-away rehearsal site (loaded by its mu-plugin).
 *
 * It models the RestoreIsolationGateProvider contract at fixture scale: while a generation is active the
 * fixture web server answers every request with 503 (wp-router.php), and the only other writer, the
 * rehearsal harness, does not run WordPress cron (DISABLE_WP_CRON). It is not a hosting provider and says
 * nothing about real hosting isolation (see docs/REMEDIATION_REHEARSAL.md, "Not covered").
 */

use WPCareGrid\Connector\Backups\RestoreIsolationGateProvider;
use WPCareGrid\Connector\Backups\RestoreIsolationLease;

add_filter('wp_caregrid_restore_isolation_gate', static function ($provider) {
    if (! interface_exists(RestoreIsolationGateProvider::class)) {
        return $provider;
    }

    return new class implements RestoreIsolationGateProvider
    {
        public function provider_id(): string
        {
            return 'rehearsal-fixture-gate';
        }

        public function acquire(RestoreIsolationLease $lease, ?RestoreIsolationLease $previous): ?RestoreIsolationLease
        {
            return $this->mutate(function (array &$state) use ($lease, $previous) {
                if ($previous !== null && ! isset($state['active'][$previous->generation])) {
                    return null;
                }
                foreach ($state['active'] as $value) {
                    $active = RestoreIsolationLease::from_array($value);
                    if ($active !== null && $active->restore_uuid === $lease->restore_uuid && $active->scope === $lease->scope && $active->provider === $lease->provider) {
                        return $active;
                    }
                }
                $state['active'][$lease->generation] = $lease->to_array();

                return $lease;
            });
        }

        public function assert_active(RestoreIsolationLease $lease): bool
        {
            $state = $this->read();
            $active = RestoreIsolationLease::from_array($state['active'][$lease->generation] ?? null);

            return $active !== null && $active->to_array() === $lease->to_array();
        }

        public function commit(RestoreIsolationLease $current, RestoreIsolationLease $previous): bool
        {
            return (bool) $this->mutate(function (array &$state) use ($current, $previous) {
                if (! isset($state['active'][$current->generation])) {
                    return false;
                }
                unset($state['active'][$previous->generation]);

                return true;
            });
        }

        public function release(RestoreIsolationLease $lease): bool
        {
            return (bool) $this->mutate(function (array &$state) use ($lease) {
                if (! isset($state['active'][$lease->generation])) {
                    return ! in_array($lease->generation, $state['released'], true) ? false : true;
                }
                unset($state['active'][$lease->generation]);
                $state['released'][] = $lease->generation;

                return true;
            });
        }

        private function read(): array
        {
            $state = json_decode((string) @file_get_contents(REHEARSAL_GATE_DIR.'/state.json'), true);

            return ['active' => (array) ($state['active'] ?? []), 'released' => (array) ($state['released'] ?? [])];
        }

        private function mutate(callable $change): mixed
        {
            $lock = fopen(REHEARSAL_GATE_DIR.'/state.lock', 'c');
            flock($lock, LOCK_EX);
            try {
                $state = $this->read();
                $result = $change($state);
                $tmp = REHEARSAL_GATE_DIR.'/state.json.tmp';
                file_put_contents($tmp, json_encode($state));
                rename($tmp, REHEARSAL_GATE_DIR.'/state.json');

                return $result;
            } finally {
                flock($lock, LOCK_UN);
                fclose($lock);
            }
        }
    };
});
