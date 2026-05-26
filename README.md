# 🌱 Zero Hunger Platform

A Python/Flask web application connecting **food donors** with **receivers** to eliminate food waste and fight hunger.

---

## ✨ Features

| Feature | Details |
|---|---|
| **Role-based login** | Donor / Receiver / Admin — separate dashboards |
| **OTP Verification** | Email OTP sent every login via Gmail |
| **Donor Portal** | Add donations with source, food type, quantity, prep/expiry time, contact, GPS location |
| **Receiver Portal** | Post food requests with name, org, food needed, quantity, date, contact, GPS location |
| **Cross-visibility** | Donors see all receiver requests; Receivers see all donor donations |
| **Direct Contact** | Phone, email, WhatsApp links shown openly for quick connection |
| **Location Matching** | GPS-based distance calculation (Haversine formula) + radius filter (5–100 km) |
| **Google Maps Links** | One-click map for every listing |
| **Filters** | Filter by food type, source type, status, distance |
| **Delete Listings** | Users can delete their own donations/requests |
| **Admin Dashboard** | View/delete all users, donations, and requests (admin-only) |
| **Expiry Scheduler** | Auto-marks expired donations every 30 minutes |
| **Reverse Geocoding** | Address auto-fill from GPS using OpenStreetMap Nominatim (free) |

---

## 📁 Project Structure

```
zero_hunger/
├── app.py                  # Main Flask application
├── requirements.txt        # Python dependencies
├── .env                    # Configuration (create from this template)
├── zerohunger.db           # SQLite database (auto-created on first run)
└── templates/
    ├── base.html               # Master layout with role-aware nav
    ├── landing.html            # Public home page
    ├── register.html           # Sign up (donor or receiver)
    ├── login.html              # Login page
    ├── verify_otp.html         # OTP verification
    ├── email_otp.html          # OTP email template
    ├── donor_home.html         # Donor dashboard + my donations
    ├── donor_add.html          # Add donation form
    ├── donor_view_requests.html    # Donor sees receiver requests
    ├── receiver_home.html          # Receiver dashboard + my requests
    ├── receiver_add.html           # Post food request form
    ├── receiver_view_donations.html # Receiver sees donor donations
    ├── admin.html              # Admin-only dashboard
    └── 403.html                # Access denied page
```

---

## 🚀 How to Run

### Step 1 — Prerequisites
- Python 3.8+ installed
- pip installed

### Step 2 — Setup Virtual Environment (Recommended)
```bash
# Create virtual environment
python -m venv venv

# Activate it
# On Windows:
venv\Scripts\activate
# On Mac/Linux:
source venv/bin/activate
```

### Step 3 — Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 4 — Configure Email (for OTP)

**Gmail Setup:**
1. Log into your Gmail account
2. Go to **Google Account → Security → 2-Step Verification** → enable it
3. Then go to **Google Account → Security → App Passwords**
4. Select "Mail" and generate a 16-character app password
5. Edit the `.env` file:

```env
MAIL_USERNAME=your_gmail@gmail.com
MAIL_PASSWORD=abcd efgh ijkl mnop   ← paste 16-char app password here (no spaces)
ADMIN_EMAIL=admin@zerohunger.com
ADMIN_PASSWORD=Admin@123
```

> 💡 **If you skip email config**, the OTP will still appear as a flash message on screen (yellow warning) so login still works during development.

### Step 5 — Run the App
```bash
python app.py
```

### Step 6 — Open in Browser
```
http://localhost:5000
```

---

## 👤 User Accounts

### Admin Login
Use credentials from your `.env` file:
- **Email:** `admin@zerohunger.com`
- **Password:** `Admin@123`
- Admin is **not** OTP-verified (direct login)
- Admin dashboard is **only accessible** to admin role

### Donor / Receiver
1. Click **Sign Up** → choose **Donor** or **Receiver**
2. Fill registration form
3. Login → OTP sent to email → verify → dashboard

---

## 📍 Location Features

### How GPS Matching Works
1. On the donations/requests browse page, click **"📍 Find Nearby"**
2. Browser asks for location permission — **allow it**
3. Results filter to show only listings within your chosen radius (default 20 km)
4. Results are **sorted by distance** (nearest first)
5. Each listing shows **"X km away"** badge
6. Click **🗺️ View on Map** to open Google Maps

### Address Auto-fill
When adding a donation or request, click **"📍 Use My Location"** to:
- Auto-fill latitude/longitude from GPS
- Auto-fill the address field using **OpenStreetMap Nominatim** (free, no API key needed)

### Manual Coordinates
If GPS doesn't work, enter coordinates manually:
- Use [Google Maps](https://maps.google.com) → right-click any location → copy coordinates
- Default location is Chennai, India (13.0827, 80.2707)

---

## 💡 Location Ideas Implemented

| Idea | Implementation |
|---|---|
| GPS detection | Browser `navigator.geolocation` API |
| Distance calculation | Haversine formula (accurate great-circle distance) |
| Radius filtering | Server-side filter (5, 10, 20, 50, 100 km) |
| Sort by distance | Nearest-first sorting when location active |
| Address from GPS | OpenStreetMap Nominatim reverse geocoding |
| Map links | Direct Google Maps links for every listing |
| WhatsApp links | One-click WhatsApp contact for donors |

---

## 🔒 Role Access Control

| Page | Donor | Receiver | Admin | Public |
|---|---|---|---|---|
| Landing page | ✅ | ✅ | ✅ | ✅ |
| Register/Login | ✅ | ✅ | ✅ | ✅ |
| Donor dashboard | ✅ | ❌ | ❌ | ❌ |
| Add donation | ✅ | ❌ | ❌ | ❌ |
| View receiver requests | ✅ | ❌ | ❌ | ❌ |
| Receiver dashboard | ❌ | ✅ | ❌ | ❌ |
| Post food request | ❌ | ✅ | ❌ | ❌ |
| View donor donations | ❌ | ✅ | ❌ | ❌ |
| Admin dashboard | ❌ | ❌ | ✅ | ❌ |

---

## 🛠️ Tech Stack

- **Backend:** Python 3, Flask, Flask-SQLAlchemy, Flask-Mail
- **Database:** SQLite (zero setup)
- **Frontend:** Jinja2 templates, vanilla CSS, vanilla JS
- **Location:** Browser Geolocation API + OpenStreetMap Nominatim
- **Distance:** Haversine formula (built-in, no API key)
- **Email:** Gmail SMTP via Flask-Mail
- **Scheduler:** `schedule` library (expiry checker)

---

## 📧 Troubleshooting

**OTP not received?**
- Check spam/junk folder
- Ensure Gmail App Password is correct (not your regular password)
- Check terminal — the OTP is also printed as a flash warning in the browser

**Location not working?**
- Allow location in browser when prompted
- Use HTTPS or localhost (Chrome requires secure context for geolocation)
- Try manually entering coordinates

**Database errors?**
```bash
# Delete old DB and restart
rm zerohunger.db
python app.py
```

---

© 2025 Zero Hunger Platform — Making Every Meal Count 🌍
