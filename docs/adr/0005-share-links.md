# 0005: Share links carry the automation in the URL

- Status: Accepted
- Date: 2026-12-02

## Decision
Payload = base64url(raw DEFLATE(minified JSON)). Two forms: `routineforge://import?d=<payload>`
(opens the app) and `https://ashtonantony28.github.io/routineforge/i/#<payload>` (gallery import
page; works from any QR scanner and never sends the payload to a server because it follows `#`).

## Consequences
No backend is needed. Every library automation fits in a QR code (tested: links under 2,900 chars).
