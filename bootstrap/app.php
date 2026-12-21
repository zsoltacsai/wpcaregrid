<?php

use App\Connector\ConnectorError;
use App\Http\Middleware\AuthenticateConnector;
use App\Http\Middleware\EnsureCustomerAccount;
use App\Http\Middleware\EnsureOperator;
use App\Http\Middleware\EnsureOwner;
use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Http\Middleware\MarkOwnerPwaBackgroundFetch;
use App\Http\Middleware\SecurityHeaders;
use App\Http\Middleware\SetLocale;
use App\Localization\Locales;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Illuminate\Http\Exceptions\ThrottleRequestsException;
use Illuminate\Http\Request;
use Illuminate\Routing\Middleware\ThrottleRequests;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Route;
use Illuminate\Validation\ValidationException;
use Symfony\Component\HttpKernel\Exception\AccessDeniedHttpException;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        web: __DIR__.'/../routes/web.php',
        api: __DIR__.'/../routes/api.php',
        commands: __DIR__.'/../routes/console.php',
        health: '/up',
        then: function () {
            Route::middleware('web')->group(__DIR__.'/../routes/operator.php');
            Route::middleware('web')->group(__DIR__.'/../routes/owner.php');
        },
    )
    ->withCommands()
    ->withMiddleware(function (Middleware $middleware): void {
        // Security headers and HTTPS redirect on every response (config/http.php).
        $middleware->append(SecurityHeaders::class);
        $middleware->append(MarketingOnlyReleaseGate::class);

        // Before the session and auth: the Owner web app's background fetches are not pages to return to.
        $middleware->web(prepend: [MarkOwnerPwaBackgroundFetch::class]);

        // The display language of every web request (config/localization.php); after the session starts.
        $middleware->web(append: [SetLocale::class]);

        // Stripe signs webhook requests; they cannot carry a CSRF token.
        $middleware->validateCsrfTokens(except: ['stripe/webhook']);

        $middleware->alias([
            'customer' => EnsureCustomerAccount::class,
            'operator' => EnsureOperator::class,
            'owner' => EnsureOwner::class,
            'connector.auth' => AuthenticateConnector::class,
        ]);

        // Identify the connector before throttling, so limits are per connector, not per IP.
        $middleware->prependToPriorityList(before: ThrottleRequests::class, prepend: AuthenticateConnector::class);

        // Logged-in visitors of guest pages (login, reset) go to their account;
        // the operator console and the owner area have their own logins and
        // landing pages.
        $area = fn (Request $request) => match (true) {
            $request->is('operator', 'operator/*') => 'operator',
            $request->is('owner', 'owner/*') => 'owner',
            default => null,
        };
        $middleware->redirectUsersTo(fn (Request $request) => match ($area($request)) {
            'operator' => route('operator.dashboard'),
            'owner' => route('owner.dashboard'),
            default => route('account.dashboard'),
        });
        $middleware->redirectGuestsTo(fn (Request $request) => match ($area($request)) {
            'operator' => route('operator.login'),
            'owner' => route('owner.login'),
            default => route('login'),
        });
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        $exceptions->dontFlash(['token', 'value']);
        // Connector API refusals: {"error": {"code", "message"}}.
        $exceptions->render(fn (ConnectorError $e) => AuthenticateConnector::error($e->errorCode, $e->getMessage(), $e->status, $e->details));
        $exceptions->render(function (ValidationException $e, Request $request) {
            if ($request->is('api/*')) {
                return response()->json(['error' => ['code' => 'INVALID_REQUEST', 'message' => 'The request is invalid.', 'fields' => $e->errors()]], 422);
            }
        });
        $exceptions->render(function (ThrottleRequestsException $e, Request $request) {
            if ($request->is('api/*')) {
                return response()->json(['error' => ['code' => 'RATE_LIMITED', 'message' => 'Too many requests.']], 429, $e->getHeaders());
            }
        });

        // An unknown address matches no route, so the web middleware never ran: its 404 page takes the
        // visitor's language from the remembered-language cookie, read here (config/localization.php).
        $exceptions->render(function (NotFoundHttpException $e, Request $request) {
            if ($request->route() === null && ! $request->is('api/*')) {
                app()->setLocale(Locales::resolveWithoutSession($request));
            }
        });

        // Operator console: a plain "not permitted" page, never a stack trace.
        $exceptions->render(function (AccessDeniedHttpException $e, Request $request) {
            if ($request->is('operator', 'operator/*') && ! $request->expectsJson() && Auth::guard('operator')->check()) {
                Log::notice('Operator action refused.', ['operator' => Auth::guard('operator')->id(), 'route' => $request->route()?->getName()]);

                return response()->view('operator.errors.forbidden', [], 403);
            }
        });

        // Owner area: the same plain "not permitted" page.
        $exceptions->render(function (AccessDeniedHttpException $e, Request $request) {
            if ($request->is('owner', 'owner/*') && ! $request->expectsJson() && Auth::guard('owner')->check()) {
                Log::notice('Owner action refused.', ['owner' => Auth::guard('owner')->id(), 'route' => $request->route()?->getName()]);

                return response()->view('owner.errors.forbidden', [], 403);
            }
        });

        $exceptions->shouldRenderJsonWhen(
            fn (Request $request) => $request->is('api/*') || $request->expectsJson(),
        );
    })->create();
