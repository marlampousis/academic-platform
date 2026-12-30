"""Start the existing FastAPI and Streamlit apps in a local S08 sandbox."""
import argparse
import getpass
import os
from pathlib import Path
import secrets
import subprocess
import sys
import warnings

from s07b_preflight import ROOT, TEST, require, target
from s08_demo import DEMO, accounts
from s08_inventory import HEAD

HOST = "127.0.0.1"
BASE = "http://127.0.0.1:8008/s08"
IDENTITY = {"database": DEMO, "revision": HEAD, "email_enabled": False}


def demo_url(source):
    require(target(source)[2] == TEST, "Expected local academic_platform_test in .env.test")
    return source.set(database=DEMO)


def verify(conn):
    sql = conn.exec_driver_sql
    sql("SET TRANSACTION READ ONLY")
    require(sql("SELECT current_database()").scalar_one() == DEMO, "Wrong database")
    require(sql("SELECT version_num FROM public.alembic_version").all() == [(HEAD,)],
            "Unexpected revision")
    actual = dict(sql("""
        SELECT u.email, r.code FROM public.users u JOIN public.roles r ON r.id=u.role_id
        WHERE u.is_active
    """).all())
    require(all(actual.get(p["email"]) == p["role"] for p in accounts()),
            "Expected the active S08 accounts and roles")


def backend(serve):
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url

    url = demo_url(make_url(dotenv_values(ROOT / ".env.test")["DATABASE_URL"]))
    secret = secrets.token_urlsafe(48)
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),
                      SECRET_KEY=secret, EMAIL_ENABLED="false", EMAIL_USERNAME="",
                      EMAIL_PASSWORD="", GOOGLE_API_KEY="", GEMINI_API_KEY="")
    from app.core.config import settings
    from app.core.database import engine
    require(engine.url == url and not settings.EMAIL_ENABLED and settings.SECRET_KEY == secret,
            "Demo configuration mismatch")
    with engine.connect() as conn:
        verify(conn)
    print(f"{DEMO} | {HEAD} | 29 active demo accounts | email disabled", flush=True)
    if not serve:
        return

    # Existing file storage uses paths relative to the process working directory.
    folder = Path.home() / "AcademicPlatform_S08"
    uploads = folder / "uploads"
    require(uploads.resolve() == Path.home().resolve() / folder.name / "uploads",
            "Unexpected upload destination")
    uploads.mkdir(parents=True, exist_ok=True)
    os.chdir(folder)
    import uvicorn
    from fastapi import FastAPI
    from app.main import app

    wrapper = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @wrapper.get("/s08/_identity")
    def identity():
        return IDENTITY

    from s08_admin_review import install
    install(app, engine)
    from s08_reviewer import install as install_reviewer
    install_reviewer(app, engine)
    wrapper.mount("/s08", app)
    print("S08 API", BASE, "| uploads", uploads, flush=True)
    uvicorn.run(wrapper, host=HOST, port=8008, access_log=False)


def check_client(client):
    response = client.get(BASE + "/_identity", timeout=5, allow_redirects=False)
    require(response.status_code == 200 and response.json() == IDENTITY,
            "Start the verified S08 API first")


def verify_login(client, account, password):
    response = client.post(BASE + "/auth/login", json={"email": account["email"],
                           "password": password}, timeout=15, allow_redirects=False)
    require(response.status_code == 200, "Login failed for " + account["email"])
    token = response.json()["access_token"]
    me = client.get(BASE + "/users/me", headers={"Authorization": "Bearer " + token},
                    timeout=10, allow_redirects=False)
    require(me.status_code == 200, "Could not read the authenticated profile")
    profile = me.json()
    require(profile["email"] == account["email"] and profile["role"]["code"] == account["role"],
            "Unexpected account or role")


def client_mode(mode):
    import requests
    with requests.Session() as client:
        client.trust_env = False
        check_client(client)
        if mode == "logins":
            require(sys.stdin.isatty(), "Use a terminal for hidden passwords")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                for role in ("SUPER_ADMIN", "REVIEWER", "CANDIDATE"):
                    group = [p for p in accounts() if p["role"] == role]
                    password = getpass.getpass(f"Existing S08 {role} password: ")
                    for person in group:
                        verify_login(client, person, password)
                    print(role, len(group), "HTTP logins verified")
            return

    env = dict(os.environ, ACADEMIC_S08_UI="1", EMAIL_ENABLED="false",
               NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    raise SystemExit(subprocess.call([
        sys.executable, "-m", "streamlit", "run", str(ROOT / "demo" / "app.py"),
        "--server.address=127.0.0.1", "--server.port=8508", "--server.headless=true",
        "--browser.gatherUsageStats=false",
    ], cwd=ROOT, env=env))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "api", "logins", "ui"))
    mode = parser.parse_args().mode
    try:
        if mode in ("api", "check"):
            backend(mode == "api")
        else:
            client_mode(mode)
    except Exception as exc:
        code = getattr(getattr(exc, "orig", None), "pgcode", None)
        raise SystemExit(f"STOP - {type(exc).__name__} SQLSTATE {code}. Check S08 setup.") from None
