# Pakistan Code PDF Corpus

This directory holds the **Pakistan Code PDF corpus** (~3,750 files) used by the ingestion pipeline. PDFs are **not committed to Git** because they exceed GitHub size limits (~6.6 GB total).

## Obtaining the corpus

1. Download PDFs from the official Pakistan Code portal: [pakistancode.gov.pk](https://pakistancode.gov.pk/)
2. Place all `.pdf` files directly in this folder (`PakLAW/`).
3. Run ingestion:

```powershell
cd ..
docker compose --profile ingest run --rm ingestion
```

Or use the bootstrap script with a sample limit:

```powershell
.\scripts\bootstrap.ps1 -IngestLimit 100
```

## Expected layout

```
PakLAW/
├── README.md          ← this file (in repo)
├── *.pdf              ← your downloaded PDFs (gitignored)
└── ...
```

## Notes

- The ingestion service reads recursively from this directory.
- Large corpora take significant time to embed; ensure Ollama is running with `nomic-embed-text:v1.5` (or your configured `EMBED_MODEL`).
- For offline backup/restore of a fully indexed stack, see the separate `EXPORT/` tooling (also gitignored).
