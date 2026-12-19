# Diploma DEMO-2026-0102

DEMO DATA: a fictional institution and fictional graduates, made to show certificate verification with Mör.

- Issuer: Demo Institute of Records (fictional)
- Graduate: Dana Example
- Degree: BSc Applied Mathematics
- Date of award: 2026-12-20
- Final GPA: 3.88 of 4.00
- Certificate number: DEMO-2026-0102

The issuer sealed this certificate with four others in one Zcash testnet transaction (salted batch).
The graduate verifies it alone with its proof: python -m mor verify diploma-02.md --proof diploma-02.md.mor-proof.json
Anyone with the issuer's published viewing key confirms the issuer's wallet made the seal: python -m mor who ...
