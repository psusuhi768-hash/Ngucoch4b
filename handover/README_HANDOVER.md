# NICHE Alpha API handover — 14/12/2026

Backend source: 2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af, 369 Windows regression tests reported by Dev1.

- `docs/api_contract.md`: replace the old draft in the repository; this is the only file to copy into the project for Phase 12.1. No code changes.
- `handover/api_samples.json`: 71 captured requests from the exact uploaded source using FastAPI TestClient and original BTC dataset; all returned expected statuses. All 33 registered operations covered. Expected errors included. Buyer display nulled; CSV previews only; IDs/timestamps are temporary examples. Manual execution is simulated in isolated test state. No tokens or database.
- `handover/openapi.generated.json`: offline FastAPI export; complete registered path and request model inventory, but not a complete response/auth/error schema. HTTP OpenAPI remains disabled.

Send the whole ZIP to Dev2. Do not replace backend or frontend source. Use the commit above, not a reconstructed older baseline. The specification is Dev1's proposed Alpha freeze baseline, subject to Dev2/PO/BA confirmation. No joint UAT or live LLM approval.
