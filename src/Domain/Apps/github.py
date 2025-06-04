import subprocess
import os
def is_valid_git_repo(path: str) -> bool:
    """
    Check if the given path is a valid Git repository.
    """
    return os.path.exists(os.path.join(path, ".git"))

def clone_repo( repo_url: str, destination: str, token: str) -> None:
    if is_valid_git_repo(destination):
        print(f"✅ Repository already exists at {destination}, skipping clone.")
        pull_repo(destination)
        return
    if not os.path.exists(destination):
        os.makedirs(destination)
    
    subprocess.run(
            ["git", "clone", repo_url, destination],
            env={"GIT_TERMINAL_PROMPT": "0", "GITHUB_TOKEN":token},
        )
    
    print(f"Repository cloned to {destination} successfully.")
def pull_repo(repo_path: str) -> None:
    subprocess.run(
        ["git", "pull"],
        cwd=repo_path,
        env={"GIT_TERMINAL_PROMPT": "0"},
    )
    print(f"Repository at {repo_path} pulled successfully.")