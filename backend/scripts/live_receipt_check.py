"""Live end-to-end check against a running backend (http://127.0.0.1:8000).

Usage: python scripts/live_receipt_check.py [real_receipt_dir]
Registers a throwaway user, scans receipts over HTTP, saves one as a transaction and checks
that dashboard, transactions, coach context and user scoping reflect it.
"""
import datetime as dt
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.receipt_images import SAMPLES, blank_image, sample_bytes  # noqa: E402

BASE = "http://127.0.0.1:8000/api"
client = httpx.Client(base_url=BASE, timeout=120, trust_env=False)


def register(tag: str) -> dict:
    email = f"receipt-{tag}-{uuid.uuid4().hex[:8]}@example.com"
    body = client.post("/auth/register", json={"name": f"Receipt {tag}", "email": email, "password": "secret123", "monthlyIncome": 20_000_000}).json()
    return {"Authorization": f"Bearer {body['accessToken']}"}


def scan(headers: dict, data: bytes, name: str = "r.png", mime: str = "image/png") -> httpx.Response:
    return client.post("/scanner/receipt", headers=headers, files={"file": (name, data, mime)})


def show(label: str, res: httpx.Response) -> dict:
    body = res.json()
    if res.status_code != 200:
        print(f"{label:28s} HTTP {res.status_code} {body.get('code')}: {body.get('detail', '')[:110]}")
        return body
    f = lambda k: f"{body[k]['value']!r}{'(?)' if body[k]['needsReview'] else ''}"  # noqa: E731
    cands = [c["value"] for c in body["amountCandidates"][:3]]
    raw = body.get("rawOcr") or {}
    data = body.get("extractedData") or {}
    summary = {k: data[k]["value"] for k in ("subtotal", "tax", "discount") if data.get(k)}
    print(
        f"{label:28s} HTTP 200 engine={body['engine']} ocr={body['ocrConfidence']} lines={len(raw.get('lines', []))} "
        f"boxes={len(raw.get('boxes', []))} {raw.get('seconds')}s\n{'':28s} merchant={f('merchant')} date={f('date')} "
        f"total={f('total')} cur={f('currency')} cat={f('category')} items={len(body['items'])} {summary} "
        f"amountVnd={body['amountVnd']} cands={cands}"
    )
    return body


alice, bob = register("alice"), register("bob")
print("ocr-status:", client.get("/scanner/ocr-status", headers=alice).json())

print("\n== synthetic receipts")
for sample in SAMPLES:
    show(sample.key, scan(alice, sample_bytes(sample, rotate=2.0, noise=True, paper=235, fmt="JPEG"), mime="image/jpeg"))

real_paths: list[Path] = []
for arg in sys.argv[1:]:
    p = Path(arg)
    real_paths += sorted(p.glob("*.jpg")) if p.is_dir() else ([p] if p.exists() else [])
if real_paths:
    print("\n== real photographed receipts")
    for path in real_paths:
        body = show(path.name, scan(alice, path.read_bytes(), name=path.name, mime="image/jpeg"))
        if "--lines" in sys.argv and body.get("rawOcr"):
            for line in body["rawOcr"]["lines"]:
                print(f"{'':30s}{line['index']:>3} {line['confidence']:.2f} | {line['text']}")

print("\n== error cases")
show("blurry", scan(alice, sample_bytes(SAMPLES[0], blur=4)))
show("blank", scan(alice, blank_image()))
show("pdf", scan(alice, b"%PDF-1.7 fake", name="a.pdf", mime="application/pdf"))
show("no auth", client.post("/scanner/receipt", files={"file": ("r.png", blank_image(), "image/png")}))

print("\n== review, edit and save")
pharmacy = next(s for s in SAMPLES if s.key == "vn_pharmacy")
result = show("pharmacy", scan(alice, sample_bytes(pharmacy)))
before = client.get("/finance/overview", headers=alice).json()
today = dt.date.today().isoformat()
payload = {
    "title": f"Hóa đơn {result['merchant']['value']}",
    "merchant": "Nhà thuốc Long Châu",  # user corrected
    "amount": result["amountVnd"],
    "type": "expense",
    "category": "health",  # user confirmed the suggestion
    "date": today,  # user changed the receipt date to today
    "note": "Quét từ hóa đơn (OCR).",
}
saved = client.post("/transactions", headers=alice, json=payload)
print("save:", saved.status_code)
debug = client.get(f"/scanner/receipts/{result['scanId']}", headers=alice)
extraction = debug.json().get("extraction", {}) if debug.status_code == 200 else {}
print(
    "debug record:", debug.status_code, "provider:", debug.json().get("provider"),
    "rawOcr lines:", len(extraction.get("rawOcr", {}).get("lines", [])),
    "| bob:", client.get(f"/scanner/receipts/{result['scanId']}", headers=bob).status_code,
)
after = client.get("/finance/overview", headers=alice).json()
print(f"dashboard monthlyExpense: {before['monthlyExpense']} -> {after['monthlyExpense']} (delta {after['monthlyExpense'] - before['monthlyExpense']})")
print("dashboard categories:", [(c["category"], c["amount"]) for c in after["spendingByCategory"]])
page = client.get("/transactions", headers=alice, params={"search": "Long Châu"}).json()
print("transactions search (alice):", page["total"], [(t["title"], t["amount"], t["category"], t["date"]) for t in page["items"]])
print("transactions search (bob):", client.get("/transactions", headers=bob, params={"search": "Long Châu"}).json()["total"])
session = client.post("/coach/sessions", headers=alice).json()
reply = client.post(f"/coach/sessions/{session['id']}/messages", headers=alice, json={"content": "Tháng này tôi chi tiêu thế nào?"}).json()
content = reply["message"]["content"]
print("coach mode:", reply["mode"], "| mentions 1.250.000:", "1.250.000" in content)
print("coach reply:", content.replace("\n", " / ")[:260])
