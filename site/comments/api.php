<?php
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
require __DIR__ . '/db.php';

$projects = [
'case-forum-1-2','case-forum-3','case-tolstogo-1','case-tolstogo-2','case-tolstogo-3-4','case-strelka',
'case-private-houses','case-commercial-premises','case-infrastructure-landscaping','case-infrastructure-playgrounds','case-infrastructure-asphalt','case-infrastructure-fountains','case-infrastructure-alleys','case-infrastructure-restoration',
'case-engineering-electricity','case-engineering-low-current','case-engineering-ventilation-smoke','case-engineering-commercial-ventilation','case-engineering-fire-safety','case-engineering-water-pumps','case-engineering-transformer-substation','case-engineering-gasification','case-engineering-cctv-security','case-engineering-access-gates',
'federal-01','federal-02','federal-03','federal-04','federal-05','federal-06','federal-07','federal-08','federal-09'
];

function reply(array $data, int $code=200): never { http_response_code($code); echo json_encode($data, JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES); exit; }
function postv(string $key): string { return trim((string)($_POST[$key] ?? '')); }
function csrf(): void { comments_session_start(); if (!hash_equals((string)($_SESSION['csrf'] ?? ''), (string)($_POST['csrf'] ?? ''))) reply(['ok'=>false,'error'=>'Сессия устарела. Обновите страницу'],419); }
function valid_project(string $p): bool { global $projects; return in_array($p,$projects,true); }

try {
    comments_session_start();
    $pdo = comments_pdo();
    $action = (string)($_GET['action'] ?? $_POST['action'] ?? 'me');

    if ($action === 'me') {
        $u = comments_user();
        reply(['ok'=>true,'user'=>$u,'csrf'=>$_SESSION['csrf']]);
    }

    if ($action === 'list') {
        $project = trim((string)($_GET['project'] ?? ''));
        if (!valid_project($project)) reply(['ok'=>false,'error'=>'Неизвестный объект'],400);
        $set = $pdo->prepare('SELECT enabled FROM comment_settings WHERE project_id=?');
        $set->execute([$project]);
        $enabled = (bool)($set->fetchColumn() ?? 1);
        $st = $pdo->prepare('SELECT c.id,c.display_name,c.body,c.created_at,c.is_demo,c.user_id FROM comments c WHERE c.project_id=? ORDER BY c.created_at ASC,c.id ASC');
        $st->execute([$project]);
        $rows = $st->fetchAll();
        $u = comments_user();
        foreach ($rows as &$r) {
            $r['can_delete'] = $u && ((int)$u['is_admin'] === 1 || ((int)$r['user_id'] > 0 && (int)$r['user_id'] === (int)$u['id']));
            unset($r['user_id']);
        }
        reply(['ok'=>true,'comments'=>$rows,'enabled'=>$enabled,'is_admin'=>(bool)($u['is_admin'] ?? false),'has_demo'=>count(array_filter($rows,fn($x)=>(int)$x['is_demo']===1))>0]);
    }

    if ($action === 'register') {
        csrf();
        $name = postv('name'); $email = mb_strtolower(postv('email')); $pass = (string)($_POST['password'] ?? '');
        if (mb_strlen($name)<2 || mb_strlen($name)>60) reply(['ok'=>false,'error'=>'Введите имя'],422);
        if (!filter_var($email,FILTER_VALIDATE_EMAIL)) reply(['ok'=>false,'error'=>'Проверьте e-mail'],422);
        if (strlen($pass)<8) reply(['ok'=>false,'error'=>'Пароль должен быть не короче 8 символов'],422);
        $cfg = comments_config();
        $admin = (isset($cfg['admin_email']) && mb_strtolower((string)$cfg['admin_email']) === $email) ? 1 : 0;
        try {
            $st=$pdo->prepare('INSERT INTO users(name,email,password_hash,is_admin) VALUES(?,?,?,?)');
            $st->execute([$name,$email,password_hash($pass,PASSWORD_DEFAULT),$admin]);
        } catch (PDOException $e) {
            if ((int)$e->errorInfo[1]===1062) reply(['ok'=>false,'error'=>'Этот e-mail уже зарегистрирован'],409);
            throw $e;
        }
        $_SESSION['user_id']=(int)$pdo->lastInsertId();
        session_regenerate_id(true);
        reply(['ok'=>true,'user'=>comments_user()]);
    }

    if ($action === 'login') {
        csrf();
        $email=mb_strtolower(postv('email')); $pass=(string)($_POST['password'] ?? '');
        $st=$pdo->prepare('SELECT * FROM users WHERE email=? LIMIT 1'); $st->execute([$email]); $u=$st->fetch();
        if(!$u || !password_verify($pass,$u['password_hash'])) reply(['ok'=>false,'error'=>'Неверный e-mail или пароль'],401);
        $cfg=comments_config();
        if(isset($cfg['admin_email']) && mb_strtolower((string)$cfg['admin_email'])===$email && !(int)$u['is_admin']){
            $pdo->prepare('UPDATE users SET is_admin=1 WHERE id=?')->execute([(int)$u['id']]);
        }
        $_SESSION['user_id']=(int)$u['id']; session_regenerate_id(true);
        reply(['ok'=>true,'user'=>comments_user()]);
    }

    if ($action === 'logout') {
        csrf(); unset($_SESSION['user_id']); session_regenerate_id(true); reply(['ok'=>true]);
    }

    if ($action === 'add') {
        csrf(); $u=comments_user(); if(!$u) reply(['ok'=>false,'error'=>'Сначала войдите'],401);
        $project=postv('project'); $body=postv('body');
        if(!valid_project($project)) reply(['ok'=>false,'error'=>'Неизвестный объект'],400);
        $set=$pdo->prepare('SELECT enabled FROM comment_settings WHERE project_id=?'); $set->execute([$project]);
        if((int)($set->fetchColumn() ?? 1)!==1) reply(['ok'=>false,'error'=>'Комментарии для этого объекта отключены'],403);
        if(mb_strlen($body)<2 || mb_strlen($body)>1500) reply(['ok'=>false,'error'=>'Комментарий должен быть от 2 до 1500 символов'],422);
        if(isset($_SESSION['last_comment_at']) && time()-(int)$_SESSION['last_comment_at']<12) reply(['ok'=>false,'error'=>'Подождите несколько секунд перед следующим комментарием'],429);
        $st=$pdo->prepare('INSERT INTO comments(project_id,user_id,display_name,body,created_at,is_demo) VALUES(?,?,?,?,NOW(),0)');
        $st->execute([$project,(int)$u['id'],$u['name'],$body]);
        $_SESSION['last_comment_at']=time();
        reply(['ok'=>true]);
    }

    if ($action === 'delete') {
        csrf(); $u=comments_user(); if(!$u) reply(['ok'=>false,'error'=>'Сначала войдите'],401);
        $id=(int)($_POST['id'] ?? 0); if($id<1) reply(['ok'=>false,'error'=>'Некорректный комментарий'],400);
        $st=$pdo->prepare('SELECT user_id FROM comments WHERE id=?'); $st->execute([$id]); $owner=$st->fetchColumn();
        if($owner===false) reply(['ok'=>false,'error'=>'Комментарий не найден'],404);
        if(!(int)$u['is_admin'] && (int)$owner !== (int)$u['id']) reply(['ok'=>false,'error'=>'Нет доступа'],403);
        $pdo->prepare('DELETE FROM comments WHERE id=?')->execute([$id]);
        reply(['ok'=>true]);
    }

    if ($action === 'toggle') {
        csrf(); $u=comments_user(); if(!$u || !(int)$u['is_admin']) reply(['ok'=>false,'error'=>'Нет доступа'],403);
        $project=postv('project'); if(!valid_project($project)) reply(['ok'=>false,'error'=>'Неизвестный объект'],400);
        $enabled=(int)($_POST['enabled'] ?? 1) ? 1 : 0;
        $st=$pdo->prepare('INSERT INTO comment_settings(project_id,enabled) VALUES(?,?) ON DUPLICATE KEY UPDATE enabled=VALUES(enabled)');
        $st->execute([$project,$enabled]); reply(['ok'=>true,'enabled'=>(bool)$enabled]);
    }

    reply(['ok'=>false,'error'=>'Неизвестное действие'],404);
} catch (RuntimeException $e) {
    if($e->getMessage()==='COMMENTS_NOT_INSTALLED') reply(['ok'=>false,'error'=>'Система комментариев ещё не настроена','not_installed'=>true],503);
    reply(['ok'=>false,'error'=>'Ошибка конфигурации'],500);
} catch (Throwable $e) {
    error_log('comments: '.$e->getMessage());
    reply(['ok'=>false,'error'=>'Ошибка сервера'],500);
}
