<?php
declare(strict_types=1);

ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; frame-ancestors 'none'");

require __DIR__ . '/scope-lib.php';

try {
    $method = $_SERVER['REQUEST_METHOD'] ?? '';
    if (!in_array($method, ['GET', 'POST'], true)) {
        header('Allow: GET, POST');
        scopeReply(405);
    }
    if (!in_array($_SERVER['HTTP_SEC_FETCH_SITE'] ?? 'same-origin', ['same-origin', 'none'], true)) {
        scopeReply(403);
    }
    if ($method === 'POST') {
        $type = strtolower(trim(explode(';', $_SERVER['CONTENT_TYPE'] ?? '')[0]));
        if ($type !== 'application/json') scopeReply(415);
        if ((int)($_SERVER['CONTENT_LENGTH'] ?? 0) > 8192) scopeReply(413);
        $raw = file_get_contents('php://input', false, null, 0, 8193);
        if ($raw === false || strlen($raw) > 8192) scopeReply(413);
    }

    $settings = scopeSettings();
    if (!$settings) {
        if ($method === 'GET') scopeReply(200, ['enabled' => false]);
        scopeReply(503);
    }
    $matrix = json_decode(file_get_contents(__DIR__ . '/../js/scope-config.json'), true, 16, JSON_THROW_ON_ERROR);
    $now = time();
    if ($method === 'GET') {
        scopeReply(200, [
            'enabled' => true,
            'version' => $matrix['version'],
            'policy' => $settings['SCOPE_POLICY_PATH'],
            'token' => scopeTicket($now, $settings['SCOPE_SIGNING_KEY'])
        ]);
    }

    [$status, $message] = scopeValidate($raw, $matrix, $settings['SCOPE_SIGNING_KEY'], $now);
    if ($status !== 200) scopeReply($status);
    $ip = $_SERVER['REMOTE_ADDR'] ?? '';
    if (!filter_var($ip, FILTER_VALIDATE_IP)) scopeReply(503);
    if (!scopeReserve($settings, $ip, $now)) {
        header('Retry-After: 900');
        scopeReply(429);
    }
    // Both channels receive the same reference. A partial delivery is not retried by the browser.
    $telegram = scopeTelegram($settings, $message);
    $email = scopeMail($settings, $message);
    if (!$telegram || !$email) error_log('Scope delivery: telegram=' . (int)$telegram . ' mail=' . (int)$email);
    if (!$telegram && !$email) scopeReply(502);
    scopeReply(200, ['ok' => true]);
} catch (Throwable $e) {
    error_log('Scope: request failed (' . get_class($e) . ')');
    scopeReply(503);
}
