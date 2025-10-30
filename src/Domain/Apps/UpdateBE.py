def UpdateBE(village_id):
    import os
    import requests
    from dotenv import load_dotenv
    load_dotenv()
    token = os.getenv("DEPLOY_SECRET_TOKEN")
    url = os.getenv("DEPLOY_URL_API")
    print(f"🔄 Triggering deployment update for village {village_id}..."
              f" Using token: {token} and URL: {url}")
    headers = {
        "X-Deploy-Token": token
    }
    full_url = f"{url}/v1/webhook/{village_id}"
    response = requests.get(full_url, headers=headers)
    if response.status_code == 200:
        print(f"✅ Deployment update triggered for village {village_id}.")
    else:
        print(f"❌ Failed to trigger deployment update for village {village_id}. Status code: {response.status_code}")

def UpdateBEWithTemplate(village_id, new_template_id=None):
    """
    Update backend deployment with optional template change
    If new_template_id is provided and different from current, redeploy with new template
    """
    import os
    import requests
    import json
    from dotenv import load_dotenv
    load_dotenv()
    
    # Get current deployment info
    current_template = get_current_template(village_id)
    
    # Check if template changed
    if new_template_id and new_template_id != current_template:
        print(f"🔄 Template changed from '{current_template}' to '{new_template_id}' for village {village_id}")
        print("🚀 Initiating full redeployment with new template...")
        
        # Trigger full redeployment with new template
        return trigger_template_update(village_id, new_template_id)
    else:
        # Normal update without template change
        print(f"📦 No template change detected for village {village_id}, proceeding with normal update...")
        return UpdateBE(village_id)

def get_current_template(village_id):
    """
    Get current template for a village
    """
    from src.Domain.Apps.DeploymentStore import deployment_store
    
    # First try to get from deployment store
    template = deployment_store.get_current_template(village_id)
    if template:
        return template
    
    # Fallback: try to determine from existing .env file
    import os
    deployment_path = f"./deployments/desa-{village_id}"
    env_file_path = os.path.join(deployment_path, ".env")
    
    if os.path.exists(env_file_path):
        with open(env_file_path, 'r') as f:
            content = f.read()
            if "NEXT_PUBLIC_" in content:
                return "next_js"
            elif "VITE_" in content:
                return "react"
    
    return "react"  # default template

def get_deployment_data(village_id):
    """
    Get deployment data for a village
    """
    from src.Domain.Apps.DeploymentStore import deployment_store
    
    # Try to get from deployment store first
    deployment_data = deployment_store.get_deployment(village_id)
    if deployment_data:
        return deployment_data
    
    # Fallback: return default structure
    return {
        "village_id": village_id,
        "name": f"desa-{village_id}",
        "domain": f"desa-{village_id}.muaraenimkab.go.id",
        "chatbot_id": "default-chatbot-id",
        "repo_url": "https://github.com/your-repo/template.git",
        "template": "react"  # default template
    }

def save_deployment_template(village_id, template_id):
    """
    Save the new template ID for a village
    """
    from src.Domain.Apps.DeploymentStore import deployment_store
    deployment_store.update_template(village_id, template_id)

def trigger_template_update(village_id, new_template_id):
    """
    Trigger full redeployment with new template
    """
    import os
    import requests
    from dotenv import load_dotenv
    from src.Domain.Apps import github, Docker
    from src.Domain.Apps.envMaker import makeEnv
    
    load_dotenv()
    
    try:
        # Get deployment data (you might need to store this or get from API)
        deployment_data = get_deployment_data(village_id)
        if not deployment_data:
            print(f"❌ No deployment data found for village {village_id}")
            return False
            
        name = deployment_data["name"]
        destination = f"./deployments/{name}"
        
        print(f"🔄 Starting template update for village {village_id} to template '{new_template_id}'")
        
        # Update .env file with new template
        print(f"🛠 Updating .env file with new template '{new_template_id}'...")
        makeEnv(
            deployment_data["village_id"], 
            new_template_id,  # Use new template
            deployment_data["domain"], 
            name, 
            deployment_data["chatbot_id"]
        )
        print("✅ .env file updated with new template.")
        
        # Rebuild and redeploy
        print("🐳 Rebuilding Docker image with new template...")
        Docker.build(destination + "/Dockerfile", name)
        print(f"✅ Image 'kominfomuaraenim/fe:{name}' rebuilt successfully with new template.")
        
        # Update deployment record with new template
        save_deployment_template(village_id, new_template_id)
        
        # Trigger backend update
        print(f"🚀 Triggering deployment update for village {village_id}...")
        UpdateBE(village_id)
        
        print(f"🎉 Template update complete for village {village_id}. New template: {new_template_id}")
        return True
        
    except Exception as e:
        print(f"❌ Template update failed for village {village_id}: {e}")
        return False

def get_deployment_data(village_id):
    """
    Get deployment data for a village
    This should be implemented based on your data storage
    """
    # TODO: Implement actual logic to get deployment data
    # For now, return mock data - you should replace this with actual data retrieval
    return {
        "village_id": village_id,
        "name": f"desa-{village_id}",
        "domain": f"desa-{village_id}.muaraenimkab.go.id",
        "chatbot_id": "default-chatbot-id",
        "repo_url": "https://github.com/your-repo/template.git"
    }

def save_deployment_template(village_id, template_id):
    """
    Save the new template ID for a village
    This should be implemented based on your data storage mechanism
    """
    # TODO: Implement actual logic to save template info
    # This could be to database, config file, or API call
    print(f"💾 Saving template '{template_id}' for village {village_id}")
    pass