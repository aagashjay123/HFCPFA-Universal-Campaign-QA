import io
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse, urlunparse

import cv2
import fitz
import numpy as np
import requests
from bs4 import BeautifulSoup
from PIL import Image
from spellchecker import SpellChecker

USER_AGENT = "Mozilla/5.0 CampaignGuardianUniversal/2.0"

BRAND_DOMAINS = {
    "HelloFresh": ["hellofresh.ca"],
    "Chef's Plate": ["chefsplate.com"],
    "Factor": ["factormeals.ca", "repasfactor.ca"],
}

CATEGORY_WEIGHTS = {
    "File Quality": 10,
    "Promo Codes": 15,
    "Offer & Required Copy": 20,
    "Legal / T&Cs": 25,
    "QR & Landing Page": 15,
    "Spelling": 10,
    "Branding": 5,
}


def norm(text):
    text = text or ""
    text = re.sub(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿ])-\s*\n\s*(?=[A-Za-zÀ-ÖØ-öø-ÿ])", "", text)
    text = text.lower().replace("\u00a0", " ")
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_url(url):
    if not url:
        return ""
    if not re.match(r"^https?://", url, flags=re.I):
        url = "https://" + url
    p = urlparse(url)
    hostname = p.netloc.lower().replace("www.", "")
    path = re.sub(r"/+", "/", p.path or "/").rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), hostname, path, "", p.query, ""))


def host(url):
    try:
        return urlparse(normalize_url(url)).netloc
    except Exception:
        return ""


def route_key(url):
    try:
        p = urlparse(normalize_url(url))
        return p.netloc.lower().replace("www.", ""), (p.path.rstrip("/").lower() or "/")
    except Exception:
        return "", ""


def decode_qr(arr):
    detector = cv2.QRCodeDetector()
    found = []
    try:
        ok, decoded, _, _ = detector.detectAndDecodeMulti(arr)
        if ok:
            found.extend([x.strip() for x in decoded if x and x.strip()])
    except Exception:
        pass
    if not found:
        try:
            value, _, _ = detector.detectAndDecode(arr)
            if value:
                found.append(value.strip())
        except Exception:
            pass
    if not found:
        try:
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            up = cv2.resize(gray, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
            value, _, _ = detector.detectAndDecode(up)
            if value:
                found.append(value.strip())
        except Exception:
            pass
    return list(dict.fromkeys(found))


def extract_document_text(data, filename):
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "txt":
        return data.decode("utf-8", errors="ignore")
    if ext == "pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        return "\n".join(page.get_text("text") or "" for page in doc)
    if ext == "docx":
        from docx import Document
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    return ""


def analyze_creative(data, filename):
    ext = filename.lower().rsplit(".", 1)[-1]
    text_parts, qr_urls = [], []
    pages = 0
    extraction_warning = ""

    if ext == "pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        pages = len(doc)
        for page in doc:
            text_parts.append(page.get_text("text") or "")
            pix = page.get_pixmap(matrix=fitz.Matrix(2.2, 2.2), alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2RGB)
            qr_urls.extend(decode_qr(arr))
    elif ext in {"png", "jpg", "jpeg", "webp"}:
        image = Image.open(io.BytesIO(data)).convert("RGB")
        pages = 1
        qr_urls.extend(decode_qr(np.array(image)))
        extraction_warning = "Image text is not extracted; spelling and copy checks require a text-based PDF or supplemental copy."
    else:
        text_parts.append(extract_document_text(data, filename))
        pages = 1

    text = "\n".join(text_parts).strip()
    word_count = len(re.findall(r"\b[\wÀ-ÿ'-]+\b", text))
    if ext == "pdf" and word_count < 10:
        extraction_warning = "Very little selectable text was found. The PDF may be flattened or outlined."

    return {
        "file_name": filename,
        "text": text,
        "word_count": word_count,
        "page_count": pages,
        "qr_urls": list(dict.fromkeys(qr_urls)),
        "extraction_warning": extraction_warning,
    }


def fetch(url):
    out = {"ok": False, "status_code": None, "final_url": "", "redirect_chain": [], "text": "", "error": ""}
    if not url:
        return out
    try:
        response = requests.get(normalize_url(url), headers={"User-Agent": USER_AGENT}, timeout=20, allow_redirects=True)
        out["ok"] = response.ok
        out["status_code"] = response.status_code
        out["final_url"] = response.url
        out["redirect_chain"] = [r.url for r in response.history] + [response.url]
        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        out["text"] = soup.get_text(" ", strip=True)
    except Exception as exc:
        out["error"] = str(exc)
    return out


def check(category, name, status, expected, observed, details):
    return {
        "category": category,
        "check": name,
        "status": status,
        "expected": expected,
        "observed": observed,
        "details": details,
    }


def code_present(text, code):
    if not code:
        return False
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(code.upper())}(?![A-Z0-9])", (text or "").upper()))


def split_tnc_clauses(text):
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    clauses = re.split(r"(?<=[.!?;])\s+|\n+", cleaned)
    return [c.strip() for c in clauses if len(c.split()) >= 4]


def key_legal_tokens(text):
    patterns = [
        r"\b\d+(?:\.\d+)?\s?%",
        r"\b\$\s?\d+(?:\.\d{1,2})?",
        r"\b\d+\s*(?:day|days|jour|jours|week|weeks|semaine|semaines|month|months|mois)\b",
        r"\b\d{1,2}:\d{2}\s*(?:am|pm)?\b",
        r"\b\d+\s*(?:meal|meals|repas|box|boxes|commande|commandes|order|orders)\b",
    ]
    tokens = []
    for pattern in patterns:
        tokens.extend(re.findall(pattern, norm(text), flags=re.I))
    return list(dict.fromkeys(norm(t) for t in tokens))


def clause_similarity(clause, creative_text):
    c = norm(clause)
    t = norm(creative_text)
    if c in t:
        return 1.0
    words = [w for w in re.findall(r"[a-zà-ÿ0-9%$'-]+", c) if len(w) > 2]
    if not words:
        return 0.0
    hits = sum(1 for w in words if w in t)
    coverage = hits / len(words)
    # Similarity against windows is expensive; word coverage is more reliable for layout-broken PDF text.
    return coverage


def spelling_issues(text, language, brand):
    checker = SpellChecker(language="fr" if language == "French" else "en", distance=1)
    allowed = {
        "hellofresh", "chefsplate", "factor", "factormeals", "repasfactor", "qr", "faq", "bau",
        "add-ons", "addons", "auto-renewing", "autorenewing", "ready-to-heat", "meal-kit",
        "courrier", "promo", "promocode", "app", "url", "roc", "ccv", "cac",
    }
    if brand == "Chef's Plate":
        allowed.update({"chef's", "chefs", "plate"})
    cleaned = re.sub(r"https?://\S+|www\.\S+|\b\S+\.(?:ca|com|fr)\S*\b", " ", text or "", flags=re.I)
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’-]{2,}", cleaned)
    candidates = []
    for word in words:
        token = word.lower().replace("’", "'").strip("'")
        if token in allowed or re.search(r"\d", token):
            continue
        if word.isupper() and len(word) >= 5:
            continue
        candidates.append(token)
    return sorted(w for w in checker.unknown(candidates) if w not in allowed and len(w) >= 3)[:30]


def run_universal_qa(
    analyses,
    brand,
    language,
    promo_codes,
    tnc_text,
    required_phrases,
    offer_summary,
    qr_expected,
    expected_url,
    tnc_expected,
):
    combined_text = "\n".join(a.get("text", "") for a in analyses)
    all_qrs = list(dict.fromkeys(url for a in analyses for url in a.get("qr_urls", [])))
    checks = []

    for item in analyses:
        status = "PASS" if item.get("page_count", 0) > 0 else "FAIL"
        checks.append(check("File Quality", f"Readable file: {item['file_name']}", status, "File opens successfully", f"{item.get('page_count', 0)} page(s)", item.get("extraction_warning") or "File opened successfully."))
        if item.get("extraction_warning"):
            checks.append(check("File Quality", f"Selectable text: {item['file_name']}", "REVIEW", "Readable selectable text", f"{item.get('word_count', 0)} extracted words", item["extraction_warning"]))

    for code in promo_codes:
        matches = [a["file_name"] for a in analyses if code_present(a.get("text", ""), code)]
        checks.append(check("Promo Codes", f"Promo code: {code}", "PASS" if matches else "FAIL", code, ", ".join(matches) if matches else "Not found", "Each entered promo code must appear in at least one uploaded creative."))
    if not promo_codes:
        checks.append(check("Promo Codes", "Promo-code requirement", "PASS", "No promo codes supplied", "Not applicable", "No promo-code validation was requested."))

    if offer_summary.strip():
        similarity = clause_similarity(offer_summary, combined_text)
        checks.append(check("Offer & Required Copy", "Campaign offer summary", "PASS" if similarity >= .8 else ("REVIEW" if similarity >= .5 else "FAIL"), offer_summary, f"{round(similarity * 100)}% wording coverage", "Checks whether the core offer wording is represented across the uploaded creatives."))

    for phrase in required_phrases:
        found = norm(phrase) in norm(combined_text)
        checks.append(check("Offer & Required Copy", f"Required phrase: {phrase}", "PASS" if found else "FAIL", phrase, "Found" if found else "Missing", "Required phrases are supplied by the user and checked across all uploaded files."))
    if not required_phrases and not offer_summary.strip():
        checks.append(check("Offer & Required Copy", "Required-copy input", "REVIEW", "Offer summary or required phrases", "None supplied", "Add core offer wording or required phrases for stronger QA coverage."))

    if tnc_expected:
        if not tnc_text.strip():
            checks.append(check("Legal / T&Cs", "Reference T&Cs supplied", "FAIL", "Reference T&Cs", "No T&Cs supplied", "Paste or upload the approved T&Cs before running legal validation."))
        else:
            clauses = split_tnc_clauses(tnc_text)
            legal_tokens = key_legal_tokens(tnc_text)
            token_hits = [token for token in legal_tokens if token in norm(combined_text)]
            token_coverage = 100 if not legal_tokens else round(len(token_hits) / len(legal_tokens) * 100)
            checks.append(check("Legal / T&Cs", "Key legal values", "PASS" if token_coverage >= 90 else ("REVIEW" if token_coverage >= 65 else "FAIL"), ", ".join(legal_tokens) or "No numeric legal values detected", f"{token_coverage}% matched", "Compares discounts, dollar amounts, durations, times and order quantities from the supplied T&Cs."))

            meaningful = clauses[:40]
            clause_scores = [clause_similarity(c, combined_text) for c in meaningful]
            strong = sum(score >= .72 for score in clause_scores)
            clause_coverage = 100 if not meaningful else round(strong / len(meaningful) * 100)
            checks.append(check("Legal / T&Cs", "Reference T&C coverage", "PASS" if clause_coverage >= 80 else ("REVIEW" if clause_coverage >= 50 else "FAIL"), "Approved user-supplied T&Cs", f"{clause_coverage}% of key clauses represented", "This is a wording-coverage check, not legal advice. Layout and condensed legal copy may require human review."))
    else:
        checks.append(check("Legal / T&Cs", "T&C validation", "PASS", "Not required for this asset", "Skipped", "The user marked T&Cs as not required."))

    qr_page = {"ok": False, "final_url": "", "redirect_chain": [], "status_code": None, "error": "", "text": ""}
    if qr_expected:
        checks.append(check("QR & Landing Page", "QR code detected", "PASS" if all_qrs else "FAIL", "At least one QR code", ", ".join(all_qrs) if all_qrs else "None", "All uploaded creatives are scanned for QR codes."))
        if all_qrs:
            qr_page = fetch(all_qrs[0])
            checks.append(check("QR & Landing Page", "QR destination accessible", "PASS" if qr_page["ok"] else "FAIL", "HTTP 2xx", str(qr_page["status_code"] or qr_page["error"] or "No response"), "The first detected QR destination is followed through all redirects."))
            if expected_url.strip():
                approved_page = fetch(expected_url)
                qr_final = route_key(qr_page.get("final_url", ""))
                approved_final = route_key(approved_page.get("final_url", "") or expected_url)
                same = qr_final == approved_final
                chain_contains = route_key(expected_url) in [route_key(u) for u in qr_page.get("redirect_chain", [])]
                domain_ok = host(qr_page.get("final_url", "")).endswith(host(expected_url))
                passed = same or chain_contains or (domain_ok and qr_final[1] == approved_final[1])
                checks.append(check("QR & Landing Page", "QR reaches approved destination", "PASS" if passed else "FAIL", expected_url, qr_page.get("final_url") or "No final URL", "Tracking URLs are allowed. The QR must ultimately reach the same approved destination or pass through the approved route."))
    else:
        checks.append(check("QR & Landing Page", "QR requirement", "PASS", "QR not required", "Skipped", "QR validation was not requested for this campaign asset."))

    for item in analyses:
        issues = spelling_issues(item.get("text", ""), language, brand)
        status = "PASS" if not issues else "REVIEW"
        if item.get("word_count", 0) < 10:
            status = "REVIEW"
        checks.append(check("Spelling", f"Spelling review: {item['file_name']}", status, "No likely spelling errors", ", ".join(issues) if issues else ("Insufficient extracted text" if item.get("word_count", 0) < 10 else "No likely errors found"), "Automated spelling flags require human confirmation. Brand names, URLs and likely codes are excluded."))

    brand_terms = {
        "HelloFresh": ["hellofresh", "hello fresh"],
        "Chef's Plate": ["chef's plate", "chefs plate", "chefsplate"],
        "Factor": ["factor", "repas factor"],
    }[brand]
    brand_found = any(term in norm(combined_text) for term in brand_terms)
    checks.append(check("Branding", "Selected brand detected", "PASS" if brand_found else "REVIEW", brand, "Found" if brand_found else "Not detected in extracted text", "Logo-only or flattened creatives may require visual confirmation."))

    evidence = {
        "detected_qr_urls": all_qrs,
        "qr_final_url": qr_page.get("final_url", ""),
        "redirect_chain": qr_page.get("redirect_chain", []),
        "http_status": qr_page.get("status_code"),
        "expected_url": expected_url,
        "combined_word_count": len(re.findall(r"\b[\wÀ-ÿ'-]+\b", combined_text)),
    }
    return checks, evidence


def score_report(checks):
    category_scores = {}
    for category in CATEGORY_WEIGHTS:
        rows = [c for c in checks if c["category"] == category]
        if not rows:
            category_scores[category] = 100
            continue
        values = {"PASS": 100, "REVIEW": 65, "FAIL": 0}
        category_scores[category] = round(sum(values[r["status"]] for r in rows) / len(rows))

    active_weight = sum(CATEGORY_WEIGHTS.values())
    total = round(sum(category_scores[c] * CATEGORY_WEIGHTS[c] for c in CATEGORY_WEIGHTS) / active_weight)
    has_fail = any(c["status"] == "FAIL" for c in checks)
    has_review = any(c["status"] == "REVIEW" for c in checks)
    if total >= 90 and not has_fail and not has_review:
        status = "APPROVED"
    elif total >= 70 and not any(c["status"] == "FAIL" and c["category"] in {"Promo Codes", "Legal / T&Cs", "QR & Landing Page"} for c in checks):
        status = "REVIEW REQUIRED"
    else:
        status = "DO NOT RELEASE"
    return category_scores, total, status
