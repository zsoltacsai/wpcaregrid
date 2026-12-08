<?php

namespace App\Http\Controllers\Operator;

use App\Backups\BackupObjectName;
use App\Backups\CustomerDownloads\BackupDownloadRefused;
use App\Backups\CustomerDownloads\DownloadResponseOutput;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Http\Controllers\Controller;
use App\Models\Backup;
use App\Models\Website;
use App\Operator\Refusal;
use App\Release\ProductionOperatorConsole;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\StreamedResponse;

/**
 * Internal support download of one stored backup object (OperatorBackupDownloads).
 * A POST (CSRF) from the operator's own session, streamed straight to that
 * response: no link, token or signed URL exists that could be passed on.
 */
class BackupDownloadController extends Controller
{
    public function store(Request $request, Website $website, Backup $backup, string $object, OperatorBackupDownloads $downloads, DownloadResponseOutput $output): StreamedResponse|RedirectResponse
    {
        // Production: only the websites named for the backup_download surface (the release gate already checked the path).
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'backup_download'), 404);

        // Only the three fixed object names exist; anything else is a 404 (checked after authentication, so placeholders still redirect).
        abort_if(BackupObjectName::tryFrom($object) === null, 404);

        $operator = $request->user();
        try {
            $download = $downloads->authorize($operator, $website, $backup, $object);
        } catch (BackupDownloadRefused $e) {
            // A download is already running (per operator or in total): a 429, not a redirect, so it reads as "try later".
            abort_if($e->errorCode === 'DOWNLOAD_BUSY', 429, Refusal::message('DOWNLOAD_BUSY'), ['Retry-After' => '60']);

            return redirect()->to(route('operator.websites.show', $website).'#backups')->with('operator_error', Refusal::flash($e->errorCode));
        }

        return response()->stream(fn () => $downloads->stream($download, $output), 200, [
            'Content-Type' => 'application/octet-stream',
            'Content-Length' => (string) $download->size,
            'Content-Disposition' => 'attachment; filename="'.$download->filename.'"',
            'Cache-Control' => 'private, no-store, max-age=0',
            'X-Content-Type-Options' => 'nosniff',
            // The verified SHA-256 of the object (not a secret): lets the operator check the saved file.
            'X-Backup-Object-SHA256' => $download->sha256,
            // Never let a proxy buffer a multi-GB body.
            'X-Accel-Buffering' => 'no',
        ]);
    }
}
