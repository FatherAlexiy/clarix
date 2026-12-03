# Clarix

[![CI](https://github.com/FatherAlexiy/clarix/actions/workflows/ci.yml/badge.svg)](https://github.com/FatherAlexiy/clarix/actions/workflows/ci.yml)

Clarix - умный блокнот с ИИ-обработкой заметок: автоматически генерирует саммари, теги с эмоциональной окраской и векторные эмбеддинги для семантического поиска. Работает на Django + Channels (WebSocket) + Celery + Groq LLM.

---

## Как запустить локально

### Вариант 1 — Docker (рекомендуется)

```bash
# 1. Клонировать репозиторий
git clone https://github.com/FatherAlexiy/clarix.git
cd clarix

# 2. Создать .env из примера и заполнить переменные
cp .env.example .env

# 3. Запустить все сервисы
docker-compose up --build
```

Приложение будет доступно на `http://localhost:8000`

---

### Вариант 2 — Без Docker

**Требования:** Python 3.12, PostgreSQL 16 с расширением pgvector, Redis

#### Linux / macOS

```bash
# 1. Создать и активировать виртуальное окружение
python -m venv venv
source venv/bin/activate

# 2. Установить зависимости
pip install -r requirements.txt

# 3. Создать .env из примера и заполнить переменные
cp .env.example .env

# 4. Запустить PostgreSQL и Redis (например, через Docker)
docker-compose up -d db redis

# 5. Применить миграции
python manage.py migrate

# 6. Запустить сервер (в отдельном терминале)
daphne -p 8000 config.asgi:application

# 7. Запустить Celery (в отдельном терминале)
celery -A config worker --loglevel=info --pool=threads --concurrency=4

# 8. Запустить beat-планировщик (в отдельном терминале)
celery -A config beat --loglevel=info
```

#### Windows

```powershell
# 1. Создать и активировать виртуальное окружение
python -m venv venv
venv\Scripts\activate

# 2. Установить зависимости
pip install -r requirements.txt

# 3. Создать .env из примера и заполнить переменные
copy .env.example .env

# 4. Запустить PostgreSQL и Redis (например, через Docker)
docker-compose up -d db redis

# 5. Redis через WSL, если он установлен там
wsl sudo service redis-server start

# Далее — те же команды, что и в bash:
# python manage.py migrate
# daphne -p 8000 config.asgi:application
# celery -A config worker --loglevel=info --pool=threads --concurrency=4
# celery -A config beat --loglevel=info
```

#### Сборка без CUDA (CPU-only, экономит ~2 ГБ)

`requirements.txt` тянет CUDA-сборку PyTorch. На машине без GPU ставьте CPU-вариант:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
grep -v '^torch==' requirements.txt > /tmp/req.txt
pip install -r /tmp/req.txt
```

---

## Тесты

### Backend (pytest)

Нужны PostgreSQL (pgvector) и Redis; переменные окружения — как для запуска:

```bash
export SECRET_KEY=dev-secret-key
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/clarix_test
export REDIS_URL=redis://localhost:6379/0
export GROQ_API_KEY=gsk_fake_key
export ALLOWED_HOSTS=localhost,127.0.0.1
export CORS_ALLOWED_ORIGINS=http://localhost:3000

pytest --cov=. --cov-fail-under=85
```

Порог покрытия в CI — 85% (фактически ~93%).

### Frontend (node:test)

```bash
npm test
```

### E2E (Playwright) — см. секцию ниже

---

## E2E-тесты (Playwright)

Smoke и расширенные сценарии (404 публичной ссылки, сохранение поиска при возврате,
шаринг, смена пароля, 429) против локально запущенного стека:

```bash
docker-compose up -d
npm ci
npx playwright install chromium
npm run test:e2e
```

E2E также запускается в CI (job `e2e`) против compose-стека.

---

## Переменные окружения

Скопируй `.env.example` в `.env` и заполни значения:

| Переменная | Обязательная | Описание | Пример |
|---|---|---|---|
| `SECRET_KEY` | Да | Django secret key — длинная случайная строка | `django-insecure-...` |
| `DEBUG` | Нет | Режим отладки. `False` в продакшне (дефолт в `.env.example`) | `False` |
| `DATABASE_URL` | Да | Строка подключения к PostgreSQL | `postgresql://user:pass@localhost:5432/clarix` |
| `ALLOWED_HOSTS` | Да | Список разрешённых хостов через запятую | `localhost,127.0.0.1` |
| `CORS_ALLOWED_ORIGINS` | Нет | Разрешённые origins для CORS | `http://localhost:3000` |
| `REDIS_URL` | Да | URL подключения к Redis | `redis://localhost:6379/0` |
| `GROQ_API_KEY` | Да | API ключ Groq для LLM | `gsk_...` |
| `GROQ_MODEL` | Нет | Модель Groq для генерации | `openai/gpt-oss-120b` |
| `GROQ_MAX_TOKENS` | Нет | Лимит токенов ответа LLM (запас под саммари до 2000 символов) | `1024` |
| `GROQ_MAX_CONCURRENT` / `GROQ_QUEUE_TIMEOUT` | Нет | Одновременных запросов к Groq (семафор воркера) / ожидание слота, сек | `2` / `20` |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Нет | Данные БД для docker-compose | `clarix` / `postgres` / `postgres` |
| `FRONTEND_URL` | Да (prod) | Публичный HTTPS-домен для ссылок в письмах (сброс пароля, смена email). При localhost в production приложение предупреждает на старте | `https://app.example.com` |
| `EMAIL_BACKEND` | Нет | Почтовый бэкенд. По умолчанию SMTP; `django.core.mail.backends.console.EmailBackend` — только для локальной разработки (печать писем в stdout). Для DEBUG по умолчанию SafeConsoleEmailBackend — техстрока без ссылок и токенов | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` / `EMAIL_PORT` / `EMAIL_USE_TLS` | Нет | SMTP для писем сброса пароля | `smtp.gmail.com` / `587` / `True` |
| `EMAIL_TIMEOUT` | Нет | Таймаут SMTP-соединения, сек (чтобы отправка не висла на сетевом фейле) | `15` |
| `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` / `DEFAULT_FROM_EMAIL` | Нет | Учётка SMTP и адрес отправителя | `noreply@clarix.app` |
| `NUM_PROXIES` | Нет | Число доверенных реверс-прокси перед Django (для rate limits): `0` — прямой доступ, `1` — за nginx/traefik | `0` |
| `SECURE_HSTS_SECONDS` | Нет | Секунды HSTS в проде (0/пусто — выключено) | `31536000` |
| `SECURE_SSL_REDIRECT` | Нет | Редирект на HTTPS (включать, когда сайт уже на https) | `False` |
| `MAX_SESSIONS_PER_USER` | Нет | Лимит активных refresh-сессий на пользователя | `10` |

Получить `GROQ_API_KEY` можно бесплатно на [console.groq.com](https://console.groq.com)

---

## config.yaml — runtime-настройки

Файл `config.yaml` в корне проекта — единый источник runtime-настроек бэкенда
(читается `config/settings.py`, действует для web и celery):

| Секция | Что задаёт |
|---|---|
| `rate_limits.<group>.rate` | окно лимита в формате django-ratelimit (`5/h`, `10/15m`, `30/m`) |
| `rate_limits.<group>.message` | текст сообщения для пользователя при 429 |
| `rate_limits.<group>.retry_after` | секунды до повтора (тело ответа + HTTP-заголовок `Retry-After`) |
| `vector_search.top_k` | максимум результатов гибридного поиска (по умолчанию 10) |
| `vector_search.max_cosine_distance` | порог релевантности векторной ветки: cos-дистанция ≤ значения (0.85) |
| `vector_search.ef_search` | точность HNSW-поиска (100) |
| `vector_search.embed_timeout` | ожидание эмбеддинга запроса от Celery (10 с; деградация до FTS) |
| `vector_search.worker_ping_timeout` | ожидание ping воркера перед векторной веткой (1.5 с) |
| `vector_search.candidates` / `rrf_k` | размер ветки до слияния (50) и константа RRF (60) |
| `fts.config` | языковая конфигурация tsvector (`russian` — стемминг русских форм) |


Группы лимитов: `register`, `login`, `login_email`, `auth_refresh`, `usage`,
`password_reset`, `password_reset_email`, `password_reset_validate`,
`password_reset_confirm`, `change_password`, `email_confirm`, `note_create`,
`note_search`, `public_note`, `admin_login`, `default`.

### OpenAPI

Схема API: `GET /api/schema/` (OpenAPI 3), интерактивная документация:
`/api/schema/swagger-ui/`. Версионирование — через заголовок `Accept: application/json; version=v1`
(без заголовка используется дефолтная `v1`).

Гибридный поиск (`/api/notes/search/`) фильтруется по контексту: активный поиск
возвращает только неархивированные заметки, `?archived=true` — только архивные.

### Тюнинг векторного поиска (vector_search)

- `top_k` (10) — сколько результатов возвращает `/api/notes/search/`. Больше —
  шире выдача, но дольше сериализация и больше трафика.
- `max_cosine_distance` (0.85) — порог релевантности векторной ветки:
  0 = идентичные тексты, 2 = противоположные. Меньше — строже (только близкие по
  смыслу), больше — шире (но шумнее). 0.85 допускает синонимы и близкие понятия
- `embed_timeout` (10) — секунды ожидания эмбеддинга запроса от Celery-воркера.
  Перед ожиданием делается быстрый ping воркера (`worker_ping_timeout`, 1.5 с):
  если воркера нет — поиск сразу деградирует до FTS, без ожидания таймаута.
- `candidates` (50) — сколько кандидатов даёт каждая ветка (FTS и вектор) перед
  RRF-слиянием. Больше — качественнее слияние, дороже запрос.
- `rrf_k` (60) — константа Reciprocal Rank Fusion: чем меньше, тем сильнее верхние
  позиции каждой ветки «толкают» заметку вверх. 60 — нейтральный стандарт;
  30–40 смещает приоритет к топу FTS.
- `ef_search` (100) — точность HNSW-индекса pgvector: выше — точнее и медленнее.

`config.yaml` читается при старте web/celery — после правки перезапустите
соответствующие сервисы (`docker compose restart web celery`).

---

## Проверка кода

```bash
ruff check .          # backend lint (и шаг в CI)
ruff format --check . # формат (и шаг в CI)
npm run lint          # frontend lint (eslint, и шаг в CI)
npm test              # frontend unit-тесты (node:test)
```

В CI также работают: `pip-audit` + `npm audit` (уязвимости зависимостей), CodeQL,
`manage.py check` + `makemigrations --check` (конфиг и миграции), сборка Docker-образа
и E2E против compose-стека.

---

## Лицензия

Проект распространяется по лицензии MIT — см. [LICENSE](LICENSE).

---

## Стек

- **Backend:** Django 5.2, Django REST Framework, SimpleJWT (httpOnly cookies), whitenoise (статика в проде)
- **Realtime:** Django Channels, Daphne (ASGI), WebSocket с ping/pong-keepalive
- **AI:** Groq LLM (саммари и теги), sentence-transformers (эмбеддинги)
- **БД:** PostgreSQL + pgvector (векторный поиск)
- **Очереди:** Celery + Redis
- **Контейнеризация:** Docker + docker-compose
