import json
import os
from typing import Dict, Optional, List

TEMPLATE_REGISTRY_FILE = "./deployments/templates_registry.json"

# Mapping type dari CMS ke framework identifier internal (dengan fleksibilitas alias)
FRAMEWORK_TYPE_MAP = {
    "template_next": "next_js",
    "template_react": "react",
    "next_js": "next_js",
    "next": "next_js",
    "nextjs": "next_js",
    "react": "react",
    "reactjs": "react",
}

# Container port per framework
FRAMEWORK_PORTS = {
    "next_js": 3000,
    "react": 8080,
}


class TemplateStore:
    """
    Menyimpan registry metadata template lokal di file JSON.
    Memetakan template_id dari CMS MEKAB ke Docker image tag dan framework type.
    """

    def __init__(self, storage_file: str = TEMPLATE_REGISTRY_FILE):
        self.storage_file = storage_file
        self._ensure_storage()

    def _ensure_storage(self):
        """Pastikan direktori dan file registry tersedia."""
        os.makedirs(os.path.dirname(self.storage_file), exist_ok=True)
        if not os.path.exists(self.storage_file):
            with open(self.storage_file, "w") as f:
                json.dump({}, f)

    def _load(self) -> Dict:
        try:
            with open(self.storage_file, "r") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save(self, data: Dict):
        with open(self.storage_file, "w") as f:
            json.dump(data, f, indent=2)

    def save_template(self, template_id: int, metadata: Dict):
        """
        Simpan atau update metadata template ke registry.

        Args:
            template_id: ID template dari CMS (integer, e.g. 6)
            metadata: Dict berisi name, type, version, github_url, image_tag, framework
        """
        data = self._load()
        data[str(template_id)] = metadata
        self._save(data)
        print(f"💾 Template registry updated for template_id={template_id}")

    def get_template(self, template_id: int) -> Optional[Dict]:
        """
        Ambil metadata template berdasarkan template_id.

        Args:
            template_id: ID template dari CMS

        Returns:
            Dict metadata template atau None jika tidak ditemukan.
        """
        data = self._load()
        return data.get(str(template_id))

    def get_all_templates(self) -> Dict:
        """Ambil semua template yang terdaftar."""
        return self._load()

    def get_image_tag(self, template_id: int) -> str:
        """
        Ambil Docker image tag berdasarkan template_id.
        Default fallback ke kominfomuaraenim/cms-mekab-user-fe:template-{id}

        Args:
            template_id: ID template dari CMS

        Returns:
            Docker image tag string.
        """
        template = self.get_template(template_id)
        if template and template.get("image_tag"):
            return template["image_tag"]
        docker_repo = os.getenv("DOCKER_TEMPLATE_REPO", "kominfomuaraenim/cms-mekab-user-fe")
        return f"{docker_repo}:template-{template_id}"

    def get_framework(self, template_id: int) -> str:
        """
        Ambil identifier framework (next_js / react) berdasarkan template_id.
        Mendukung auto-detection dari registry lokal maupun dari package.json di disk.

        Args:
            template_id: ID template dari CMS

        Returns:
            String 'next_js' atau 'react'.
        """
        # 1. Cek dari registry JSON lokal
        template = self.get_template(template_id)
        if template and template.get("framework"):
            return template["framework"]
        if template and template.get("type"):
            resolved = resolve_framework(template.get("type"))
            if resolved:
                return resolved

        # 2. Smart Auto-Detection dari file package.json pada folder templates/template-{id}
        pkg_path = f"./templates/template-{template_id}/package.json"
        if os.path.exists(pkg_path):
            try:
                with open(pkg_path, "r", encoding="utf-8") as f:
                    pkg = json.load(f)
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                if "next" in deps:
                    return "next_js"
                if "react" in deps or "vite" in deps:
                    return "react"
            except Exception:
                pass

        # 3. Fallback default
        return "react"

    def get_container_port(self, template_id: int) -> int:
        """
        Ambil container port berdasarkan framework template.

        Args:
            template_id: ID template dari CMS

        Returns:
            Port integer (3000 untuk next_js, 8080 untuk react).
        """
        framework = self.get_framework(template_id)
        return FRAMEWORK_PORTS.get(framework, 8080)

    def delete_template(self, template_id: int) -> bool:
        """
        Hapus template dari registry.

        Args:
            template_id: ID template dari CMS

        Returns:
            True jika berhasil dihapus, False jika tidak ditemukan.
        """
        data = self._load()
        key = str(template_id)
        if key in data:
            del data[key]
            self._save(data)
            print(f"🗑️  Template registry dihapus untuk template_id={template_id}")
            return True
        print(f"⚠️  Template template_id={template_id} tidak ditemukan di registry.")
        return False


def resolve_framework(type_from_cms: str, package_json_path: Optional[str] = None) -> str:
    """
    Resolve framework identifier dari type CMS atau dengan memeriksa package.json.

    Args:
        type_from_cms: Nilai field 'type' dari data CMS ('template_next' / 'template_react')
        package_json_path: Path ke package.json template jika type tidak tersedia

    Returns:
        'next_js' atau 'react'
    """
    if type_from_cms and type_from_cms in FRAMEWORK_TYPE_MAP:
        return FRAMEWORK_TYPE_MAP[type_from_cms]

    # Fallback: deteksi dari package.json
    if package_json_path and os.path.exists(package_json_path):
        try:
            with open(package_json_path, "r") as f:
                pkg = json.load(f)
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if "next" in deps:
                return "next_js"
        except (json.JSONDecodeError, OSError):
            pass

    return "react"


# Global instance
template_store = TemplateStore()
