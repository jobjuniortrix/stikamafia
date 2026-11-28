# StikaMafia × PlugShop — Landing Page

A complete, dependency-free one-page conversion site built from the supplied blueprint. StikaMafia is the primary experience; PlugShop is retained as the parent brand identity.

## What is working

- Full 12-section conversion journey: announcement, navigation, hero, product categories, starter offers, benefits, portfolio, ordering steps, honest review state, lead form, location/contact and footer.
- Source-specific WhatsApp CTAs using `254714929896`, including floating desktop button and sticky mobile order bar.
- Functional lead form with client + server validation, Kenyan phone normalization, consent, honeypot, rate limiting, duplicate prevention, timestamp/source capture, success state and WhatsApp continuation.
- Leads are stored in `data/leads.db` (SQLite). Optional webhook and SMTP email delivery can be configured.
- Protected `/admin` dashboard with CSV export when `ADMIN_TOKEN` is set.
- Local conversion event tracking for all `data-track` controls plus optional GA4 event forwarding.
- Responsive AVIF/WebP/JPEG images, lazy loading, explicit dimensions, semantic HTML, JSON-LD LocalBusiness data, Open Graph metadata, canonical URL, `robots.txt`, `sitemap.xml` and Search Console verification placeholder.
- FAQ accordion, portfolio filters, QR code to WhatsApp, downloadable print-ready QR lockup, privacy notice draft and pre-launch setup page.
- No fabricated customer testimonials, client logos, discounts, stock claims or turnaround guarantees.

## Run it

Prerequisites: Python 3.10+ on Windows, plus Pillow for asset generation.

```powershell
cd "C:\Users\MISTATRIX\Documents\PROJECTS\Web_Apps\StikaMafia Landing Page\StikaMafia Site\stikamafia"
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python server.py
# Open http://localhost:3000
```

If PowerShell blocks virtual environment activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and activate again.

For the protected lead dashboard:

```powershell
$env:ADMIN_TOKEN="replace-with-a-long-random-token"
python server.py
# Open /admin and paste the same token
```

The server binds to `0.0.0.0` and uses `PORT` (default `3000`) and `HOST` environment variables.

## Configure before launch

Edit `config.json` or use environment variables. Private fields are never exposed in `/config.js`.

| Setting | Config key | Environment variable |
| --- | --- | --- |
| Production URL | `siteUrl` | `STIKAMAFIA_SITE_URL` |
| GA4 measurement ID | `gaMeasurementId` | `GA_MEASUREMENT_ID` |
| Search Console token | `googleSiteVerification` | `GOOGLE_SITE_VERIFICATION` |
| Lead webhook | `leadWebhookUrl` | `LEAD_WEBHOOK_URL` |
| Admin token | `adminToken` | `ADMIN_TOKEN` |
| SMTP host/port/user/password/from/to | `smtp.*` | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TO` |

`config.json → links` holds verified Facebook, Instagram, TikTok, WhatsApp Channel, Google Reviews and Google Maps URLs. Facebook, Instagram, TikTok, WhatsApp Channel, Google Reviews and the PlugShop Maps pin are configured. Business hours remain unpublished until confirmed.

### Leads

The demo stores leads locally in `data/leads.db`. For production, configure at least one of:

- `LEAD_WEBHOOK_URL` — receives a JSON `POST` for each new lead.
- `SMTP_*` — sends a plain-text email notification.

Webhook delivery requires an HTTPS public URL. Private, loopback, link-local and reserved destinations are rejected, and HTTP redirects are not followed.

Even if external delivery fails, the lead remains in SQLite and the visitor sees a success state. Delivery status is visible in `/admin`. Keep `data/leads.db`, CSV exports and environment variables private.

## Replace placeholder assets

The hero, Custom Print & Cut, Business Branding, Event Stickers, Reseller, Sticker Sheets, Laptop, Phone Case, Branded Packaging, Event Prints, and Fabric & Apparel work samples use supplied project photographs, with responsive AVIF/WebP variants. The other generated visuals are **concept images**, not real StikaMafia photographs. Replace the remaining source JPGs in `assets/` with 15–25 approved real product photos, then run:

```bash
python build_assets.py
```

This regenerates responsive AVIF/WebP files, the OG image, favicon and QR assets. It requires Pillow; `segno` is optional for QR regeneration.

Install the optional asset tools on Windows with:

```powershell
python -m pip install Pillow segno
```

Also replace:

- `assets/stikamafia-logo.svg` — updated official StikaMafia vector logo.
- `assets/plugshop-logo.svg` — updated PlugShop parent-brand vector logo.
- `assets/og-image.jpg` — regenerated from the hero image.
- `privacy.html` — draft notice; get it reviewed before launch.

Supply through `config.json` or the page content: verified social URLs, approved guide prices and 3–6 genuine reviews. Business hours are intentionally omitted because they were not confirmed.

## Main files

| File | Purpose |
| --- | --- |
| `index.html` | Complete landing page, SEO metadata and structured data |
| `styles.css` | Mobile-first design system and responsive layout |
| `app.js` | WhatsApp links, validation, form submission, filters, analytics and UI behavior |
| `server.py` | Static server, lead API, event API, admin API, SEO endpoints and CSP |
| `config.json` | Public site configuration and private delivery settings |
| `config.js` | Static fallback for opening `index.html` without the server |
| `admin.html` / `admin.js` | Token-protected lead dashboard and CSV export |
| `setup.html` | Developer handover checklist |
| `privacy.html` | Draft privacy notice |
| `build_assets.py` | Image/QR/OG asset preparation |
| `assets/` | Responsive images, logos, QR code, favicon and print-ready QR PDF |
| `data/leads.db` | Created at runtime; leads and local analytics events |

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Landing page |
| `GET` | `/config.js` | Public runtime config generated from `config.json` |
| `POST` | `/api/leads` | Validate, de-duplicate and save a quotation request |
| `POST` | `/api/events` | Save a non-identifying conversion event |
| `GET` | `/admin` | Lead dashboard |
| `GET` | `/admin/api/leads` | Recent leads and counts; requires `Authorization: Bearer <ADMIN_TOKEN>` |
| `GET` | `/admin/api/events` | Analytics summary; requires admin token |
| `GET` | `/admin/api/leads.csv` | CSV export; requires admin token |
| `GET` | `/robots.txt`, `/sitemap.xml`, `/health` | SEO and health endpoints |

Example test:

```bash
curl -X POST http://localhost:3000/api/leads \
  -H 'Content-Type: application/json' \
  -d '{"fullName":"Test Customer","whatsappNumber":"0714 929 896","service":"custom-stickers","quantity":"50","description":"Testing custom laptop stickers with a logo.","preferredContact":"whatsapp","consent":true,"source":"readme"}'
```

## Analytics labels

WhatsApp and CTA clicks use labels including `hero_whatsapp`, `nav_whatsapp`, `mobile_menu_whatsapp`, `product_whatsapp`, `reseller_whatsapp`, `offer_whatsapp`, `quote_whatsapp`, `floating_whatsapp`, `sticky_whatsapp`, `contact_whatsapp` and `footer_whatsapp`. Events are stored locally and forwarded to GA4 as `whatsapp_click` / `generate_lead` when a measurement ID is configured. No personal form fields are sent to GA4.

## Acceptance checklist

**Done in this workspace**

- [x] Mobile-first StikaMafia design with consistent palette and typography
- [x] StikaMafia primary brand; PlugShop parent identity in footer/hero
- [x] All navigation and internal anchors
- [x] Product-specific WhatsApp prefilled messages
- [x] Floating and sticky WhatsApp CTAs
- [x] Functional lead form with success/error/duplicate states
- [x] Kenyan phone validation and consent
- [x] Lead timestamp, source/UTM capture and local persistence
- [x] Admin dashboard and CSV export behind a token
- [x] Portfolio category filters and image descriptions
- [x] FAQ, QR integration and WhatsApp QR print asset
- [x] Unique title/meta description, canonical, Open Graph and LocalBusiness JSON-LD
- [x] Descriptive alt text, responsive AVIF/WebP images and lazy loading
- [x] `robots.txt`, `sitemap.xml` and Search Console verification field
- [x] Local click analytics plus GA4-ready configuration
- [x] Privacy notice draft with consent language
- [x] Source code and basic update instructions delivered

**Requires business assets/accounts before launch**

- [x] Official StikaMafia and PlugShop logos
- [ ] 15–25 real, approved product/project photographs
- [ ] 3–6 genuine reviews to display
- [x] Google Business Profile review link
- [x] Verified Facebook profile
- [x] Verified Instagram profile
- [x] Verified TikTok profile
- [x] WhatsApp Channel, Google Reviews link and PlugShop Maps pin
- [ ] Confirm business hours before publishing
- [ ] Confirmed published prices and quotation rules
- [ ] Registered domain, HTTPS hosting, GitHub/deployment access
- [ ] Production email/database destination, backups and retention policy
- [ ] GA4 and Search Console account IDs/verification
- [ ] Android, iPhone and desktop testing on the production URL

The site is ready as a functional demo and handover package. Do not publish it as final until the pending assets and verified business details are supplied.
#   s t i k a m a f i a  
 