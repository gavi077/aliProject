# Интеграция с Яндекс Директом

Отдельный модуль `.github/scripts/yandex_direct.py` использует стандартную библиотеку Python и API Директа v5. Он выполняет только чтение. Сайт в `site/` и workflow публикации на REG.RU не затрагиваются.

## Секрет и восстановление

Токен OAuth приложения ALIProject с правом `direct:api` должен храниться в GitHub Actions Secret репозитория `YANDEX_DIRECT_TOKEN`. Откройте GitHub → Settings → Secrets and variables → Actions → Repository secrets → New repository secret (или Update, если секрет уже есть). Имя: `YANDEX_DIRECT_TOKEN`. Вставьте токен в защищённое поле GitHub и сохраните. Не добавляйте его в файлы, команды с аргументом токена или сообщения. Для агентского аккаунта при необходимости добавьте отдельный секрет `YANDEX_DIRECT_CLIENT_LOGIN` и передайте его в workflow как переменную окружения. После сохранения запустите Actions → Yandex Direct connection check → Run workflow. Не создавайте новое OAuth-приложение при обычной ротации токена.

GitHub Secrets нельзя прочитать обратно. Если исходный токен утрачен или отозван, получите новый OAuth-токен для существующего приложения ALIProject с правом `direct:api`, обновите секрет и проверьте workflow. Если `check` возвращает ошибку доступа, проверьте статус приложения и права аккаунта в кабинете Директа.

## Команды чтения

Для локального запуска установите `YANDEX_DIRECT_TOKEN` только в окружении процесса. Не используйте shell history для ввода значения. Команды:

```sh
python3 .github/scripts/yandex_direct.py check
python3 .github/scripts/yandex_direct.py campaigns
python3 .github/scripts/yandex_direct.py adgroups
python3 .github/scripts/yandex_direct.py ads
python3 .github/scripts/yandex_direct.py keywords
python3 .github/scripts/yandex_direct.py statistics --from-date 2026-12-01 --to-date 2026-12-31
```

`statistics` читает отчёт по кампаниям с показами, кликами и стоимостью. Пустой список означает отсутствие данных в выбранном периоде. Workflow выполняет `check` еженедельно и вручную; при сбое он помечается ошибкой в Actions. Доступность других методов зависит от прав аккаунта и наличия объектов.

## Дальнейшая автоматизация

Функции чтения отделены от операций записи. Изменение кампаний, ставок и бюджетов требует отдельного модуля, явного разрешения владельца, проверки лимитов, защиты от повторного создания и ручного `workflow_dispatch`. Текущий workflow ничего не публикует и рекламу не запускает.
