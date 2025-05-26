import subprocess
import os
def build_image(dockerfile_path: str, image_name: str):
    try:
         build_context = os.path.dirname(dockerfile_path)
         subprocess.run(
            ["docker", "build", "-t", image_name, "-f", dockerfile_path, build_context],
            check=True
        )
         print(f"Image {image_name} built successfully.")
    except subprocess.CalledProcessError as e:
        print(f"Error building image: {e}")
def push_image( image_name: str, registry: str):
        import subprocess
        try:
            subprocess.run(
                ["docker", "push", f"{registry}/{image_name}"],
                check=True
            )
            print(f"Image {image_name} pushed to {registry} successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error pushing image: {e}")
    