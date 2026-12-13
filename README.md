# SmartRecipe

Кросплатформна інтелектуальна система рекомендації рецептів на основі наявних інгредієнтів та дієтичних обмежень.

Курсова робота студента групи ФеІ-32с Алієва Я. А. (Львівський національний університет імені Івана Франка, кафедра системного проектування, науковий керівник — доц. Мисюк Р. В.), 2026 р.

Репозиторій: https://github.com/Yagub007/SmartRecipe

## Опис

SmartRecipe — мобільний застосунок для iOS та Android (Expo / React Native) із серверною частиною на Django REST Framework і PostgreSQL. Користувач веде віртуальну кухню (продукти з кількістю й терміном придатності), задає дієти, непереносимості, алергії та виключені продукти й описує бажану страву українською мовою, наприклад: «Хочу щось ситне на вечерю без молочних продуктів, до 30 хвилин».

Рецепти добираються в три кроки:

1. Детермінований шар дієтичної безпеки (`backend/apps/catalog/dietary.py`) відкидає рецепти, що порушують обмеження. Рішення ухвалюється лише за явними зв’язками «інгредієнт → алерген» і «інгредієнт → походження».
2. Пояснювана формула оцінювання (`backend/apps/recommendations/scoring.py`) рахує базову оцінку S з компонент «відповідність запиту», «наявність продуктів», «час», «історія», «свіжість».
3. Моделі машинного навчання (scikit-learn, працюють на сервері без зовнішніх API) розуміють запит (TF-IDF + логістична регресія) і впорядковують рецепти (градієнтний бустинг дерев). Пояснення формуються з внесків ознак.

Додатково: схожі рецепти (TF-IDF + косинусна подібність), безпечні заміни інгредієнтів, тижневий план харчування зі зведеним списком покупок, обране, історія запитів, сторінка «Аналітика ML».

## Технології

| Частина | Технології |
|---|---|
| Сервер | Python 3.12+, Django 5.2, Django REST Framework 3.18, SimpleJWT, PostgreSQL 14+, Pydantic |
| Машинне навчання | scikit-learn 1.9, NumPy, SciPy, joblib |
| Мобільний застосунок | Expo SDK 58, React Native 0.88, TypeScript, Expo Router, TanStack Query, React Hook Form + Zod, expo-secure-store |
| Тестування | pytest, pytest-django (222 тести), TypeScript compiler, ESLint |

## Структура проєкту

```
SmartRecipe/
├── README.md               цей файл
├── README.en.md            англомовна версія інструкції
├── docs/ARCHITECTURE.md    технічний опис: архітектура, модель даних, формули, метрики
├── backend/                серверна частина (Django)
│   ├── apps/accounts       користувачі, JWT, обмеження, виключені продукти
│   ├── apps/catalog        інгредієнти, рецепти, алергени, заміни, dietary.py
│   ├── apps/pantry         віртуальна кухня, список покупок
│   ├── apps/recommendations розбір запиту, оцінювання, конвеєр, пакет ml/
│   ├── apps/planner        тижневий план харчування
│   ├── config/settings     налаштування dev / prod / test
│   ├── ml_artifacts/       натреновані моделі (smartrecipe_ml_v2.joblib + метрики)
│   └── tests/              автоматизовані тести
└── mobile/                 мобільний застосунок (Expo / React Native)
    └── src/                екрани (src/app), компоненти, API-клієнт, тема
```

## Вимоги

- macOS, Linux або Windows;
- Python 3.12 або новіший;
- PostgreSQL 14 або новіший (локально або через Docker);
- Node.js 22.13 або новіший і npm;
- для запуску на телефоні — застосунок Expo Go (SDK 58) на iPhone або Android у тій самій мережі Wi-Fi, що й комп’ютер.

## Встановлення та запуск

### 1. Серверна частина

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

У файлі `.env` вкажіть рядок підключення до бази даних `DATABASE_URL`. Базу даних можна запустити через Docker:

```bash
docker compose up -d
```

або створити локально:

```bash
createdb smartrecipe
```

Далі створіть таблиці, заповніть каталог (63 інгредієнти, 11 обмежень, 31 рецепт, 67 замін, демо-користувач), за потреби перенавчіть моделі та запустіть сервер:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_data --demo-user
.venv/bin/python manage.py train_models
.venv/bin/python manage.py runserver 0.0.0.0:8000
```

Демо-користувач: `demo@smartrecipe.local`, пароль `SmartRecipe2026!`. Панель адміністратора доступна за адресою http://localhost:8000/admin/ після команди `manage.py createsuperuser`.

Натреновані моделі вже додано в `backend/ml_artifacts/`, тому крок `train_models` можна пропустити. Повне навчання триває близько 5 хвилин; швидкий режим — `train_models --quick`.

### 2. Мобільний застосунок

```bash
cd mobile
npm install
cp .env.example .env
npx expo start
```

У файлі `mobile/.env` вкажіть адресу сервера, доступну з телефону (IP-адресу комп’ютера в локальній мережі, не localhost), наприклад `EXPO_PUBLIC_API_URL=http://192.168.0.101:8000/api`. IP-адресу на macOS можна дізнатися командою `ipconfig getifaddr en0`. Відскануйте QR-код камерою телефону, щоб відкрити застосунок в Expo Go. Вебверсія не підтримується.

## Змінні середовища

| Змінна | Призначення |
|---|---|
| `DATABASE_URL` | рядок підключення до PostgreSQL |
| `DJANGO_SECRET_KEY` | секретний ключ Django (обов’язково змінити в продакшені) |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` локально, `config.settings.prod` у продакшені |
| `LLM_PROVIDER` | `local` — моделі SmartRecipe (типово), `openai` — необов’язковий зовнішній провайдер, `mock` — демо-режим, `none` — лише детермінований алгоритм |
| `ML_MODEL_PATH` | шлях до файлу моделі, типово `ml_artifacts/smartrecipe_ml_v2.joblib` |
| `ML_RANK_BLEND` | вага моделі ранжування в остаточній оцінці, типово 0.5 |
| `ML_INTENT_THRESHOLD` | поріг імовірності класифікатора запитів, типово 0.5 |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | лише для `LLM_PROVIDER=openai` |
| `EXPO_PUBLIC_API_URL` | (mobile/.env) адреса сервера для мобільного застосунку |

## Тестування

```bash
cd backend
.venv/bin/pytest
```

Очікуваний результат: `222 passed`. Тести не потребують ключів API і не залежать від файлу натренованої моделі.

Перевірка мобільного коду:

```bash
cd mobile
npx tsc --noEmit
npx eslint src
```

## Навчання моделей

```bash
cd backend
.venv/bin/python manage.py train_models            # повний режим: підбір гіперпараметрів, ~5 хв
.venv/bin/python manage.py train_models --quick    # швидкий режим, ~10 с
```

Команда друкує таблиці метрик і записує `ml_artifacts/smartrecipe_ml_v2.joblib` та `smartrecipe_ml_v2.metrics.json`. Набір Food.com (Kaggle) не постачається з проєктом; якщо покласти файли `RAW_recipes.csv` і `RAW_interactions.csv` у `backend/ml_data/foodcom/`, команда автоматично додасть навчання та оцінку на реальних користувачах.

## Основні кінцеві точки API

Усі шляхи мають префікс `/api/` і, крім входу та реєстрації, потребують заголовка `Authorization: Bearer <access-токен>`.

| Метод | Шлях | Призначення |
|---|---|---|
| POST | `auth/register/`, `auth/login/`, `auth/refresh/` | реєстрація, вхід, оновлення токена |
| GET, PUT | `users/restrictions/` | дієтичні обмеження |
| GET, POST | `pantry/` | віртуальна кухня |
| GET | `recipes/`, `recipes/{id}/` | каталог рецептів |
| GET | `recipes/{id}/similar/`, `recipes/{id}/substitutions/` | схожі рецепти, безпечні заміни |
| POST | `recommendations/` | підбір рецептів за запитом |
| GET | `recommendations/ml-metrics/` | метрики моделей |
| GET, POST | `meal-plan/`, `meal-plan/generate/`, `meal-plan/shopping-list/` | план харчування і список покупок |

Повний перелік — у `docs/ARCHITECTURE.md`, розділ 8.

## Обмеження

- Каталог невеликий і кураторський (31 рецепт); дані про алергени змодельовано для типових продуктів, перероблені продукти позначено як «не перевірено».
- Модель ранжування навчено на симульованих взаємодіях, бо реальних журналів використання ще немає.
- Застосунок не замінює консультацію лікаря: людям з алергією слід завжди перевіряти склад продуктів.
