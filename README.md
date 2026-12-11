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
│   │       ├── firebase_config.js # Firebase Web SDK config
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
4. Place your `serviceAccountKey.json` in the project root (do **not** commit this file).
5. Run the app:
   ```bash
   python run.py
   ```

Three.js, GSAP, and Lucide are loaded from CDNs; no additional Python or npm packages are required for the visual redesign. The 3D scene falls back to a CSS visual when WebGL or the Three.js CDN is unavailable.

## Tests
Run the module suites individually:
```bash
python -m unittest tests.test_youth_module
python -m unittest tests.test_provider
python -m unittest tests.test_listings
python -m unittest tests.test_admin
```
