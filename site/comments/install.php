<?php
declare(strict_types=1);
$flag=__DIR__.'/.installed';
if(is_file($flag)){ http_response_code(403); exit('Установка уже выполнена. Удалите install.php с сервера.'); }
$message=''; $ok=false;
if($_SERVER['REQUEST_METHOD']==='POST'){
    $host=trim((string)($_POST['db_host']??'localhost')) ?: 'localhost';
    $port=(int)($_POST['db_port']??3306) ?: 3306;
    $name=trim((string)($_POST['db_name']??''));
    $user=trim((string)($_POST['db_user']??''));
    $pass=(string)($_POST['db_pass']??'');
    $admin=mb_strtolower(trim((string)($_POST['admin_email']??'')));
    if(!$name||!$user||!filter_var($admin,FILTER_VALIDATE_EMAIL)) $message='Заполните базу, пользователя и ваш e-mail администратора.';
    else try{
        $pdo=new PDO("mysql:host={$host};port={$port};dbname={$name};charset=utf8mb4",$user,$pass,[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_EMULATE_PREPARES=>false]);
        $pdo->exec("CREATE TABLE IF NOT EXISTS users(
          id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
          name VARCHAR(60) NOT NULL,
          email VARCHAR(190) NOT NULL UNIQUE,
          password_hash VARCHAR(255) NOT NULL,
          is_admin TINYINT(1) NOT NULL DEFAULT 0,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci");
        $pdo->exec("CREATE TABLE IF NOT EXISTS comments(
          id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
          project_id VARCHAR(100) NOT NULL,
          user_id BIGINT UNSIGNED NULL,
          display_name VARCHAR(60) NOT NULL,
          body TEXT NOT NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          is_demo TINYINT(1) NOT NULL DEFAULT 0,
          seed_key VARCHAR(140) NULL UNIQUE,
          INDEX idx_comments_project_date(project_id,created_at),
          CONSTRAINT fk_comments_user FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci");
        $pdo->exec("CREATE TABLE IF NOT EXISTS comment_settings(
          project_id VARCHAR(100) PRIMARY KEY,
          enabled TINYINT(1) NOT NULL DEFAULT 1
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci");
        $seed=require __DIR__.'/seed.php';
        $st=$pdo->prepare('INSERT IGNORE INTO comments(project_id,user_id,display_name,body,created_at,is_demo,seed_key) VALUES(?,NULL,?,?,?,1,?)');
        foreach($seed as $project=>$items) foreach($items as $it) $st->execute([$project,$it['name'],$it['body'],$it['date'],$it['key']]);
        $cfg="<?php\nreturn ".var_export(['db_host'=>$host,'db_port'=>$port,'db_name'=>$name,'db_user'=>$user,'db_pass'=>$pass,'admin_email'=>$admin],true).";\n";
        if(file_put_contents(__DIR__.'/config.php',$cfg)===false) throw new RuntimeException('Не удалось записать comments/config.php. Проверьте права папки.');
        file_put_contents($flag,date('c'));
        $ok=true; $message='Готово. Таблицы созданы и комментарии добавлены. Теперь зарегистрируйтесь на сайте с e-mail администратора: '.htmlspecialchars($admin,ENT_QUOTES,'UTF-8').'. После этого удалите comments/install.php с сервера.';
    }catch(Throwable $e){ $message='Ошибка: '.htmlspecialchars($e->getMessage(),ENT_QUOTES,'UTF-8'); }
}
?><!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Установка комментариев</title><style>body{font-family:system-ui;background:#0b1020;color:#eef2ff;margin:0;padding:30px}.box{max-width:650px;margin:auto;background:#141a2d;border:1px solid #2b3554;border-radius:22px;padding:24px}label{display:block;margin:14px 0 6px;color:#b9c2dc}input{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #3b4668;background:#0e1426;color:white}button{margin-top:18px;padding:12px 18px;border:0;border-radius:999px;background:#fff;color:#111;font-weight:700}.msg{margin:0 0 18px;padding:12px;border-radius:12px;background:#202945}.ok{background:#123d2a}</style></head><body><div class="box"><h1>Комментарии ALI PROJECT</h1><?php if($message): ?><div class="msg <?=$ok?'ok':''?>"><?=$message?></div><?php endif; ?><?php if(!$ok): ?><form method="post" autocomplete="off"><label>Сервер MySQL</label><input name="db_host" value="localhost" required><label>Порт</label><input name="db_port" value="3306" required><label>Точное имя базы из ISPmanager</label><input name="db_name" required><label>Точное имя пользователя базы</label><input name="db_user" required><label>Пароль пользователя базы</label><input name="db_pass" type="password" required><label>Ваш e-mail администратора</label><input name="admin_email" type="email" required><button>Установить систему комментариев</button></form><?php endif; ?></div></body></html>
