# Transactional email (production)

Live since 2026-12-05. Provider: Resend, through its SMTP endpoint (no new Composer dependency: the shared
production `vendor/` does not contain `resend/resend-php`, and Laravel's SMTP mailer is enough).

- Production `.env`: `MAIL_MAILER=smtp`, `MAIL_SCHEME=smtps`, `MAIL_HOST=smtp.resend.com`, `MAIL_PORT=465`,
  `MAIL_USERNAME=resend`, `MAIL_PASSWORD=<sending-only Resend key restricted to wpcaregrid.com>`,
  `MAIL_FROM_ADDRESS=hello@wpcaregrid.com`. The key is only in the production `.env` (`root:www-data 0640`).
- Domain `wpcaregrid.com` is verified at Resend (eu-west-1): DKIM `resend._domainkey`, return-path `send.` / `rsend.`
  CNAMEs, DMARC `v=DMARC1; p=none` (monitoring only; tighten to `quarantine` once real mail has been observed).
- Verified with a test message through the application (confined runtime profile) to Resend's sink address:
  status `delivered`.
- A `.env` change takes effect after a release or the manual config-cache rebuild in
  `docs/PRODUCTION_RUNTIME_JOBS.md`.
- Customer emails stay English until the customer language is stored at checkout (docs/LOCALIZATION.md).
- Rotate: create a new sending key in Resend, replace `MAIL_PASSWORD`, rebuild the config cache, delete the old key.
