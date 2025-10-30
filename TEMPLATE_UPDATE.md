# Template Update Feature

Fitur ini memungkinkan Anda untuk mengupdate template deployment ketika `template_id` berubah.

## Endpoints

### 1. Update Template
**POST** `/api/v1/deploy/update-template`

Mengupdate template untuk village tertentu. Jika template berbeda dari yang saat ini, sistem akan melakukan rebuild dan redeploy.

**Request Body:**
```json
{
    "village_id": "12345",
    "template_id": "next_js"
}
```

**Response:**
```json
{
    "data": {
        "village_id": "12345",
        "new_template_id": "next_js",
        "status": "updating"
    },
    "message": "Template update dimulai",
    "code": 202
}
```

### 2. Get Deployment Info
**GET** `/api/v1/deploy/deployment/{village_id}`

Mendapatkan informasi deployment lengkap untuk village.

**Response:**
```json
{
    "data": {
        "village_id": "12345",
        "name": "desa-12345",
        "template": "react",
        "domain": "desa-12345.muaraenimkab.go.id",
        "chatbot_id": "chatbot-123",
        "repo_url": "https://github.com/example/repo.git",
        "created_at": "2025-10-30T10:00:00",
        "last_updated": "2025-10-30T11:00:00"
    },
    "message": "Data deployment berhasil diambil",
    "code": 200
}
```

### 3. Get Current Template
**GET** `/api/v1/deploy/deployment/{village_id}/template`

Mendapatkan template yang sedang digunakan untuk village.

**Response:**
```json
{
    "data": {
        "village_id": "12345",
        "current_template": "react"
    },
    "message": "Template saat ini berhasil diambil",
    "code": 200
}
```

## Supported Templates

- `react` - React template dengan Vite
- `next_js` - Next.js template

## How It Works

1. **Template Detection**: Sistem mendeteksi template saat ini dari data deployment atau file `.env`
2. **Comparison**: Membandingkan template baru dengan yang saat ini
3. **Conditional Update**: 
   - Jika template sama: Hanya melakukan update biasa
   - Jika template berbeda: Melakukan rebuild dengan template baru
4. **Environment Update**: Membuat file `.env` baru sesuai template
5. **Docker Rebuild**: Rebuild Docker image dengan konfigurasi baru
6. **Deployment**: Trigger update deployment ke backend

## Usage Examples

### Mengupdate dari React ke Next.js
```bash
curl -X POST http://localhost:4500/api/v1/deploy/update-template \
  -H "Content-Type: application/json" \
  -d '{
    "village_id": "12345",
    "template_id": "next_js"
  }'
```

### Cek template saat ini
```bash
curl http://localhost:4500/api/v1/deploy/deployment/12345/template
```

## Error Handling

- **400**: Template tidak didukung atau data tidak lengkap
- **404**: Data deployment tidak ditemukan
- **500**: Error internal server

## Background Processing

Update template berjalan di background menggunakan FastAPI's BackgroundTasks, sehingga response langsung dikembalikan tanpa menunggu proses selesai.

Monitoring progress dapat dilakukan melalui logs aplikasi.