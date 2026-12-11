# Youth Skill Development and Internship Finder App

**Course Code:** 1BCP308

## Overview
A web application that connects youth with skill development programs and internship opportunities. Youth can discover, save, apply, and track opportunities; providers can post listings and review applicants; admins oversee listing approval and provider verification, review platform profiles, and track applications. The Skills hub curates free courses and certifications across popular topics, with course matches personalized to a learner's profile.

The interface uses a responsive charcoal-and-gold design system. The landing page includes a Three.js hero with a static fallback; dashboards use lighter GSAP reveal/count-up motion and Lucide icons.

---

## Tech Stack
| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Backend | Python (Flask) |
| Authentication | Firebase Authentication |
| Database | Cloud Firestore |
| 3D and motion | Three.js, GSAP, Lucide Icons (CDN) |
| Version Control | GitHub |

---

## Roles
| Role | Description |
|---|---|
| `youth` | Profile-based opportunity matches, free courses, saved listings, applications, and deadline tracking |
| `provider` | Organization profile, opportunity management, and applicant tracking for owned listings |
| `admin` | Listing moderation, provider verification, searchable youth directory with Firebase Auth enable/disable, and application tracking |

---

## Firestore Collections

### `users`
Stores registered youth profiles.
| Field | Type | Description |
|---|---|---|
| `name` | string | Full name |
| `email` | string | Email address |
| `role` | string | `youth`, `provider`, or `admin` |
| `education` | string | Highest education level |
| `skills` | array | List of skills |
| `interests` | array | Areas of interest |
| `preferredLocation` | string | Preferred work location |

### `providers`
Stores organization/provider profiles.
| Field | Type | Description |
|---|---|---|
| `organizationName` | string | Name of the organization |
| `contact` | string | Contact email or phone |
| `location` | string | Organization location |
| `verificationStatus` | string | `pending`, `verified`, or `rejected` |

### `listings`
Stores internship and skill development listings.
| Field | Type | Description |
|---|---|---|
| `providerId` | string | Reference to the provider |
| `title` | string | Listing title |
| `description` | string | Full description |
| `type` | string | `internship` or `skill-development` |
| `skills` | array | Required skills |
| `eligibility` | string | Eligibility criteria |
| `duration` | string | Duration of the program |
| `deadline` | timestamp | Application deadline |
| `location` | string | Location of opportunity |
| `status` | string | `pending`, `approved`, `rejected`, or `removed` |

### `saved`
Tracks listings saved by youth users.
| Field | Type | Description |
|---|---|---|
| `userId` | string | Reference to the user |
| `listingId` | string | Reference to the listing |

### `applications`
Tracks applications submitted by youth users.
| Field | Type | Description |
|---|---|---|
| `userId` | string | Reference to the user |
| `listingId` | string | Reference to the listing |
| `appliedOn` | timestamp | Date of application |
| `status` | string | Application status |

---

## Project Structure
```
Youth-Skill-Internship-Finder/
├── app/
│   ├── static/
│   │   ├── css/
│   │   │   ├── style.css  # Shared charcoal-and-gold design system
│   │   │   └── skills.css
│   │   └── js/
│   │       ├── firebase_config.js # Firebase Web SDK client factory
│   │       ├── main.js    # Shared client-side interactions
│   │       ├── animations.js
│   │       └── hero-scene.js
│   ├── templates/
│   │   ├── base.html      # Shared layout & role navigation
│   │   ├── index.html     # Landing page
│   │   ├── skills/        # Free learning catalogue
│   │   ├── youth/
│   │   ├── provider/
│   │   └── admin/
│   ├── __init__.py        # Flask app factory
│   └── firebase_config.py # Firebase Admin SDK initialization
├── tests/
│   ├── test_youth_module.py
│   ├── test_provider.py
│   ├── test_listings.py
│   └── test_admin.py
├── .gitignore
├── requirements.txt
├── README.md
└── run.py                 # App entry point
```

## Setup Instructions
1. Clone the repository
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate   # Windows
   source venv/bin/activate # macOS/Linux
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure Firebase Admin credentials locally using either `FIREBASE_SERVICE_ACCOUNT_JSON` (the complete service-account JSON object) or a `serviceAccountKey.json` file in the project root. Do **not** commit either credential.
5. Run the app:
   ```bash
   python run.py
   ```

Three.js, GSAP, and Lucide are loaded from CDNs; no additional Python or npm packages are required for the visual redesign. The 3D scene falls back to a CSS visual when WebGL or the Three.js CDN is unavailable.

## Render Deployment

The repository includes a Render Blueprint in `render.yaml`. It creates a free Python web service from the `main` branch, installs `requirements.txt`, and starts the app with Gunicorn on Render's assigned `$PORT`. The `.python-version` file selects Python 3.11.

1. Push the `main` branch to GitHub and sign in to [Render](https://render.com/) with GitHub.
2. Select **New +** → **Blueprint** (to use `render.yaml`) or **New +** → **Web Service** and connect this repository and the `main` branch.
3. If creating a Web Service manually, use:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn run:app --workers 1 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT`
   - Instance type: **Free**
4. Add the environment variables below in the service's **Environment** settings. Render generates `FLASK_SECRET_KEY` from the Blueprint; if configuring manually, use a unique random value.
5. Paste the complete Firebase service-account JSON into `FIREBASE_SERVICE_ACCOUNT_JSON` as a secret value. Enter the Firebase Web SDK values from **Firebase Console → Project settings → General** for the remaining Firebase variables. Never put service-account JSON in a browser config or commit it to GitHub.
6. Deploy and wait for the `/health` check to pass. Copy the `https://<service-name>.onrender.com` address from the Render service page and test the public pages, login, registration, and Firestore-backed actions.

Required Render environment variables:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `FLASK_SECRET_KEY` | Strong unique secret; generated automatically by the Blueprint |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Full Firebase Admin service-account JSON; secret |
| `FIREBASE_API_KEY` | Firebase Web API key |
| `FIREBASE_AUTH_DOMAIN` | Firebase Auth domain, typically `<project-id>.firebaseapp.com` |
| `FIREBASE_PROJECT_ID` | Firebase project ID |
| `FIREBASE_APP_ID` | Firebase Web app ID |
| `FIREBASE_MESSAGING_SENDER_ID` | Firebase messaging sender ID |
| `FIREBASE_STORAGE_BUCKET` | Firebase Storage bucket |

Render supplies `PORT`; do not set it yourself. Firebase Authentication's authorized domains must include the deployed `onrender.com` hostname (configure this in **Firebase Console → Authentication → Settings → Authorized domains**). Firebase/Firestore usage and Firebase project billing or quotas are separate from Render hosting. Render Free services can spin down after inactivity and are intended for hobby/testing rather than production workloads; the first request after idle may take about a minute.

## Tests
Run the module suites individually:
```bash
python -m unittest tests.test_youth_module
python -m unittest tests.test_provider
python -m unittest tests.test_listings
python -m unittest tests.test_admin
python -m unittest tests.test_deployment_config
```
