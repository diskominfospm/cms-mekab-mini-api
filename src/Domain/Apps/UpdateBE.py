def UpdateBE(village_id):
    import os
    import requests

    token = os.getenv("DEPLOY_SECRET_TOKEN")
    url = os.getenv("DEPLOY_API_URL")
    headers = {
        "X-DEPLOY-TOKEN": token
    }
    full_url = f"{url}/v1/webhook/{village_id}"
    response = requests.get(full_url, headers=headers)
    if response.status_code == 200:
        print(f"✅ Deployment update triggered for village {village_id}.")
    else:
        print(f"❌ Failed to trigger deployment update for village {village_id}. Status code: {response.status_code}")