<?php
/**
 * ALIProject: dynamic Open Graph preview for EXISTING index.html routes.
 * No new public pages, no changes to CSS or JavaScript.
 * Original index.html is read from disk and returned with adjusted social tags.
 * Requirements: PHP 7.4+, Apache mod_rewrite, AllowOverride FileInfo.
 */
declare(strict_types=1);
$indexPath = __DIR__ . '/index.html';
if (!is_file($indexPath) || !is_readable($indexPath)) {
    http_response_code(500);
    header('Content-Type: text/plain; charset=UTF-8');
    echo 'ALIProject: index.html not found';
    exit;
}
$programs = [
    1 => ["title" => "Автоматизированный мониторинг гидроузла", "image" => "images/objects/federal-program-01.jpg"],
    2 => ["title" => "Система экстренного оповещения населения", "image" => "images/objects/federal-program-02.jpg"],
    3 => ["title" => "ГИС мониторинга и прогнозирования рисков", "image" => "images/objects/federal-program-03.jpg"],
    4 => ["title" => "Лазерная система озонобезопасности", "image" => "images/objects/federal-program-04.jpg"],
    5 => ["title" => "Мобильный комплекс спутниковой связи", "image" => "images/objects/federal-program-05.jpg"],
    6 => ["title" => "Интеллектуальное управление освещением растений", "image" => "images/objects/federal-program-06.jpg"],
    7 => ["title" => "Радиационно-химический мониторинг", "image" => "images/objects/federal-program-07.jpg"],
    8 => ["title" => "Контроль АХОВ и метеоусловий", "image" => "images/objects/federal-program-08.jpg"],
    9 => ["title" => "Сейсмический и гидрологический мониторинг", "image" => "images/objects/federal-program-09.jpg"],
    10 => ["title" => "Опытная зона мониторинга опасных природных процессов", "image" => "images/objects/federal-program-10.jpg"],
    11 => ["title" => "Электроника, телеметрия и лазерные системы", "image" => "images/objects/federal-program-11.jpg"],
    12 => ["title" => "Беспилотная авиация", "image" => "images/objects/federal-program-12.jpg"],
    13 => ["title" => "Научно-исследовательская и опытно-конструкторская работа", "image" => "images/objects/federal-program-13.jpg"],
    14 => ["title" => "Комплекс безопасности жизнедеятельности «Безопасный город»", "image" => "images/objects/federal-program-14.jpg"],
    15 => ["title" => "Форум инновационных технологий InfoSpace", "image" => "images/objects/federal-program-15.jpg"],
    16 => ["title" => "Саммит деловых кругов «Сильная Россия»", "image" => "images/objects/federal-program-16.jpg"],
    17 => ["title" => "Отраслевые решения: мониторинг ГЭС и трубопроводов", "image" => "images/objects/federal-program-17.jpg"],
    18 => ["title" => "Международные выставки и отраслевые мероприятия", "image" => "images/objects/federal-program-18.jpg"],
    19 => ["title" => "Международная аэрокосмическая система глобального мониторинга", "image" => "images/objects/federal-program-19.jpg"],
    20 => ["title" => "Национальный проект «Здоровье»", "image" => "images/objects/federal-program-20.jpg"],
];

$entry = null;
if (isset($_GET['object']) && is_string($_GET['object']) && $_GET['object'] === 'federal') {
    $entry = [
        'title' => 'Специальные программы, выставки, награды | ALIProject',
        'description' => 'Специальные программы, проекты, выставки и награды ALIProject.',
        'image' => 'images/federal-programs.jpg',
        'url' => 'https://aliproject.ru/?object=federal',
    ];
} elseif (isset($_GET['federal']) && is_string($_GET['federal']) && preg_match('/^(?:[1-9]|1[0-9]|20)$/', $_GET['federal'])) {
    $n = (int) $_GET['federal'];
    if (isset($programs[$n])) {
        $entry = [
            'title' => $programs[$n]['title'] . ' | ALIProject',
            'description' => 'Специальная программа ALIProject: ' . $programs[$n]['title'] . '.',
            'image' => $programs[$n]['image'],
            'url' => 'https://aliproject.ru/?federal=' . $n,
        ];
    }
}
$html = file_get_contents($indexPath);
if ($html === false) {
    http_response_code(500);
    exit;
}
if ($entry !== null) {
    $esc = static function (string $v): string {
        return htmlspecialchars($v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    };
    $meta = static function (string $name, string $val, string $attr = 'property') use ($esc): string {
        return '<meta ' . $attr . '="' . $esc($name) . '" content="' . $esc($val) . '">' . "\n";
    };
    $image = 'https://aliproject.ru/' . ltrim($entry['image'], '/');
    $tags = "<!-- Social share preview -->\n";
    $tags .= $meta('og:title', $entry['title']);
    $tags .= $meta('og:description', $entry['description']);
    $tags .= $meta('og:type', 'website');
    $tags .= $meta('og:url', $entry['url']);
    $tags .= $meta('og:image', $image);
    $tags .= $meta('og:image:secure_url', $image);
    $tags .= $meta('og:image:alt', $entry['title']);
    $tags .= $meta('twitter:card', 'summary_large_image', 'name');
    $tags .= $meta('twitter:title', $entry['title'], 'name');
    $tags .= $meta('twitter:description', $entry['description'], 'name');
    $tags .= $meta('twitter:image', $image, 'name');
    $pattern = '~<!-- Social share preview -->\s*.*?(?=<script type="application/ld\+json">)~s';
    $updated = preg_replace($pattern, $tags, $html, 1, $count);
    if ($updated !== null && $count === 1) {
        $html = $updated;
    } else {
        // Do not ship misleading default preview when source format changes.
        http_response_code(500);
        header('Content-Type: text/plain; charset=UTF-8');
        echo 'ALIProject: social metadata block not found';
        exit;
    }
}
header('Content-Type: text/html; charset=UTF-8');
header('X-ALIProject-OG-Preview: dynamic-v1');
echo $html;
