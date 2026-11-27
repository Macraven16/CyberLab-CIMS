# Institutional logo

Place the official **Ghana Police Service crest** here as `logo.png`:

    api/brand/logo.png

- Use the authorised artwork supplied by GPS Public Affairs / your unit (PNG, transparent background, ~600×600 px).
- It is picked up automatically, with no restart needed, by the web portal (sidebar and login page) and by the letterhead on every generated PDF report.
- Until the file is present, a neutral navy-and-gold "GPS" placeholder emblem is shown instead.
- To use a file elsewhere, set `BRAND_LOGO_PATH=/absolute/path/logo.png` in `.env.native` / `.env.local`.

Other branding text can be overridden with environment variables: `BRAND_ORG`, `BRAND_UNIT`, `BRAND_SHORT`, `BRAND_REF_PREFIX`, `BRAND_CLASSIFICATION`.
