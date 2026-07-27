# Campaign Guardian — Universal Campaign QA

A professional Streamlit QA workspace for HelloFresh, Chef's Plate and Factor campaigns across Direct Mail, Email, Paid Social, Organic Social, Inserts, Landing Pages, OOH and other channels.

## Main capabilities

- Upload one or many creative files
- Add any number of promotional codes with **+ Add another code**
- Paste or upload campaign-specific T&Cs
- Add an offer summary and exact required phrases
- Optionally require and validate QR codes
- Follow tracking redirects to the approved landing page
- Check spelling across readable creative text
- Export CSV and JSON audit reports
- Archive metadata by year, month and creative version

## Run locally on Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Notes

Image-only and outlined PDFs may not expose selectable text. The app flags these for review rather than pretending legal or spelling validation succeeded.
