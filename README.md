# Review Feedback System

Linktree-style unique review pages with business customization and dashboard.

## Features
- Unique slug URL per business
- Clean light modern customer page
- Business can customize: name, accent color, logo, review platform + URL
- Dashboard with:
  - Basic insights
  - Feedback list with status + internal notes
  - Request public review (generates message)
  - Marketing permission tracking
  - Photo support

## Setup
```bash
pip install -r requirements.txt
python app.py
```

- Home: http://localhost:5000
- Customer page: http://localhost:5000/rawcollects
- Dashboard: http://localhost:5000/dashboard/rawcollects
- Settings: http://localhost:5000/dashboard/rawcollects/settings

Delete `feedback.db` if you get errors after updating.
