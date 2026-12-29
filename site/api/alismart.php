<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'Разрешён только POST-запрос'], JSON_UNESCAPED_UNICODE);
    exit;
}

$config = require __DIR__ . '/config.php';
$apiKey = trim((string)($config['openai_api_key'] ?? ''));
$model = trim((string)($config['model'] ?? 'gpt-5-mini'));
$logFile = (string)($config['log_file'] ?? (__DIR__ . '/data/ali-smart-questions.txt'));

if ($apiKey === '' || $apiKey === 'PASTE_OPENAI_API_KEY_HERE') {
    http_response_code(503);
    echo json_encode(['error' => 'API-ключ пока не настроен в api/config.php'], JSON_UNESCAPED_UNICODE);
    exit;
}

$raw = file_get_contents('php://input');
$input = json_decode($raw ?: '', true);
$question = trim((string)($input['question'] ?? ''));

if ($question === '') {
    http_response_code(422);
    echo json_encode(['error' => 'Введите вопрос'], JSON_UNESCAPED_UNICODE);
    exit;
}
if (mb_strlen($question) > 2500) {
    http_response_code(422);
    echo json_encode(['error' => 'Вопрос слишком длинный'], JSON_UNESCAPED_UNICODE);
    exit;
}

session_start();
$now = time();
$requests = $_SESSION['ali_smart_requests'] ?? [];
$requests = array_values(array_filter($requests, fn($t) => is_int($t) && $t > $now - 60));
if (count($requests) >= 12) {
    http_response_code(429);
    echo json_encode(['error' => 'Слишком много запросов подряд. Повторите через минуту.'], JSON_UNESCAPED_UNICODE);
    exit;
}
$requests[] = $now;
$_SESSION['ali_smart_requests'] = $requests;

$systemPrompt = <<<TXT
Ты ALISMART — цифровой помощник сайта инженера и строителя Алихана Дзуева.
Отвечай на русском языке понятно, профессионально и без лишней воды.
Можно отвечать на вопросы любой тематики. В строительных и инженерных вопросах давай особенно практичные ответы: объясняй причины, риски, последовательность проверки и когда требуется проектировщик, лаборатория или очное обследование.
Если вопрос зависит от свежих данных, нормативов, цен, новостей, производителей, технологий или другой меняющейся информации, используй веб-поиск.
Не выдумывай факты. При нехватке исходных данных честно укажи, чего не хватает.
Не выдавай предварительный совет за проектное решение или заключение обследования.
Форматируй ответ короткими абзацами. Обычно достаточно 3–7 абзацев.
TXT;

$payload = [
    'model' => $model,
    'store' => false,
    'tools' => [[
        'type' => 'web_search',
        'search_context_size' => 'medium',
    ]],
    'input' => [
        [
            'role' => 'system',
            'content' => [[
                'type' => 'input_text',
                'text' => $systemPrompt,
            ]],
        ],
        [
            'role' => 'user',
            'content' => [[
                'type' => 'input_text',
                'text' => $question,
            ]],
        ],
    ],
];

$ch = curl_init('https://api.openai.com/v1/responses');
curl_setopt_array($ch, [
    CURLOPT_POST => true,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 15,
    CURLOPT_TIMEOUT => 75,
    CURLOPT_HTTPHEADER => [
        'Authorization: Bearer ' . $apiKey,
        'Content-Type: application/json',
    ],
    CURLOPT_POSTFIELDS => json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
]);

$responseBody = curl_exec($ch);
$curlError = curl_error($ch);
$status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);

if ($responseBody === false || $curlError !== '') {
    http_response_code(502);
    echo json_encode(['error' => 'Сервер не смог связаться с сервисом ответов'], JSON_UNESCAPED_UNICODE);
    exit;
}

$response = json_decode($responseBody, true);
if ($status < 200 || $status >= 300) {
    $message = (string)($response['error']['message'] ?? 'Ошибка сервиса ответов');
    error_log('ALISMART API error: ' . $message);
    http_response_code(502);
    echo json_encode(['error' => 'Сейчас не удалось получить ответ.'], JSON_UNESCAPED_UNICODE);
    exit;
}

$answer = trim((string)($response['output_text'] ?? ''));
if ($answer === '' && isset($response['output']) && is_array($response['output'])) {
    $parts = [];
    foreach ($response['output'] as $item) {
        if (!isset($item['content']) || !is_array($item['content'])) continue;
        foreach ($item['content'] as $content) {
            if (($content['type'] ?? '') === 'output_text' && isset($content['text'])) {
                $parts[] = (string)$content['text'];
            }
        }
    }
    $answer = trim(implode("\n", $parts));
}

if ($answer === '') {
    http_response_code(502);
    echo json_encode(['error' => 'Получен пустой ответ'], JSON_UNESCAPED_UNICODE);
    exit;
}

$directory = dirname($logFile);
if (!is_dir($directory)) {
    @mkdir($directory, 0750, true);
}
$record = "\n============================================================\n";
$record .= 'Дата: ' . date('Y-m-d H:i:s') . "\n";
$record .= "ВОПРОС:\n" . $question . "\n\n";
$record .= "ОТВЕТ:\n" . $answer . "\n";
@file_put_contents($logFile, $record, FILE_APPEND | LOCK_EX);

http_response_code(200);
echo json_encode(['answer' => $answer], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
