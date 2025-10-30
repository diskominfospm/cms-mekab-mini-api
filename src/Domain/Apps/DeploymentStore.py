import json
import os
from typing import Dict, Optional

class DeploymentStore:
    """
    Simple file-based storage for deployment data
    In production, this should be replaced with a proper database
    """
    
    def __init__(self, storage_file: str = "./deployments/deployment_data.json"):
        self.storage_file = storage_file
        self._ensure_storage_dir()
    
    def _ensure_storage_dir(self):
        """Ensure the storage directory exists"""
        os.makedirs(os.path.dirname(self.storage_file), exist_ok=True)
        
        # Create empty file if it doesn't exist
        if not os.path.exists(self.storage_file):
            with open(self.storage_file, 'w') as f:
                json.dump({}, f)
    
    def _load_data(self) -> Dict:
        """Load deployment data from file"""
        try:
            with open(self.storage_file, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
    
    def _save_data(self, data: Dict):
        """Save deployment data to file"""
        with open(self.storage_file, 'w') as f:
            json.dump(data, f, indent=2)
    
    def save_deployment(self, village_id: str, deployment_data: Dict):
        """Save deployment data for a village"""
        data = self._load_data()
        data[village_id] = deployment_data
        self._save_data(data)
        print(f"💾 Deployment data saved for village {village_id}")
    
    def get_deployment(self, village_id: str) -> Optional[Dict]:
        """Get deployment data for a village"""
        data = self._load_data()
        return data.get(village_id)
    
    def update_template(self, village_id: str, template_id: str):
        """Update template for a village"""
        data = self._load_data()
        if village_id in data:
            data[village_id]["template"] = template_id
            data[village_id]["last_updated"] = self._get_current_timestamp()
            self._save_data(data)
            print(f"💾 Template updated to '{template_id}' for village {village_id}")
        else:
            print(f"⚠️ No deployment data found for village {village_id}")
    
    def get_current_template(self, village_id: str) -> Optional[str]:
        """Get current template for a village"""
        deployment = self.get_deployment(village_id)
        if deployment:
            return deployment.get("template")
        return None
    
    def _get_current_timestamp(self) -> str:
        """Get current timestamp as string"""
        from datetime import datetime
        return datetime.now().isoformat()

# Global instance
deployment_store = DeploymentStore()