<?php
declare(strict_types=1);

// Offline tests. No web root, real credentials or outbound services required.
if (PHP_SAPI !== 'cli') exit(1);
require __DIR__ . '/../site/api/scope-lib.php';

function expectEqual(mixed $actual, mixed $expected, string $test): void {
    if ($actual !== $expected) throw new RuntimeException("Failed: $test");
}

$key = bin2hex(random_bytes(32));
$now = time();
$matrix = json_decode(file_get_contents(__DIR__ . '/../site/js/scope-config.json'), true, 16, JSON_THROW_ON_ERROR);
$valid = [
    'version' => $matrix['version'], 'answers' => ['build', 0, 1, 2],
    'name' => 'Тест проекта', 'contact' => '@scope_test', 'consent' => true,
    'company_url' => '', 'comment' => "Первая строка\nВторая строка",
    'token' => scopeTicket($now - 5, $key)
];
$tests = [
    [[], 200],
    [['name' => 'И'], 422],
    [['company_url' => 'bot'], 422],
    [['answers' => ['build', 0, 0, '1']], 422],
    [['answers' => ['unknown', 0, 1, 2]], 422],
    [['answers' => ['security', 1, -1, 1]], 422],
    [['consent' => false], 422],
    [['name' => "Иван\nТест"], 422],
    [['contact' => '+7 (900) 000-00-00'], 200],
    [['contact' => '@xx'], 422],
    [['comment' => str_repeat('д', 801)], 422],
    [['version' => -1], 422],
    [['name' => []], 422],
    [['extra' => 1], 422],
    [['token' => scopeTicket($now, $key)], 425],
    [['token' => scopeTicket($now - 3700, $key)], 403],
    [['token' => 'invalid'], 403],
    [['comment' => 'https://example.invalid/'], 422],
    [['comment' => ''], 200],
    [['consent' => 'true'], 422]
];
foreach ($tests as $i => [$changes, $status]) {
    $payload = json_encode(array_merge($valid, $changes), JSON_THROW_ON_ERROR);
    expectEqual(scopeValidate($payload, $matrix, $key, $now)[0], $status, "validation $i");
}
expectEqual(scopeValidate('{', $matrix, $key, $now)[0], 400, 'invalid JSON');

$count = 0;
foreach ($matrix['directions'] as $id => $direction) {
    foreach ($direction['options'] as $task => $_) {
        foreach ($matrix['questions'][0]['options'] as $size => $_) {
            foreach ($matrix['questions'][1]['options'] as $readiness => $_) {
                $valid['answers'] = [$id, $task, $size, $readiness];
                [$code, $message] = scopeValidate(json_encode($valid, JSON_THROW_ON_ERROR), $matrix, $key, $now);
                expectEqual($code, 200, 'matrix');
                expectEqual(str_contains($message, $direction['label']), true, 'direction');
                if ($valid['answers'] === ['combined', 1, 1, 1]) {
                    expectEqual(str_contains($message, 'Итого — 17–37 нед.'), true, 'phase rounding');
                }
                $count++;
            }
        }
    }
}

$dir = sys_get_temp_dir() . '/ali-scope-' . bin2hex(random_bytes(8));
if (!mkdir($dir, 0700)) throw new RuntimeException('Cannot create private test directory');
$settings = ['SCOPE_STATE_DIR' => $dir, 'SCOPE_SIGNING_KEY' => $key];
try {
    foreach ([true, true, true, false] as $allowed) {
        expectEqual(scopeReserve($settings, '127.0.0.1', $now), $allowed, 'rate limit');
    }
    expectEqual(scopeReserve($settings, '::1', $now), true, 'independent IP');
    expectEqual(scopeReserve($settings, '127.0.0.1', $now + 901), true, 'window reset');
} finally {
    foreach (glob($dir . '/scope-*.json') as $file) unlink($file);
    rmdir($dir);
}
echo "OK: 21 validation checks, $count estimates, 6 rate-limit checks\n";
