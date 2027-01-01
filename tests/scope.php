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
    'version' => $matrix['version'],
    'answers' => [
        'direction' => 'housing', 'stage' => 'design', 'inputs' => ['gpzu', 'igi'],
        'area' => 12000, 'storeys' => 12, 'structure' => 'concrete', 'levels' => 'parking',
        'systems' => ['hvac', 'water', 'power', 'fire'], 'risks' => ['seismic'],
        'roles' => ['design', 'startup']
    ],
    'name' => 'Тест проекта', 'contact' => '@scope_test', 'consent' => true,
    'company_url' => '', 'comment' => "Первая строка\nВторая строка",
    'token' => scopeTicket($now - 5, $key)
];
$tests = [
    [[], 200],
    [['name' => 'И'], 422],
    [['company_url' => 'bot'], 422],
    [['answers' => ['housing', 0, 0, '1']], 422],
    [['answers' => array_replace($valid['answers'], ['direction' => 'unknown'])], 422],
    [['answers' => array_replace($valid['answers'], ['area' => -1])], 422],
    [['answers' => array_replace($valid['answers'], ['storeys' => '12'])], 422],
    [['answers' => array_replace($valid['answers'], ['systems' => ['hvac', 'hvac']])], 422],
    [['answers' => array_replace($valid['answers'], ['inputs' => ['unknown']])], 422],
    [['answers' => array_replace($valid['answers'], ['roles' => []])], 422],
    [['answers' => array_replace($valid['answers'], ['roles' => (object)['0' => 'design']])], 422],
    [['answers' => $valid['answers'] + ['extra' => 1]], 422],
    [['answers' => array_replace($valid['answers'], ['area' => null, 'storeys' => null])], 200],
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

[$status, $message] = scopeValidate(json_encode($valid, JSON_THROW_ON_ERROR), $matrix, $key, $now);
expectEqual($status, 200, 'valid brief');
foreach (['Площадь, м² — 12000', 'ИГИ', 'Сейсмичность района', 'ТУ, доступные мощности',
          'Уточнение геофизических данных', 'Проектирование / аудит ПСД — 4–13 нед.'] as $expected) {
    expectEqual(str_contains($message, $expected), true, $expected);
}
expectEqual(str_contains($message, 'ГПЗУ и ограничения участка'), false, 'existing document');
expectEqual(str_contains($message, 'Подготовка СМР'), false, 'unselected phase');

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
echo "OK: engineering brief, strict validation and rate limiting\n";
