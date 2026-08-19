# 📘 Dokumentasi API Swagger — CMS MEKAB Mini Deploy & Orchestration API

**Versi API:** `2.0.0`  
**Base URL:** `http://<SERVER_IP>:5000` (atau via domain reverse proxy)  
**Interactive UI:**
- **Swagger UI:** `http://<SERVER_IP>:5000/docs`
- **ReDoc UI:** `http://<SERVER_IP>:5000/redoc`
- **OpenAPI JSON:** `http://<SERVER_IP>:5000/openapi.json`

---

## 📑 Daftar Tag & Modul API

1. [Template Management (CMS Platform Level)](#1-template-management-cms-platform-level)
2. [Site & Village Deployment (Fast Zero-Build)](#2-site--village-deployment-fast-zero-build)
3. [Shared & Health Check](#3-shared--health-check)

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

Digunakan untuk me-restart seluruh pod desa yang terhubung ke suatu template secara bertahap tanpa harus mem-build ulang image.

#### Path Parameter:
- `template_id` (*integer, wajib*): ID template dari CMS (contoh: `6`).

#### Request Body (`application/json`, opsional):
```json
{
  "batch_size": 10,
  "delay_seconds": 4
}
```

#### Response Success (`202 Accepted`):
```json
{
  "data": {
    "template_id": 6,
    "template_name": "White and Gray Template",
    "status": "restarting",
    "batch_size": 10,
    "delay_seconds": 4
  },
  "message": "Batch rollout restart untuk template-6 dimulai",
  "code": 202
}
```

---

### `GET /api/v1/template`
> **Ringkasan:** Daftar Seluruh Template yang Terdaftar  
> **Status Code:** `200 OK`

#### Response Success (`200 OK`):
```json
{
  "data": {
    "6": {
      "id": 6,
      "name": "White and Gray Template",
      "type": "template_next",
      "framework": "next_js",
      "version": "2.15",
      "github_url": "https://github.com/muhammadbachtiar/user-desa-template-3.git",
      "image_tag": "kominfomuaraenim/cms-mekab-user-fe:template-6",
      "image_tag_versioned": "kominfomuaraenim/cms-mekab-user-fe:template-6-v2.15"
    }
  },
  "message": "Daftar template berhasil diambil",
  "code": 200
}
```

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
| `domain` | `string` | **Wajib** | `"puskesmas-ujanmas.muaraenimkab.go.id"` | Domain publik website desa. |
| `chatbot_id` | `string` | Opsional | `"57101eb8-..."` | UUID chatbot AI desa (opsional). |

#### Response Success (`202 Accepted`):
```json
{
  "data": {
    "status": "running",
    "name": "puskesmas-ujanmas",
    "village_id": "30",
    "template_id": 6,
    "domain": "puskesmas-ujanmas.muaraenimkab.go.id"
  },
  "message": "Deployment site desa dimulai di background",
  "code": 202
}
```

---

### `POST /api/v1/deploy/update-template`
> **Ringkasan:** Ganti Template Suatu Desa / Site  
> **Status Code:** `202 Accepted`

#### Request Body (`application/json`):
```json
{
  "village_id": "30",
  "name": "puskesmas-ujanmas",
  "template_id": 7,
  "domain": "puskesmas-ujanmas.muaraenimkab.go.id",
  "chatbot_id": "57101eb8-d89c-4c6b-b6e2-4c299565e498"
}
```

#### Response Success (`202 Accepted`):
```json
{
  "data": {
    "village_id": "30",
    "name": "puskesmas-ujanmas",
    "new_template_id": 7,
    "status": "updating"
  },
  "message": "Template update dimulai",
  "code": 202
}
```

---

### `GET /api/v1/deploy/status/{village_id}`
> **Ringkasan:** Cek Status Progress Deployment Desa  
> **Status Code:** `200 OK`

#### Response Success (`200 OK`):
```json
{
  "data": {
    "village_id": "30",
    "status": "completed"
  },
  "message": "Status deployment berhasil diambil",
  "code": 200
}
```

---

### `GET /api/v1/deploy/deployment/{village_id}`
> **Ringkasan:** Detail Lengkap Metadata Deployment Desa  
> **Status Code:** `200 OK`

#### Response Success (`200 OK`):
```json
{
  "data": {
    "village_id": "30",
    "name": "puskesmas-ujanmas",
    "template_id": 6,
    "framework": "next_js",
    "domain": "puskesmas-ujanmas.muaraenimkab.go.id",
    "chatbot_id": "57101eb8-d89c-4c6b-b6e2-4c299565e498",
    "status": "completed",
    "started_at": "2026-08-19T10:00:00.000000",
    "completed_at": "2026-08-19T10:00:02.000000"
  },
  "message": "Data deployment berhasil diambil",
  "code": 200
}
```

---

### `GET /api/v1/deploy/deployment/{village_id}/template`
> **Ringkasan:** Cek ID Template Aktif Desa  
> **Status Code:** `200 OK`

---

### `POST /api/v1/deploy/prune`
> **Ringkasan:** Bersihkan Cache Docker di Server  
> **Status Code:** `200 OK`

---

## 3. Shared & Health Check

| Method | Endpoint | Deskripsi |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Health check endpoint untuk memverifikasi API up and running. |
| `GET` | `/api/v1/version` | Mengambil nomor versi API dan arsitektur aktif. |
| `GET` | `/api/v1/info` | Informasi umum API service. |
| `GET` | `/metrics` | Endpoint scraping metrik Prometheus untuk Grafana. |
