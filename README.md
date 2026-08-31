# SlideCraft AI

SlideCraft AI turns a single topic into a ready-to-use 8-slide presentation deck. Type a topic, and it generates a title, introduction, key concepts, applications, benefits, challenges, future trends, and a conclusion — each with a short definition and five presentation-ready bullet points. Decks can also be shared with a short code so anyone can view them without logging in.

**🔗 Live Demo:** [slidecraft-ai-slide-generator-2.onrender.com](https://slidecraft-ai-slide-generator-2.onrender.com/)

## Features

- **AI-generated slide content** — powered by Google's Gemini API (`gemini-2.5-flash`), producing a fixed 8-section deck structure for any topic
- **Graceful fallback** — if the Gemini call fails, a generic template deck is generated instead so the user is never left with an empty result
- **Randomized image placeholders** — 3–6 slides per deck reserve a spot for the user to drop in their own image
- **Authentication** — email/password sign up and login, plus Google OAuth sign-in
- **Slide sharing** — generated decks can be saved with a unique share code and viewed later via a shareable link
- **Dockerized deployment** — ships with a production-ready Dockerfile using Gunicorn

## Tech Stack

- **Backend:** Django 6
- **AI:** Google Gemini API (`google-genai`)
- **Auth:** Django auth + Google OAuth 2.0
- **Database:** SQLite (default; swap for PostgreSQL in production)
- **Server:** Gunicorn
- **Deployment:** Docker, tested on Render and AWS EC2

## Getting Started

### Prerequisites

- Python 3.13+
- A [Google Gemini API key](https://ai.google.dev/)
- (Optional) A Google OAuth Client ID/Secret for Google Sign-In

### Local Setup

1. Clone the repo:
```bash
   git clone <YOUR_REPO_URL>
   cd aislides
```

2. Create a virtual environment and install dependencies:
```bash
   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
```

3. Create a `.env` file in the project root:
```env
   DJANGO_SECRET_KEY=your-secret-key
   ALLOWED_HOSTS=127.0.0.1,localhost

   GOOGLE_API_KEY=your-gemini-api-key

   GOOGLE_CLIENT_ID=your-google-client-id
   GOOGLE_CLIENT_SECRET=your-google-client-secret
   GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/auth/google/callback/
```

4. Run migrations and start the server:
```bash
   python manage.py migrate
   python manage.py runserver
```

5. Visit `http://127.0.0.1:8000/`.

### Run with Docker

```bash
docker build -t slidecraft-ai .
docker run --name slidecraft-ai \
  --env-file .env \
  -p 8000:8000 \
  slidecraft-ai
```

For full production deployment steps (EC2, Nginx, HTTPS, scaling notes), see [`README_AWS_DEPLOY.md`](./README_AWS_DEPLOY.md).

## How It Works

1. A logged-in user enters a topic in the slide builder.
2. The backend sends a structured prompt to Gemini, requesting strict JSON for all 8 slides (title, 2-line definition, and 5 bullets per slide).
3. If the response is valid, it's parsed and returned to the frontend; if not, a fallback template deck is served instead so generation never fails silently.
4. Each deck randomly reserves an image placeholder on 3–6 slides for the user to personalize later.
5. Users can save a deck via a share endpoint, which generates a unique code and stores the slide JSON for later retrieval at a shareable URL.

## Security Notes

- `.env` and any `client_secret_*.json` files are git-ignored — never commit real API keys or OAuth secrets.
- Rotate any credentials that may have been exposed during development before deploying publicly.
- Use HTTPS and a production database (PostgreSQL) for any real-world, multi-user deployment.

## License

This project is licensed under the MIT License — see the [LICENSE](./LICENSE) file for details.
