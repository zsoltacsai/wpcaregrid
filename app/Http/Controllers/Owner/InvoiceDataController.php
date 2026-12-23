<?php

namespace App\Http\Controllers\Owner;

use App\Http\Controllers\Controller;
use App\Invoicing\EuSalesList;
use App\Invoicing\InvoiceTaxNotes;
use App\Invoicing\InvoiceTreatment;
use App\Models\InvoiceTaxNote;
use App\Release\ProductionOwnerMutations;
use DomainException;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Carbon;
use Illuminate\Support\Str;
use Illuminate\Validation\Rule;

/** What the hand-made invoice of each payment must say, and the monthly list of EU sales (docs/INVOICE_DATA.md). */
final class InvoiceDataController extends Controller
{
    public const FILTERS = ['todo', 'decision', 'recorded', 'all'];

    public function index(Request $request, InvoiceTaxNotes $notes, EuSalesList $list): View
    {
        $only = is_string($request->query('note')) && Str::isUuid($request->query('note')) ? $request->query('note') : null;
        $filter = in_array($request->query('filter'), self::FILTERS, true) ? $request->query('filter') : ($only ? 'all' : 'todo');
        $query = InvoiceTaxNote::query()->with(['billingInvoice.customer', 'billingInvoice.subscription.customer', 'billingIdentity', 'vatValidation', 'decidedBy']);
        $query->when($only, fn ($query) => $query->where('uuid', $only));
        match ($filter) {
            'todo' => $query->toDo(),
            'decision' => $query->where('state', InvoiceTaxNote::DECISION),
            'recorded' => $query->whereNotNull('recorded_at'),
            default => null,
        };

        $page = $query->latest('id')->paginate(25)->withQueryString();

        return view('owner.billing.invoice-data', [
            'notes' => $page,
            'refunded' => $list->refunded($page->getCollection()),
            'filter' => $filter,
            'choices' => fn (InvoiceTaxNote $note): array => $notes->choices($note),
            'canChange' => $this->changesOpen(),
        ]);
    }

    public function decide(Request $request, InvoiceTaxNote $note, InvoiceTaxNotes $notes): RedirectResponse
    {
        $data = $request->validate(['treatment' => ['required', Rule::enum(InvoiceTreatment::class)], 'seen' => ['required', 'string', 'max:16']]);

        return $this->done(fn () => $notes->decide($note, InvoiceTreatment::from($data['treatment']), $data['seen'], $request->user('owner')));
    }

    public function recheck(Request $request, InvoiceTaxNote $note, InvoiceTaxNotes $notes): RedirectResponse
    {
        return $this->done(fn () => $notes->recheck($note, $request->user('owner')));
    }

    public function record(Request $request, InvoiceTaxNote $note, InvoiceTaxNotes $notes): RedirectResponse
    {
        $forint = $note->billingInvoice->currency === 'HUF';
        $data = $request->validate([
            'invoice_number' => ['required', 'string', 'max:64', 'regex:/^[\pL\pN][\pL\pN \/._-]*$/u'],
            'invoice_date' => ['required', 'date_format:Y-m-d', 'after:2025-12-31', 'before_or_equal:'.Carbon::now('Europe/Budapest')->toDateString()],
            'huf_amount' => $forint ? ['exclude'] : ['required', 'integer', 'min:1', 'max:1000000000'],
        ]);
        // Forints are stored in hundredths, like every other currency; the invoice has whole forints.
        $huf = $forint ? intdiv((int) $note->billingInvoice->amount_paid + 50, 100) : (int) $data['huf_amount'];

        return $this->done(fn () => $notes->record($note, $data['invoice_number'], Carbon::createFromFormat('!Y-m-d', $data['invoice_date']), $huf, $request->user('owner')));
    }

    public function euSales(Request $request, EuSalesList $list): View|Response
    {
        $value = is_string($request->query('month')) ? $request->query('month') : '';
        $month = preg_match('/^20\d{2}-(0[1-9]|1[0-2])$/D', $value) === 1 ? Carbon::createFromFormat('!Y-m', $value) : EuSalesList::dueMonth();
        if ($request->query('format') === 'csv') {
            $handle = fopen('php://temp', 'r+');
            fwrite($handle, "\u{FEFF}"); // spreadsheets then read accented names correctly
            foreach ($list->csv($month) as $row) {
                fputcsv($handle, $row, ';', escape: '');
            }
            rewind($handle);

            return response((string) stream_get_contents($handle), 200, ['Content-Type' => 'text/csv; charset=UTF-8', 'Cache-Control' => 'private, no-store',
                'Content-Disposition' => 'attachment; filename="eu-sales-'.$month->format('Y-m').'.csv"']);
        }
        $notes = $list->invoices($month);

        return view('owner.billing.eu-sales', ['notes' => $notes, 'month' => $month, 'missing' => $list->missing($month), 'refunded' => $list->refunded($notes)]);
    }

    private function done(callable $change): RedirectResponse
    {
        try {
            $change();
        } catch (DomainException $e) {
            return back()->with('owner_error', __('owner.invoice_data.errors.'.$e->getMessage()));
        }

        return back()->with('status', __('owner.invoice_data.saved'));
    }

    /** On production the forms are shown only while the release gate lets them through. */
    private function changesOpen(): bool
    {
        return config('marketing_release.profile') !== 'production_owner' || in_array('invoice_data_manage', app(ProductionOwnerMutations::class)->enabled(), true);
    }
}
