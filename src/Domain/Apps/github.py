import subprocess
import os


def is_valid_git_repo(path: str) -> bool:
    """Check if the given path is a valid Git repository."""
    return os.path.exists(os.path.join(path, ".git"))


def clone_repo(repo_url: str, destination: str, token: str) -> None:
    """
    Clone repository jika belum ada, atau pull update kode terbaru jika sudah ada.
    Memastikan kode 100% terbaharui sebelum lanjut ke proses docker build.
    """
    if is_valid_git_repo(destination):
        print(f"✅ Repository sudah ada di {destination}, melakukan git pull kode terbaru...")
        pull_repo(destination)
        return

    if not os.path.exists(destination):
        os.makedirs(destination, exist_ok=True)

    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    if token:
        env["GITHUB_TOKEN"] = token

    print(f"📦 Cloning repository dari {repo_url}...")
    result = subprocess.run(
        ["git", "clone", repo_url, destination],
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git clone gagal:\n{result.stderr}")

    print(f"✅ Repository cloned to {destination} successfully.")


def pull_repo(repo_path: str) -> None:
    """
    Fetch & Pull update kode terbaru dari GitHub secara synchronous dan terverifikasi.
    Memastikan docker build HANYA berjalan setelah git pull selesai 100%.
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"

    print(f"🔄 Memeriksa & menarik commit terbaru dari GitHub...")

    # 1. Git fetch dari remote
    subprocess.run(
        ["git", "fetch", "--all"],
        cwd=repo_path,
        env=env,
        capture_output=True,
        text=True,
    )

    # 2. Git pull
    result = subprocess.run(
        ["git", "pull"],
        cwd=repo_path,
        env=env,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        # Retry dengan checkout main/master jika diperlukan
        print(f"⚠️  Git pull standar gagal, mencoba reset & pull ulang...")
        subprocess.run(["git", "reset", "--hard", "HEAD"], cwd=repo_path, env=env, capture_output=True, text=True)
        result = subprocess.run(["git", "pull"], cwd=repo_path, env=env, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"git pull gagal:\n{result.stderr}")

    print(f"✅ Kode repository di {repo_path} terbukti 100% paling baru (Latest Commit).")