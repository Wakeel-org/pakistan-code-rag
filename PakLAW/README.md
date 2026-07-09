# Legal corpus (`PakLAW/`)

Local folder for source documents ingested into Qdrant. Files are **not committed to Git**.

## Google Drive corpus

Set your Drive folder ID and sample manifest in **`.env`** (see `.env.example`). Never commit real folder IDs or links.

```bash
# Copy and edit .env first
cp .env.example .env

pip install gdown
python scripts/sync_gdrive.py --sample
```

### Quick test (~15 files)

```bash
docker compose --profile ingest run --rm \
  -v "$(pwd)/PakLAW/gdrive-sample:/corpus/PakLAW:ro" \
  ingestion --reset-checkpoint
```

### Full sync

```bash
# Public folder — gdown (can take hours)
python scripts/sync_gdrive.py --method gdown

# Private folder — rclone (set GDRIVE_RCLONE_REMOTE in .env)
python scripts/sync_gdrive.py --method rclone
```

Then ingest:

```bash
docker compose --profile ingest run --rm \
  -v "$(pwd)/PakLAW/gdrive-sync:/corpus/PakLAW:ro" \
  ingestion
```

## Supported vs skipped formats

| Extension | Ingestion |
|-----------|-----------|
| `.pdf`, `.md`, `.json`, `.docx`, `.txt` | Indexed |
| `.doc` (legacy Word) | Skipped — convert to `.docx` or `.pdf` |
| `.inp` (InPage) | Skipped — export to PDF from InPage |
| images, zip, xls, ppt | Skipped |

Ingestion walks **subfolders recursively**.

## LLM for embeddings

Ensure your configured backend is running during ingest (see `.env`):

- **LM Studio:** `LLM_BACKEND=openai`
- **Ollama:** `LLM_BACKEND=ollama` with `nomic-embed-text:v1.5` pulled

## Pakistan Code PDFs (official portal)

Alternative source: [pakistancode.gov.pk](https://pakistancode.gov.pk/)

```bash
python PakLAW/download_pdfs.py
docker compose --profile ingest run --rm ingestion
```

## Layout

```
PakLAW/
├── README.md
├── gdrive-sample/     ← small test set (gitignored)
├── gdrive-sync/       ← full Drive sync target (gitignored)
├── download_pdfs.py
└── ...
```
