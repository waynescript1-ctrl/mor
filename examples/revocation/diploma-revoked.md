# Diploma DEMO-2026-0199

DEMO DATA: a fictional institution and a fictional graduate, made to show revocation with Mör.

- Issuer: Demo Institute of Records (fictional)
- Graduate: Test Revoked
- Degree: BSc Applied Statistics
- Date of award: 2026-12-20
- Certificate number: DEMO-2026-0199

The issuer sealed this certificate on Zcash testnet and later withdrew it with a REVOKE record
(reason code issued-in-error). The file still matches its seal, so it proves it existed; verify and who
answer REVOKED and exit 1, so nobody should accept it as a valid diploma.

    python -m mor verify diploma-revoked.md --ufvk-file ../../proof/sealer.ufvk.txt --chain zecd --rpc <a watch-only wallet of that key>
    or offline: load seals.testnet.json and this file in the web checker
