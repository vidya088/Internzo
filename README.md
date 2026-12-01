# Youth Skill Development and Internship Finder App

**Course Code:** 1BCP308

## Overview
A web application that connects youth with skill development programs and internship opportunities. Youth can discover, save, and apply for listings; providers can post and manage opportunities; admins oversee and approve content.

---

## Tech Stack
| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python (Flask) |
| Authentication | Firebase Authentication |
| Database | Cloud Firestore |
| Version Control | GitHub |

---

## Roles
| Role | Description |
|---|---|
| `youth` | Browse, save, and apply for listings |
| `provider` | Post and manage skill/internship listings |
| `admin` | Approve/reject listings and manage users |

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
│   │   │   └── style.css  # Shared stylesheet
│   │   └── js/
│   │       ├── firebase_config.js # Firebase Web SDK config
│   │       └── main.js    # Shared client-side JS
│   ├── templates/
│   │   ├── base.html      # Shared layout & role navigation
│   │   └── index.html     # Base landing page
│   ├── __init__.py        # Flask app factory
│   └── firebase_config.py # Firebase Admin SDK initialization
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
