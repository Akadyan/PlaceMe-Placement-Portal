# PlaceMe-Placement-Portal-Project
**MAD-1 Project — IIT Madras BS Degree Program**
---

## Overview

The aim is to build a role-based web application for managing campus recruitment. The application provides a centralized platform for the Institute Placement Cell (Admin), recruiting organizations (Companies), and graduating candidates (Students) to interact seamlessly while enforcing robust role-based access control.

The portal supports three roles:
- **Admin** — Institute Placement Cell
- **Company** — Recruiting organizations
- **Student** — Applicants

Built with Flask, SQLite, and Jinja2, following a strict role-based access model from registration through to placement history.

## Core Functionalities

* **Admin (Placement Cell):** Approves/rejects company registrations and placement drives, manages student records, and monitors overall placement data.
* **Company Portal:** Registers profiles, creates placement drives (job postings), views student applications, and updates shortlisting statuses.
* **Student Portal:** Manages profiles, browses approved placement drives, applies for jobs, and tracks application history in real-time.
* **System Integrity:** Prevents duplicate job applications and restricts platform access until official admin verification.
