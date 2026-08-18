from django.contrib.auth import login as auth_login, authenticate
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.conf import settings
from django.contrib.auth.decorators import login_required
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
import requests
import secrets


def login(request):
    if request.user.is_authenticated:
        return redirect("slide_builder")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")

        user = authenticate(request, username=email, password=password)

        if user is None:
            return render(
                request,
                "login.html",
                {"error": "Invalid email or password."},
                status=400,
            )

        auth_login(request, user)
        return redirect("slide_builder")

    return render(request, "login.html")


def signup(request):
    if request.user.is_authenticated:
        return redirect("slide_builder")

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")

        if not first_name or not email or not password:
            return render(request, "signup.html",
                          {"error": "First name, email, and password are required."},
                          status=400)

        if len(password) < 8:
            return render(request, "signup.html",
                          {"error": "Password must be at least 8 characters long."},
                          status=400)

        if User.objects.filter(username=email).exists() or User.objects.filter(email=email).exists():
            return render(request, "signup.html",
                          {"error": "An account with this email already exists. Please sign in instead."},
                          status=400)

        user = User.objects.create_user(
            username=email,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("slide_builder")

    return render(request, "signup.html")


def google_login(request):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return HttpResponse(
            "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID and "
            "GOOGLE_CLIENT_SECRET in your environment.", status=503
        )

    state = secrets.token_urlsafe(32)
    request.session["google_oauth_state"] = state
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    query = requests.Request("GET", "https://accounts.google.com/o/oauth2/v2/auth", params=params).prepare().url
    return redirect(query)


def google_callback(request):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return HttpResponse("Google Sign-In is not configured.", status=503)

    state = request.GET.get("state")
    expected_state = request.session.pop("google_oauth_state", None)
    if not state or not expected_state or state != expected_state:
        return HttpResponse("Invalid OAuth state. Please try again.", status=400)

    code = request.GET.get("code")
    if not code:
        error = request.GET.get("error", "Google sign-in was cancelled.")
        return HttpResponse(error, status=400)

    token_response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    if not token_response.ok:
        return HttpResponse("Google token exchange failed.", status=400)

    token_data = token_response.json()
    try:
        idinfo = id_token.verify_oauth2_token(
            token_data["id_token"], google_requests.Request(), settings.GOOGLE_CLIENT_ID
        )
    except Exception:
        return HttpResponse("Could not verify your Google account.", status=400)

    email = idinfo.get("email")
    if not email or not idinfo.get("email_verified"):
        return HttpResponse("A verified Google email is required.", status=400)

    user, created = User.objects.get_or_create(
        username=email,
        defaults={
            "email": email,
            "first_name": idinfo.get("given_name", ""),
            "last_name": idinfo.get("family_name", ""),
        },
    )
    if not created:
        changed = False
        for field, value in (
            ("email", email),
            ("first_name", idinfo.get("given_name", "")),
            ("last_name", idinfo.get("family_name", "")),
        ):
            if value and getattr(user, field) != value:
                setattr(user, field, value)
                changed = True
        if changed:
            user.save(update_fields=["email", "first_name", "last_name"])

    auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("slide_builder")


def logout(request):
    from django.contrib.auth import logout as auth_logout
    auth_logout(request)
    return redirect("login")
