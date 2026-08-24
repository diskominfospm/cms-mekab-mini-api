# 📘 Dokumentasi API Swagger — CMS MEKAB Mini Deploy & Orchestration API

**Versi API:** `2.1.0`  
**Base URL:** `http://<SERVER_IP>:5000` (atau via domain reverse proxy)  
**Interactive UI:**
- **Swagger UI:** `http://<SERVER_IP>:5000/docs`
- **ReDoc UI:** `http://<SERVER_IP>:5000/redoc`
- **OpenAPI JSON:** `http://<SERVER_IP>:5000/openapi.json`

---

## 📑 Daftar Tag & Modul API

1. [Template Management (CMS Platform Level)](#1-template-management-cms-platform-level)
2. [Site & Village Deployment (Fast Zero-Build)](#2-site--village-deployment-fast-zero-build)
3. [Cluster Synchronization & Failover (Multi-Server)](#3-cluster-synchronization--failover-multi-server)
4. [Shared & Health Check](#4-shared--health-check)

---

## 1. Template Management (CMS Platform Level)

Digunakan oleh Backend CMS saat Super Admin / Developer melakukan aksi **CRUD / Update Data Template Frontend**.

---

### `POST /api/v1/template/build`
> **Ringkasan:** Build & Push Docker Image Template (CRUD Template Hook)  
> **Status Code:** `202 Accepted` (Berjalan Asinkron di Background Task)

#### Request Body (`application/json`):
```json
{
  "id": 6,
  "name": "White and Gray Template",
  "type": "template_next",
  "version": "2.15",
  "github_url": "https://github.com/muhammadbachtiar/user-desa-template-3.git",
  "auto_restart_sites": true
}
```

#### Deskripsi Field:
| Field | Tipe | Wajib? | Contoh | Keterangan |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `integer` | **Wajib** | `6` | ID unik template dari database CMS. |
| `name` | `string` | **Wajib** | `"White and Gray Template"` | Nama template frontend. |
| `type` | `string` | **Wajib** | `"template_next"` | Tipe framework: `"template_next"` (Next.js port 3000) atau `"template_react"` (React Vite port 8080). |
| `version` | `string` | Opsional | `"2.15"` | Versi rilis template (default: `"latest"`). |
| `github_url` | `string` | **Wajib** | `"https://github.com/..."` | URL Git repository frontend template. |
| `auto_restart_sites` | `boolean` | Opsional | `true` | Jika `true`, memicu **Safe Batch Rollout Restart** otomatis untuk semua desa yang memakai template ini. |

#### Response Success (`202 Accepted`):
```json
{
  "data": {
    "template_id": 6,
    "name": "White and Gray Template",
    "status": "building",
    "image_target": "kominfomuaraenim/cms-mekab-user-fe:template-6",
    "auto_restart_sites": true
  },
  "message": "Build template-6 dimulai di background",
  "code": 202
}
```

---

### `POST /api/v1/template/{template_id}/restart-all`
> **Ringkasan:** Manual Safe Batch Rollout Restart untuk Template  
> **Status Code:** `202 Accepted`

---

### `GET /api/v1/template`
> **Ringkasan:** Daftar Seluruh Template yang Terdaftar  
> **Status Code:** `200 OK`

---

### `GET /api/v1/template/{template_id}`
> **Ringkasan:** Detail Metadata Template  
> **Status Code:** `200 OK`

---

## 2. Site & Village Deployment (Fast Zero-Build)

Digunakan saat ada pendaftaran website desa baru atau penggantian template pada suatu desa.

---

### `POST /api/v1/deploy`
> **Ringkasan:** Deploy Site / Desa Baru (Zero-Build Fast Deploy ~1-2 Detik)  
> **Status Code:** `202 Accepted`

#### Request Body (`application/json`):
```json
{
  "id": 30,
  "village_id": "30",
  "template_id": 6,
  "name": "puskesmas-ujanmas",
  "domain": "puskesmas-ujanmas.muaraenimkab.go.id",
  "chatbot_id": "57101eb8-d89c-4c6b-b6e2-4c299565e498"
}
```

#### Deskripsi Field:
| Field | Tipe | Wajib? | Contoh | Keterangan |
| :--- | :--- | :--- | :--- | :--- |
| `village_id` | `string` / `int` | **Wajib** | `"30"` | ID unik desa / site. |
| `template_id` | `integer` | **Wajib** | `6` | ID template yang dipilih dari CMS. |
| `name` | `string` | **Wajib** | `"puskesmas-ujanmas"` | Nama unik deployment Kubernetes (hanya huruf kecil, angka, tanda strip). |
| `domain` | `string` | **Wajib** | `"puskesmas-ujanmas.muaraenimkab.go.id"` | Domain publik website desa (otomatis dibersihkan dari https://). |
| `chatbot_id` | `string` | Opsional | `"57101eb8-..."` | UUID chatbot AI desa (opsional). |

---

### `POST /api/v1/deploy/update-template`
> **Ringkasan:** Ganti Template Suatu Desa / Site  
> **Status Code:** `202 Accepted`

---

### `GET /api/v1/deploy/status/{village_id}`
> **Ringkasan:** Cek Status Progress Deployment Desa  
> **Status Code:** `200 OK`

---

### `GET /api/v1/deploy/deployment/{village_id}`
> **Ringkasan:** Detail Lengkap Metadata Deployment Desa  
> **Status Code:** `200 OK`

---

## 3. Cluster Synchronization & Failover (Multi-Server)

Digunakan untuk menjaga Server Backup (K3s + Traefik) selalu tersinkronisasi 100% dengan Server Utama (K8s + Caddy) menggunakan arsitektur **Pull-Based Synchronization** tanpa perlu IP Publik pada Server Backup.

---

### `GET /api/v1/cluster/export-state`
> **Ringkasan:** Export Snapshot State Cluster (Dijalankan di Server Utama)  
> **Header:** `X-Sync-Token: <token_rahasia>`  
> **Status Code:** `200 OK`

#### Response Success (`200 OK`):
```json
{
  "data": {
    "timestamp": "2026-08-19T10:00:00.000000",
    "server_role": "primary",
    "total_templates": 2,
    "total_deployments": 281,
    "templates": { ... },
    "deployments": { ... }
  },
  "message": "Cluster state snapshot berhasil di-export",
  "code": 200
}
```

---

### `POST /api/v1/sync/pull-from-primary`
> **Ringkasan:** Tarik & Sinkronkan Data dari Server Utama (Dijalankan di Server Backup)  
> **Status Code:** `202 Accepted`

#### Request Body (`application/json`, opsional):
```json
{
  "primary_url": "https://deploy-api.muaraenimkab.go.id",
  "sync_token": "mekab-cluster-sync-token-2026",
  "batch_size": 10,
  "delay_between_batches": 3
}
```

#### Response Success (`202 Accepted`):
```json
{
  "data": {
    "status": "sync_in_progress",
    "batch_size": 10,
    "delay_between_batches": 3
  },
  "message": "Proses sinkronisasi dari Server Utama dimulai di background",
  "code": 202
}
```

---

### `GET /api/v1/sync/status`
> **Ringkasan:** Cek Status & Riwayat Sinkronisasi (Dijalankan di Server Backup)  
> **Status Code:** `200 OK`

#### Response Success (`200 OK`):
```json
{
  "data": {
    "server_role": "backup",
    "sync_history": {
      "last_sync": "2026-08-19T10:05:00.000000",
      "last_status": "success",
      "last_summary": {
        "templates_synced": 2,
        "deployments_created": 281,
        "deployments_updated": 0,
        "deployments_skipped": 0,
        "failed_count": 0,
        "total_primary_deployments": 281
      }
    }
  },
  "message": "Status sinkronisasi berhasil diambil",
  "code": 200
}
```

---

## 4. Shared & Health Check

| Method | Endpoint | Deskripsi |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Health check endpoint untuk memverifikasi API up and running. |
| `GET` | `/api/v1/version` | Mengambil nomor versi API dan arsitektur aktif. |
| `GET` | `/api/v1/info` | Informasi umum API service. |
| `GET` | `/metrics` | Endpoint scraping metrik Prometheus untuk Grafana. |
