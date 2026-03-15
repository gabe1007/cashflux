# scraper/

## Purpose
Downloads TJSC informativo PDFs from the public website and saves them locally.
This is the entry point of the entire data pipeline.

## Consumes from
- TJSC public website (HTTP)

## Produces to
- `data/informativos/` — raw PDF files (gitignored)

## Status
Done. The scraper is fully implemented and ~50 PDFs have been downloaded.

## Files

### `tjsc_informativos.py`
Downloads informativo PDFs from TJSC using Playwright (Chromium). Handles pagination,
deduplication (skips already-downloaded files), and saves PDFs to `data/informativos/`.
Uses logging (not print) with daily-rotated log files in `logs/scraper.log` (30-day retention).

Usage:
```
uv run scraper/tjsc_informativos.py              # downloads up to 50 editions
uv run scraper/tjsc_informativos.py --max 5      # downloads up to 5 editions
uv run scraper/tjsc_informativos.py --no-headless  # show browser window (debugging)
```

## Notes
- PDFs follow the naming pattern: `informativo-{number}-{id}.pdf`
- Each PDF contains two sections:
  - **Section I – SUMA**: numbered summaries organized by chamber
  - **Section II – DECISÕES**: full ementas with structured metadata per decision
