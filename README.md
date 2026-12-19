# EventHub Backend – DTI412 Midterm Practical

REST API for a tech-conference platform built with **Django 5.x + Django REST Framework**.

| Feature | Where |
|---|---|
| Email login (custom user, no username) | `accounts/models.py`, `accounts/managers.py` |
| Token auth: register / login / logout / me | `accounts/views.py`, `accounts/urls.py` |
| Models: Category, Event, Registration | `events/models.py` |
| N+1 fix (custom manager) | `EventQuerySet.with_related()/catalog()` in `events/models.py` |
| Q object query (price < 50 OR slug `webdev`) | `EventQuerySet.affordable_or_webdev()` |
| F expression query (registered > max_capacity) | `EventQuerySet.over_capacity()` |
| DRF CRUD + filtering + permissions | `events/views.py`, `events/serializers.py`, `events/permissions.py` |
| Tests | `accounts/tests.py`, `events/tests.py` |

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python manage.py makemigrations accounts events   # create migrations (accounts FIRST matters)
python manage.py migrate
python manage.py seed_events                      # demo data
python manage.py runserver
```

Demo logins (after `seed_events`): `organizer@eventhub.test` / `Pass12345!`,
`attendee1@eventhub.test` / `Pass12345!`, admin `admin@eventhub.test` / `Admin12345!`.

## API summary

| Method | URL | Success | Errors |
|---|---|---|---|
| POST | `/api/auth/register/` | 201 | 400 |
| POST | `/api/auth/login/` (email + password) | 200 | 400 |
| POST | `/api/auth/logout/` | 204 | 401 |
| GET/PATCH | `/api/auth/me/` | 200 | 401 |
| GET | `/api/categories/` | 200 | 404 |
| GET | `/api/events/` | 200 | 400 (bad filter) |
| POST | `/api/events/` | 201 | 400, 401, 403 |
| GET | `/api/events/{id}/` | 200 | 404 |
| PUT / PATCH | `/api/events/{id}/` | 200 | 400, 401, 403, 404 |
| DELETE | `/api/events/{id}/` | 204 | 401, 403, 404 |
| GET | `/api/events/affordable/` | 200 | – |
| GET | `/api/events/over-capacity/` | 200 | – |
| POST | `/api/events/{id}/register/` | 201 | 400, 401, 404 |
| DELETE | `/api/events/{id}/unregister/` | 204 | 404 |
| GET | `/api/events/{id}/attendees/` | 200 | 403 |

Send the token on protected routes: `Authorization: Token <token>`.

List filters: `?category=webdev&min_price=10&max_price=100&organizer=1&upcoming=true&available=true&search=django&ordering=-price&page=2`

## Useful commands

```bash
python manage.py demo_queries   # prints N+1 before/after query counts + the Q and F SQL (Task 3 screenshots)
python manage.py test           # runs the whole test suite
```
