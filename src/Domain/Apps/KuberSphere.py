def createDeploymentYaml(image,name):
    return f"""
    """    
def createService(name, port):
        return {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {
                "name": name
            },
            "spec": {
                "selector": {
                    "app": name
                },
                "ports": [
                    {
                        "protocol": "TCP",
                        "port": port,
                        "targetPort": 80
                    }
                ],
                "type": ""
            }
        }
    def kuberctl_apply(yaml_content: str):
        import subprocess
        try:
            with open("temp.yaml", "w") as f:
                f.write(yaml_content)
            subprocess.run(
                ["kubectl", "apply", "-f", "temp.yaml"],
                check=True
            )
            print("Kubernetes resources applied successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error applying Kubernetes resources: {e}")
        finally:
            import os
            os.remove("temp.yaml")
