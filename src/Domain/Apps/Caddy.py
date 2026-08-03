import os
import subprocess
import threading
from datetime import datetime
from glob import glob

from dotenv import load_dotenv
load_dotenv()

# ── Konfigurasi ─────────────────────────────────────────────────────────────
CADDY_FILE_PATH = os.getenv("CADDY_FILE_PATH", "/etc/caddy/Caddyfile")
MAX_BACKUPS = int(os.getenv("CADDY_MAX_BACKUPS", "5"))

# ── Global mutex: satu thread saja yang boleh menyentuh Caddyfile ────────────
_caddy_lock = threading.Lock()


# ── Helpers ──────────────────────────────────────────────────────────────────

def check_domain_exists(domain: str, content: str) -> bool:
    """
    Cek apakah domain sudah terdaftar di dalam konten Caddyfile.

    Args:
        domain: Domain yang dicek, contoh 'desa-muaralawai.muaraenimkab.go.id'
        content: Isi lengkap Caddyfile sebagai string.

    Returns:
        True jika domain ditemukan, False jika belum ada.
    """
    import re

    pattern = re.compile(rf"(?<![a-zA-Z0-9.-]){re.escape(domain)}\s*\{{")
    return bool(pattern.search(content))


def get_existing_port(domain: str, content: str) -> int | None:
    """
    Ambil NodePort yang sedang dipakai oleh domain di dalam Caddyfile.
    Membaca baris 'import proxy_backend {port}' di dalam blok domain tersebut.

    Args:
        domain: Domain yang dicari portnya.
        content: Isi lengkap Caddyfile sebagai string.

    Returns:
        int port jika ditemukan, None jika tidak bisa diparsing.
    """
    import re
    # Cari blok domain tepat dan ambil angka setelah 'import proxy_backend'
    pattern = re.compile(
        rf"(?<![a-zA-Z0-9.-]){re.escape(domain)}\s*{{[^}}]*import\s+proxy_backend\s+(\d+)[^}}]*}}",
        re.DOTALL
    )
    match = pattern.search(content)
    if match:
        return int(match.group(1))
    return None


def update_domain_port(domain: str, new_port: int, content: str) -> str:
    """
    Ganti NodePort pada entri domain yang sudah ada di Caddyfile (update in-place).
    Hanya baris 'import proxy_backend {port}' di dalam blok domain tersebut yang diubah.

    Args:
        domain: Domain yang akan diupdate portnya.
        new_port: NodePort baru.
        content: Isi lengkap Caddyfile saat ini.

    Returns:
        String Caddyfile baru dengan port yang sudah diupdate.
    """
    import re
    # Replace 'import proxy_backend {angka_lama}' hanya di dalam blok domain ini
    pattern = re.compile(
        rf"((?<![a-zA-Z0-9.-]){re.escape(domain)}\s*{{[^}}]*import\s+proxy_backend\s+)(\d+)([^}}]*}})",
        re.DOTALL
    )
    return pattern.sub(rf"\g<1>{new_port}\g<3>", content, count=1)


def generate_caddy_entry(domain: str, node_port: int) -> str:
    """
    Generate blok entri Caddy untuk satu domain desa.

    Args:
        domain: Domain lengkap, contoh 'desa-muaralawai.muaraenimkab.go.id'
        node_port: NodePort Kubernetes yang dipakai sebagai backend

    Returns:
        String blok konfigurasi Caddy yang siap di-append.
    """
    return (
        f"\n{domain} {{\n"
        f"    import muaraenimkab\n"
        f"    import proxy_backend {node_port}\n"
        f"}}\n"
    )


def _rotate_backups(caddy_dir: str) -> None:
    """
    Hapus backup lama sehingga hanya MAX_BACKUPS file terbaru yang tersisa.
    Backup diidentifikasi dengan pola 'Caddyfile.backup.*'.
    """
    pattern = os.path.join(caddy_dir, "Caddyfile.backup.*")
    backups = sorted(glob(pattern))  # sorted ascending = terlama di index 0
    while len(backups) > MAX_BACKUPS:
        oldest = backups.pop(0)
        os.remove(oldest)
        print(f"🗑️  Backup lama dihapus: {oldest}")


def _create_backup(caddy_path: str) -> str:
    """
    Buat satu file backup Caddyfile dengan timestamp.

    Args:
        caddy_path: Path ke Caddyfile utama.

    Returns:
        Path file backup yang dibuat.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    caddy_dir = os.path.dirname(caddy_path)
    backup_path = os.path.join(caddy_dir, f"Caddyfile.backup.{timestamp}")
    with open(caddy_path, "r", encoding="utf-8") as src, \
         open(backup_path, "w", encoding="utf-8") as dst:
        dst.write(src.read())
    print(f"💾 Backup dibuat: {backup_path}")
    _rotate_backups(caddy_dir)
    return backup_path


def validate_caddy_config(config_path: str) -> bool:
    """
    Jalankan 'caddy validate' untuk memastikan konfigurasi valid sebelum reload.

    Args:
        config_path: Path ke file konfigurasi yang akan divalidasi.

    Returns:
        True jika valid, False jika ada error.
    """
    result = subprocess.run(
        ["caddy", "validate", "--config", config_path],
        capture_output=True,
        text=True
    )
    if result.returncode == 0:
        print("✅ Caddy config valid.")
        return True
    else:
        print(f"❌ Caddy config TIDAK valid:\n{result.stderr}")
        return False


def _reload_caddy() -> None:
    """
    Restart Caddy service agar konfigurasi baru aktif.

    Raises:
        RuntimeError: Jika systemctl restart gagal.
    """
    print("🔁 Merestart Caddy...")
    result = subprocess.run(
        ["systemctl", "restart", "caddy"],
        capture_output=True,
        text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Gagal restart Caddy:\n{result.stderr}")
    print("✅ Caddy berhasil direstart.")


# ── Entry point utama ─────────────────────────────────────────────────────────

def caddy_add_domain(domain: str, node_port: int) -> None:
    """
    Sinkronisasi entri domain di Caddyfile dengan kondisi terkini dari Kubernetes.
    Ada 3 kemungkinan kondisi yang ditangani:

      1. Domain BELUM ADA       → append entri baru
      2. Domain ADA, port BEDA  → update port in-place (tanpa duplikasi)
      3. Domain ADA, port SAMA  → skip, tidak ada perubahan

    Semua perubahan dilindungi oleh 4 lapis keamanan:
      - threading.Lock  : cegah race condition
      - Atomic write    : tulis ke .tmp lalu ganti file asli
      - Backup + rotasi : simpan 5 backup terbaru
      - caddy validate  : validasi sebelum restart

    Args:
        domain: Domain lengkap (dari data['domain']),
                contoh 'desa-muaralawai.muaraenimkab.go.id'
        node_port: NodePort aktual dari hasil kubectl apply
    """
    caddy_path = CADDY_FILE_PATH
    tmp_path = caddy_path + ".tmp"

    print(f"\n🌐 Memproses entri Caddy untuk domain '{domain}' (port: {node_port})...")
    print(f"🔒 Mengambil lock Caddyfile...")

    with _caddy_lock:
        # 1. Baca konten Caddyfile saat ini
        with open(caddy_path, "r", encoding="utf-8") as f:
            current_content = f.read()

        # 2. Tentukan tindakan berdasarkan kondisi
        if check_domain_exists(domain, current_content):
            existing_port = get_existing_port(domain, current_content)

            if existing_port == node_port:
                # Kondisi 3: domain ada, port sama → tidak perlu apa-apa
                print(f"✅ Domain '{domain}' sudah ada dengan port {node_port} yang sama. Skip.")
                print(f"🔓 Lock Caddyfile dilepas.\n")
                return

            # Kondisi 2: domain ada, port BERBEDA → update port saja
            print(
                f"⚠️  Domain '{domain}' sudah ada dengan port lama {existing_port}, "
                f"akan diupdate ke port {node_port}..."
            )
            new_content = update_domain_port(domain, node_port, current_content)
            action_label = f"port diupdate {existing_port} → {node_port}"

        else:
            # Kondisi 1: domain belum ada → append entri baru
            print(f"🆕 Domain '{domain}' belum ada, menambahkan entri baru...")
            new_entry = generate_caddy_entry(domain, node_port)
            new_content = current_content + new_entry
            action_label = "entri baru ditambahkan"

        # 3. Buat backup + rotasi (hanya jika ada perubahan)
        _create_backup(caddy_path)

        try:
            # 4. Tulis konten baru ke file temporary (atomic write)
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(new_content)

            # 5. Validasi config sebelum replace
            print(f"🔍 Memvalidasi konfigurasi Caddy...")
            if not validate_caddy_config(tmp_path):
                os.remove(tmp_path)
                raise RuntimeError(
                    f"Caddy config tidak valid ({action_label}) untuk domain '{domain}'. "
                    f"Caddyfile asli tidak diubah."
                )

            # 6. Ganti Caddyfile asli secara atomic
            os.replace(tmp_path, caddy_path)
            print(f"✅ Caddyfile diperbarui: {action_label} untuk domain '{domain}'.")

            # 7. Restart Caddy
            _reload_caddy()

        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise RuntimeError(f"❌ Gagal memperbarui Caddyfile: {e}") from e

    print(f"🔓 Lock Caddyfile dilepas.\n")
