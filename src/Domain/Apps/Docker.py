import subprocess
import os
def build_image(dockerfile_path: str, image_name: str):
    import subprocess
import os

def build(dockerfile_path: str, nama: str):
    build_context = os.path.dirname(os.path.abspath(dockerfile_path))
    image_tag = f"kominfomuaraenim/fe:desa-{nama}"
    try:
        prune()
        print(f"🚧 Building image '{image_tag}' from {dockerfile_path} ...")
        subprocess.run(
            ["docker", "build", "-t", image_tag, "-f", dockerfile_path, build_context],
            check=True
        )
        print(f"✅ Image '{image_tag}' built successfully.")

        print(f"📤 Pushing image '{image_tag}' to Docker Hub ...")
        subprocess.run(
            ["docker", "push", image_tag],
            check=True
        )
        print(f"✅ Image '{image_tag}' pushed successfully.")
    except subprocess.CalledProcessError as e:
        print(f"❌ Error during build/push: {e}")

def prune():
    """"BUANG SAMPAH SAMPAH DOCKER"""
    print("🧹 Pruning unused Docker resources...")
    subprocess.run(["docker", "system", "prune", "-af"])
    print("✅ Docker resources pruned successfully.")
