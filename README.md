# Carewell - Healing livings

[![AI Ready](https://img.shields.io/badge/AI--Ready-yes-brightgreen?style=flat)](https://github.com/johnpapa/ai-ready)

## Ask our WellAI to order your needs.


<div align="center">
<img src="./carewell/assets/icon.png" alt="Carewell app icon" width="120">,


### Modern pharmacy order-management application

[![well AI](https://img.shields.io/badge/well_AI-purple?style=for-the-badge)]
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React Native](https://img.shields.io/badge/React_Native-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://reactnative.dev/)
[![Expo](https://img.shields.io/badge/Expo-000020?style=for-the-badge&logo=expo&logoColor=white)](https://expo.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

**Explore the Carewell catalog, maintain a basket, sign in with mobile OTP, submit fulfilment requests, and download pro-forma invoices.**
</div>

---

## Overview
Carewell is a full-stack pharmacy application built with a FastAPI backend and an Expo/React Native web and mobile client. 
It is designed for catalog browsing, account-based baskets, address and pickup management, pharmacy review workflows, Razorpay payment-link integration, and versioned PDF invoices.

> [!IMPORTANT]
> Explore the Carewell catalog, maintain a basket, sign in with mobile OTP, submit fulfilment requests, and download 
pro-forma invoices.
> The supplied medicine files are reference catalog data, not verified Carewell inventory. MRP values are reference 
> prices, stock fields are not live inventory, and the application must not be presented as a confirmed medicine-
> selling service until verified pharmacy data and operations are configured.

---

## Highlights

- An Smart Mobile and web UI APP let you Speaks with the Model From searching medicines 
to get them delivered to Your Doorstep.
- Product details with supplied composition, pack, manufacturer, image, and prescription metadata.
- Text search across medicine names, generics, diseases, and supplied descriptions.
- Razorpay hosted payment links and signature-verified webhook/refund handling.
- Department, dosage-form, concern, and regulatory-status filters.
- Anonymous basket preview and persistent authenticated baskets.
- Saved delivery addresses and pincode serviceability checks.
- Non-binding order requests with immutable item snapshots.
- Staff review queue and pharmacy-confirmed final pricing.
- Responsive light and dark storefront for web and mobile.
- Mobile-number OTP sessions with bearer authentication.
- Downloadable versioned pro-forma PDF invoices.
- Staff-managed pickup slots.
---

## Mobile & web UI Screenshots

| Home | Medicines |
|---|---|
| <img src="./Media/mobile-home.png" alt="Carewell mobile home screen" width="220"> | <img src="./Media/mobile-medicines.png" alt="Carewell mobile medicine catalog" width="220"> |

| Product details | Basket |
|---|---|
| <img src="./Media/mobile-product-details.png" alt="Carewell mobile product details" width="220"> | <img src="./Media/mobile-basket.png" alt="Carewell mobile basket" width="220"> |


| Web app UI |
|---|
| <img src="./Media/web-home.png" alt="Carewell Home" width="600"> |

---

## Prerequisites

Install the following on Windows:

- Python 3.11 or later
- Node.js and npm
- Expo go
- PostgreSQL
- A PostgreSQL role allowed to create databases and schemas

Optional for checkout testing:

- Razorpay account with API and webhook credentials

---

# Quick Start

```bash
# Clone the Repo
https://github.com/
cd - Project folder

Option 1: Auto Start App 

Initial cmds:
cd carewell
npm install - Install the dependcies of the project
npm audit  -  audit the modules 
cd .. Back to the Main foder
npm install - Intall the package.json from main folder 
npm run setup - Only once - when cloned first time
npm run dev -  Run the Application with both services in a single terminal

 
# EXPO_PUBLIC_API_URL Set the Url in the frontend .env file with your public IP address

# Run the {setup.js} file from the main folder

# Access the application Url from Terminal or Powershell


The launcher creates/updates the backend virtual environment, installs dependencies, and opens PowerShell 
windows for the API and Expo web client.

```
## Option 2: PowerShell Script

```powershell
cd scripts
.\run-project.ps1

```Useful variants:

```powershell
.\run-project.ps1 -BackendOnly
.\run-project.ps1 -MobileOnly
.\run-project.ps1 -MobilePlatform android
.\run-project.ps1 -MobilePlatform ios
.\run-project.ps1 -SkipInstall
```

---

## Manual Setup

### 1. Configure PostgreSQL

Copy the backend environment template:

```powershell
Copy-Item backend\.example_env backend\.env
```
Configure `backend/.env` with the local database credentials.

## Razorpay Configuration

Add credentials and a webhook secret to `backend/.env`:

```dotenv
RAZORPAY_KEY_ID=your-key-id
RAZORPAY_KEY_SECRET=your-key-secret
RAZORPAY_WEBHOOK_SECRET=your-webhook-secret
```

Configure Razorpay to send signed events to:

```text
POST /api/payments/razorpay/webhook
```

Payment creation is blocked until staff confirms item prices and availability. 
Raw payment credentials and card details are never stored.


### 2. Start the Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

API endpoints:

- Application: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 3. Start the Mobile/Web Client

```powershell
cd carewell
npm ci
npm start
```

The default web port is typically `http://localhost:8081`.

To call an API hosted elsewhere, set:

```powershell
$env:EXPO_PUBLIC_API_URL="http://127.0.0.1:8000"
```

### Android phone verification

For a physical phone, set `EXPO_PUBLIC_API_URL` to the computer's reachable
LAN address rather than `127.0.0.1`; the phone's localhost refers to the phone
itself. Keep the phone and computer on the same network and allow the backend
port through the computer firewall.

After changing native app configuration, rebuild and reinstall the Android
APK. The internal preview profile can be built with:

```powershell
cd carewell
npx eas-cli build --platform android --profile preview
```

---

## Import the Medicine Catalog

From the backend directory:

```powershell
python -m app.medicine_import "..\Processed Schema\Carewell_medicine_db.xlsx" "..\Processed Schema\medicines_part2.csv"
```

The importer validates source headers and loads both files in one transaction. Existing rows are updated by `med_url`; 
source workbook IDs are ignored. No catalog fields or missing medicine metadata are fabricated.

---

## Local OTP Testing

For development only, keep:

```dotenv
APP_ENV=development
PHARMACY_OTP_MODE=local
```

Request an OTP from `POST /api/auth/request-otp`. A development code is included only in the local-development response. 
This mode must not be used outside development and does not provide real SMS delivery.

---

## API Examples

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | API health check |
| `GET` | `/api/departments` | Catalog departments |
| `GET` | `/api/products/{medicine_id}` | Product detail |
| `POST` | `/api/auth/request-otp` | Request an OTP |
| `POST` | `/api/auth/verify-otp` | Create a session |
| `GET` | `/api/cart` | Restore a saved basket |
| `GET` | `/api/addresses` | List saved addresses |
| `POST` | `/api/orders` | Submit an order request |
| `GET` | `/api/orders/{order_id}/invoice.pdf` | Download an invoice PDF |

Full interactive documentation is available at `/docs`.

---

## Testing

Run the backend tests:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest
```

Run the carewell TypeScript check:
```powershell
cd carewell
npx tsc --noEmit
```

## License

A license file is included for the mobile application in [mobile/LICENSE](./mobile/LICENSE). Review project-wide licensing before redistribution.

## Copyright

Copyright (c) 2026 Carewell. All rights reserved.

The Carewell application name, original source code, branding, and project assets remain the property of their respective
rights holders. Third-party logos, libraries, catalog data, and trademarks are used under their respective licenses and
remain owned by their respective owners. Expo and other dependencies are subject to the terms in [mobile/LICENSE](./mobile/LICENSE)
and their included package licenses.
