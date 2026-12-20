"""Run from backend with the project's venv. Writes a summary outside the repo."""
import os
import sys
import subprocess
import smtplib
import tempfile
import unittest
import secrets
from pathlib import Path
from datetime import datetime, timezone


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def run_tests():
    root = Path.cwd()
    if not (root / "tests/integration/db_setup.py").is_file():
        sys.exit("Run from the backend directory.")
    sha = git("rev-parse","HEAD")
    filename = Path(tempfile.gettempdir()) / (
        "s07-" + sha[:10] + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".txt")
    print("Evidence:", filename)
    def log(line):
        print(line,flush=True)
        with filename.open("a",encoding="utf-8") as out:
            print(line,file=out)
    log("Branch " + os.environ["S07_LABEL"] + " SHA " + sha)
    log("Command python run_s07_regression.py | isolated backend")
    dirty = git("status","--porcelain")
    log("Working tree " + ("dirty" if dirty else "clean"))
    if dirty:
        sys.exit("Baseline requires a clean checkout. Use a separate git worktree. No files changed.")
    os.environ["EMAIL_ENABLED"] = "false"
    def blocked(*args, **kwargs):
        raise RuntimeError("SMTP blocked during S07")
    smtplib.SMTP.connect = blocked
    smtplib.SMTP_SSL.connect = blocked
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    url = os.environ.get("DATABASE_URL")
    if not url or make_url(url).database != "academic_platform_test" or make_url(url).get_backend_name() != "postgresql":
        sys.exit("Expected a PostgreSQL academic_platform_test URL in backend/.env.test")
    os.environ["DATABASE_URL"] = url
    # The integration helper reads a file directly. Only write the test URL.
    from dotenv import set_key
    config = root/".env.test"
    if config.exists() or config.is_symlink():
        sys.exit("Unexpected tracked .env.test. Stopping.")
    config.touch(mode=0o600, exist_ok=False)
    set_key(str(config), "DATABASE_URL", url)
    if dotenv_values(config).get("DATABASE_URL") != url:
        sys.exit("Test URL round-trip failed")
    sys.path[:0] = [str(root), str(root/"tests/integration")]
    from app.core.config import settings
    if settings.EMAIL_ENABLED or settings.DATABASE_URL != url:
        sys.exit("Test settings mismatch")
    from db_setup import verify_test_database, test_engine
    from sqlalchemy import text
    db = verify_test_database()
    heads = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    with test_engine.connect() as conn:
        actual = conn.execute(text("select version_num from alembic_version")).scalars().all()
    log(f"Database {db} | database revision {actual} | code heads {heads} | SMTP disabled")
    if sorted(actual) != sorted(heads):
        sys.exit("Migration mismatch. No migrations applied.")
    from collections import Counter
    counts = Counter()
    ok = True
    for folder in ("tests","tests/integration"):
        log(f"unittest discover -s {folder} -p test_*.py (integration separated)")
        loader = unittest.TestLoader()
        suite = loader.discover(folder,pattern="test_*.py")
        def flatten(items):
            for item in items:
                if isinstance(item,unittest.TestSuite):
                    yield from flatten(item)
                else:
                    yield item
        if folder == "tests":
            suite = unittest.TestSuite(t for t in flatten(suite) if not t.id().startswith("integration."))
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        stats = dict(run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                     skipped=len(result.skipped),expected_failures=len(result.expectedFailures),
                     unexpected_successes=len(result.unexpectedSuccesses))
        log(folder+" "+str(stats))
        counts.update(stats)
        for t,_ in result.failures + result.errors + result.skipped:
            log("Review "+t.id())
        ok = ok and result.wasSuccessful() and result.testsRun>0
    log("Total "+str(dict(counts)))

    return 0 if ok else 1


def check_head():
    """Test the committed revision without touching the developer's local files."""
    from dotenv import dotenv_values

    if not Path("tests/integration/db_setup.py").is_file():
        sys.exit("Start in your existing backend folder.")
    url = dotenv_values(".env.test").get("DATABASE_URL")
    if not url:
        sys.exit("Missing DATABASE_URL in backend/.env.test")
    sha = git("rev-parse", "HEAD")
    label = git("branch", "--show-current") or "detached"
    if git("status", "--porcelain", "--untracked-files=no"):
        print("Warning: local tracked edits are excluded. Testing committed HEAD only.")
    env = os.environ.copy()
    for key in ("PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                "GOOGLE_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "OPENAI_API_KEY", "HF_TOKEN"):
        env.pop(key, None)
    env.update(DATABASE_URL=url, SECRET_KEY=secrets.token_hex(32),
               EMAIL_ENABLED="false", PYTHONDONTWRITEBYTECODE="1",
               S07_LABEL=label, S07_SHA=sha)
    folder = Path(tempfile.mkdtemp(prefix="s07-"))
    tree = folder / "src"
    git("worktree", "add", "--detach", str(tree), sha)
    backend = tree / "backend"
    cfg = backend / ".env.test"
    if cfg.exists() or cfg.is_symlink():
        sys.exit("Unexpected tracked .env.test. No files replaced.")
    try:
        status = subprocess.call(
            [sys.executable, "run_s07_regression.py", "--child"],
            cwd=backend, env=env,
        )
    finally:
        cfg.unlink(missing_ok=True)
        cleanup = subprocess.run(["git", "worktree", "remove", str(tree)])
        if cleanup.returncode:
            print("Temporary worktree retained for inspection:", tree)
        else:
            folder.rmdir()
    if status:
        sys.exit("Regression failed. Review the first failure and evidence summary.")
    print("Both suites passed for", sha)


if __name__ == "__main__":
    if sys.argv[1:] == ["--child"] and os.environ.get("S07_SHA") == git("rev-parse", "HEAD"):
        sys.exit(run_tests())
    if sys.argv[1:]:
        sys.exit("Run without arguments.")
    check_head()
