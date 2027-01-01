<?php
declare(strict_types=1);

function scopeReply(int $status, array $body = ['ok' => false]): never {
    http_response_code($status);
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    exit;
}

function scopeSettings(): array {
    $path = __DIR__ . '/scope.local.php';
    $local = is_file($path) ? require $path : [];
    $cfg = [];
    foreach (['SCOPE_BOT_TOKEN','SCOPE_CHAT_ID','SCOPE_EMAIL_FROM','SCOPE_EMAIL_TO',
              'SCOPE_SIGNING_KEY','SCOPE_STATE_DIR','SCOPE_POLICY_PATH'] as $name) {
        $cfg[$name] = getenv($name) ?: ($local[$name] ?? '');
        if (!is_string($cfg[$name]) || $cfg[$name] === '') return [];
    }
    foreach (['SCOPE_EMAIL_FROM','SCOPE_EMAIL_TO'] as $name) {
        if (!filter_var($cfg[$name], FILTER_VALIDATE_EMAIL) || preg_match('/[\r\n]/', $cfg[$name])) return [];
    }
    $dir = realpath($cfg['SCOPE_STATE_DIR']);
    $public = realpath($_SERVER['DOCUMENT_ROOT'] ?? dirname(__DIR__));
    if (!$dir || !$public || !is_dir($dir) || !is_writable($dir)
        || str_starts_with($dir . '/', rtrim($public, '/') . '/')) return [];
    $cfg['SCOPE_STATE_DIR'] = $dir;
    if (!preg_match('~^/[a-zA-Z0-9_][a-zA-Z0-9_./-]*$~D', $cfg['SCOPE_POLICY_PATH'])
        || str_contains($cfg['SCOPE_POLICY_PATH'], '..')
        || !preg_match('/^\d{5,16}:[\w-]{25,100}$/D', $cfg['SCOPE_BOT_TOKEN'])
        || !preg_match('/^-?[0-9]{1,20}$/D', $cfg['SCOPE_CHAT_ID'])
        || strlen($cfg['SCOPE_SIGNING_KEY']) < 32) return [];
    return $cfg;
}

function scopeTicket(int $time, string $key): string {
    return $time . '.' . hash_hmac('sha256', 'scope:' . $time, $key);
}

// Validate selections and dimensions before assembling a server-side estimate.
function scopeValidate(string $raw, array $matrix, string $key, int $now): array {
    try {
        $data = json_decode($raw, false, 8, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) { return [400, '']; }
    $invalid = [422, ''];
    if (!is_object($data) || count(get_object_vars($data)) !== 8
        || ($data->version ?? null) !== $matrix['version'] || ($data->consent ?? null) !== true
        || ($data->company_url ?? null) !== '' || !is_object($data->answers ?? null)) return $invalid;

    foreach (['name','contact','comment','token'] as $field) {
        if (!is_string($data->$field ?? null)) return $invalid;
    }
    $stamp = (int)explode('.', $data->token, 2)[0];
    if (!hash_equals(scopeTicket($stamp, $key), $data->token) || $stamp > $now || $now - $stamp > 3600) return [403, ''];
    if ($now - $stamp < 3) return [425, ''];

    if (preg_match('/[\r\n\x00]/', $data->name . $data->contact)) return $invalid;
    $name = trim($data->name);
    $contact = trim($data->contact);
    $comment = trim(str_replace(["\r\n","\r"], "\n", $data->comment));
    if (!preg_match("/^\\p{L}[\\p{L}\\p{M} '.’-]{1,69}$/uD", $name)
        || !preg_match('/\p{L}.*\p{L}/u', $name)
        || strlen($contact) > 32
        || !preg_match('/^(?:@[A-Za-z][A-Za-z0-9_]{4,31}|\+?\d{10,15})$/D', str_replace([' ', '(', ')', '-'], '', $contact))
        || (str_contains($contact, '@') && !preg_match('/^@[A-Za-z][A-Za-z0-9_]{4,31}$/D', $contact))
        || !preg_match('/^.{0,800}$/usD', $comment)
        || preg_match('~[\x00-\x09\x0B-\x1F\x7F]|\p{Cf}|https?://~iu', $comment)) return $invalid;

    $answers = get_object_vars($data->answers);
    $fields = array_merge(...array_column($matrix['steps'], 'fields'));
    if (count($answers) !== count($fields)) return $invalid;
    $lines = ['Пред-ТЗ №' . bin2hex(random_bytes(5))];
    foreach ($fields as $field) {
        $id = $field['id'];
        if (!array_key_exists($id, $answers)) return $invalid;
        $value = $answers[$id];
        if (!isset($field['options'])) {
            if ($value !== null && (!is_int($value) || $value < $field['min'] || $value > $field['max'])) {
                return $invalid;
            }
            $label = $value ?? 'Уточняется';
        } elseif ($field['multiple'] ?? false) {
            if (!is_array($value) || count($value) > count($field['options'])
                || (!$value && ($field['required'] ?? false))) return $invalid;
            $seen = [];
            foreach ($value as $choice) {
                if (!is_string($choice) || !isset($field['options'][$choice]) || isset($seen[$choice])) {
                    return $invalid;
                }
                $seen[$choice] = true;
            }
            $chosen = array_intersect_key($field['options'], $seen);
            $label = $chosen ? implode(', ', $chosen) : ($id === 'inputs' ? 'Не предоставлены' : 'Уточняются');
        } else {
            if (!is_string($value) || !isset($field['options'][$value])) return $invalid;
            $label = $field['options'][$value];
        }
        $lines[] = $field['label'] . ' — ' . $label;
    }
    $lines[] = "\nДокументы для старта";
    foreach ($matrix['documents'] as $doc) {
        if (isset($doc['without']) && in_array($doc['without'], $answers['inputs'], true) ||
            isset($doc['directions']) && !in_array($answers['direction'], $doc['directions'], true) ||
            isset($doc['stages']) && !in_array($answers['stage'], $doc['stages'], true) ||
            isset($doc['risk']) && !in_array($doc['risk'], $answers['risks'], true) ||
            isset($doc['anyRisk']) && !array_intersect($doc['anyRisk'], $answers['risks']) ||
            ($doc['withSystems'] ?? false) && !$answers['systems']) continue;
        $lines[] = '• ' . $doc['label'];
    }

    $lines[] = "\nОриентировочный план работ";
    $allowance = count(array_diff($answers['risks'], ['schedule']))
        + (int)(($answers['area'] ?? 0) > 10000 || ($answers['storeys'] ?? 0) > 12)
        + (int)(count($answers['systems']) >= 4);
    foreach ($matrix['phases'] as $phase) {
        if (isset($phase['role']) && !in_array($phase['role'], $answers['roles'], true)) continue;
        [$min, $max] = $phase['weeks'];
        $from = (int)ceil($min * (10 + $allowance) / 10);
        $to = (int)ceil($max * (10 + 2 * $allowance) / 10);
        $lines[] = $phase['label'] . ' — ' . $from . '–' . $to . ' нед.';
    }
    $lines[] = $matrix['estimateNote'];
    $lines[] = 'Имя — ' . $name;
    $lines[] = 'Контакт — ' . $contact;
    $lines[] = 'Согласие получено — ' . gmdate('c', $now);
    if ($comment !== '') $lines[] = "Комментарий\n" . preg_replace('/^/m', '  ', $comment);
    return [200, implode("\n", $lines)];
}

// File locking serializes updates between PHP workers. Shards keep the file count bounded.
function scopeReserve(array $cfg, string $ip, int $now): bool {
    $id = hash_hmac('sha256', inet_pton($ip), $cfg['SCOPE_SIGNING_KEY']);
    $path = $cfg['SCOPE_STATE_DIR'] . '/scope-' . substr($id, 0, 2) . '.json';
    $fp = fopen($path, 'c+');
    if (!$fp) throw new RuntimeException();
    try {
        if (!flock($fp, LOCK_EX)) throw new RuntimeException();
        $raw = stream_get_contents($fp);
        $entries = $raw === '' ? [] : json_decode($raw, true, 8, JSON_THROW_ON_ERROR);
        foreach ($entries as $hash => $times) {
            $entries[$hash] = array_values(array_filter($times, fn ($t) => $t > $now - 900));
            if (!$entries[$hash]) unset($entries[$hash]);
        }
        if (count($entries[$id] ?? []) >= 3) return false;
        $entries[$id][] = $now;
        $bytes = json_encode($entries, JSON_THROW_ON_ERROR);
        if (!rewind($fp) || !ftruncate($fp, 0) || fwrite($fp, $bytes) !== strlen($bytes) || !fflush($fp)) {
            throw new RuntimeException();
        }
        return true;
    } finally { fclose($fp); }
}

function scopeTelegram(array $cfg, string $message): bool {
    if (!function_exists('curl_init')) return false;
    $curl = curl_init('https://api.telegram.org/bot' . $cfg['SCOPE_BOT_TOKEN'] . '/sendMessage');
    if (!$curl) return false;
    curl_setopt_array($curl, [
        CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_CONNECTTIMEOUT => 3, CURLOPT_TIMEOUT => 8, CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2, CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode(['chat_id' => $cfg['SCOPE_CHAT_ID'], 'text' => $message,
            'link_preview_options' => ['is_disabled' => true]], JSON_THROW_ON_ERROR)
    ]);
    $raw = curl_exec($curl);
    $status = curl_getinfo($curl, CURLINFO_HTTP_CODE);
    curl_close($curl);
    return $status === 200 && is_string($raw) && (json_decode($raw, true)['ok'] ?? false) === true;
}

function scopeMail(array $cfg, string $message): bool {
    if (!function_exists('mail')) return false;
    return mail($cfg['SCOPE_EMAIL_TO'], 'ALI PROJECT / Scope request',
        chunk_split(base64_encode($message)), [
            'From' => $cfg['SCOPE_EMAIL_FROM'], 'MIME-Version' => '1.0',
            'Content-Type' => 'text/plain; charset=UTF-8', 'Content-Transfer-Encoding' => 'base64'
        ]);
}
