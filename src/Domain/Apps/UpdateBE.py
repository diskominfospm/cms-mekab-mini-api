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