# Social Network Backend (FastAPI + SQLite)

## 1. Install Python
Python 3.10 or newer is recommended.

## 2. Install packages
Open Terminal / CMD inside this folder and run:

```bash
python -m venv venv
```

Windows:
```bash
venv\\Scripts\\activate
```

Mac/Linux:
```bash
source venv/bin/activate
```

Then:
```bash
pip install -r requirements.txt
```

## 3. Run the backend
```bash
uvicorn main:app --reload
```

Open:
- API home: http://127.0.0.1:8000
- Interactive API testing: http://127.0.0.1:8000/docs

SQLite database `social_network.db` is created automatically on first run.
Uploaded media is stored in `uploads/images` and `uploads/videos`.

## Main API routes

| Method | Route | Purpose |
|---|---|---|
| POST | `/auth/register` | Register user (JSON) |
| POST | `/auth/login` | Login (form fields: username, password) |
| GET | `/auth/me` | Current user (Bearer token) |
| PATCH | `/users/me` | Update own profile |
| GET | `/users/{username}` | View profile |
| POST | `/posts` | Create post (multipart form: caption + optional image OR video) |
| GET | `/posts` | Public news feed |
| GET | `/feed` | Personalized feed (Bearer token) |
| GET | `/posts/{post_id}` | Get one post |
| DELETE | `/posts/{post_id}` | Delete own post |
| POST | `/posts/{post_id}/like` | Like post |
| DELETE | `/posts/{post_id}/like` | Unlike post |
| POST | `/posts/{post_id}/comments` | Add comment (JSON: `{"text":"..."}`) |
| GET | `/posts/{post_id}/comments` | List comments |
| DELETE | `/comments/{comment_id}` | Delete own comment or comment on own post |
| POST | `/posts/{post_id}/share` | Share post |
| GET | `/users/{username}/posts` | List user's posts |

## Login / authorization
After login, copy `access_token` from the response. For protected routes, use Swagger's **Authorize** button and enter:

`Bearer YOUR_ACCESS_TOKEN`

The frontend should send this header:
`Authorization: Bearer YOUR_ACCESS_TOKEN`

## Important before public deployment
- Set a long random `SECRET_KEY` environment variable. The default is for local testing only.
- Replace `allow_origins=["*"]` with the exact frontend domain.
- Add HTTPS, rate limiting, backups, moderation, and cloud/object storage for media.
- SQLite is suitable for learning and early prototypes; for a large public social network, migrate to PostgreSQL.
- Upload limit is 100 MB per file. File extensions and MIME types are checked, but production systems should additionally inspect file contents.
