from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

from models import db, User, Student, Company, Drive, Application

app = Flask(__name__)
app.config["SECRET_KEY"] = "placeme-secret-key-change-me"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///placeme.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)


# ---------------------------------------------------------------------------
# Database setup + admin seeding
# ---------------------------------------------------------------------------
def setup_database():
    """Create all tables and seed the pre-existing admin account."""
    db.create_all()

    # Admin must pre-exist (no admin registration allowed).
    # Create it once if it isn't already there.
    admin = User.query.filter_by(role="admin").first()
    if admin is None:
        admin = User(
            username="admin",
            password_hash=generate_password_hash("admin123"),
            role="admin",
        )
        db.session.add(admin)
        db.session.commit()


# ---------------------------------------------------------------------------
# Access-control helper
# ---------------------------------------------------------------------------
def require_role(role):
    """Check the logged-in user has the given role.

    Returns None if access is allowed, or a redirect (which the route should
    return immediately) if the user is not logged in or has the wrong role.
    """
    if not session.get("user_id"):
        flash("Please log in to continue.", "warning")
        return redirect(url_for("index"))
    if session.get("role") != role:
        flash("You are not authorized to view that page.", "danger")
        return redirect(url_for("index"))
    return None


def save_resume(resume_file, student_id):
    """Save an uploaded resume and return its path relative to the static folder."""
    if not resume_file or not resume_file.filename:
        return None

    upload_folder = os.path.join(app.root_path, "static", "uploads")
    os.makedirs(upload_folder, exist_ok=True)

    filename = f"resume_{student_id}.pdf"
    resume_file.save(os.path.join(upload_folder, filename))
    return f"uploads/{filename}"


def dashboard_for(role):
    """Return the dashboard endpoint name for a given role."""
    return {
        "admin": "admin_dashboard",
        "company": "company_dashboard",
        "student": "student_dashboard",
    }.get(role, "index")


# ---------------------------------------------------------------------------
# Landing / Login  (single route: GET shows form, POST processes login)
# ---------------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def index():
    # Already logged in? Send them to their own dashboard.
    if session.get("user_id"):
        return redirect(url_for(dashboard_for(session.get("role"))))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        user = User.query.filter_by(username=username).first()

        # Check the user exists and the password matches.
        if user is None or not check_password_hash(user.password_hash, password):
            flash("Invalid username or password.", "danger")
            return redirect(url_for("index"))

        # Role-specific gates: blacklist + company approval.
        if user.role == "student":
            if user.student_profile and user.student_profile.is_blacklisted:
                flash("Your account has been blacklisted. Contact the placement cell.", "danger")
                return redirect(url_for("index"))

        if user.role == "company":
            company = user.company_profile
            if company and company.is_blacklisted:
                flash("Your company account has been blacklisted.", "danger")
                return redirect(url_for("index"))
            if company and company.approval_status != "approved":
                flash("Your company account is awaiting admin approval.", "warning")
                return redirect(url_for("index"))

        # Success — store the essentials in the session.
        session["user_id"] = user.id
        session["role"] = user.role
        session["username"] = user.username

        flash("Logged in successfully.", "success")
        return redirect(url_for(dashboard_for(user.role)))

    # GET — show the login page.
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
@app.route("/register")
def register_choice():
    return render_template("register_choice.html")


@app.route("/register/student", methods=["GET", "POST"])
def register_student():
    if request.method == "POST":
        name = request.form.get("name")
        department = request.form.get("department")
        contact = request.form.get("contact")
        username = request.form.get("username")
        password = request.form.get("password")

        # Username must be unique across ALL roles (single users table).
        if User.query.filter_by(username=username).first():
            flash("That username is already taken. Please choose another.", "danger")
            return redirect(url_for("register_student"))

        # Create the auth row, then the student profile row.
        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="student",
        )
        db.session.add(user)
        db.session.commit()  # commit so user.id is available

        student = Student(
            user_id=user.id,
            name=name,
            department=department,
            contact=contact,
        )
        db.session.add(student)
        db.session.commit()  # commit so student.student_id exists

        # Resume upload is optional at registration.
        resume_path = save_resume(request.files.get("resume"), student.student_id)
        if resume_path:
            student.resume_path = resume_path
            db.session.commit()

        flash("Registration successful. You can now log in.", "success")
        return redirect(url_for("index"))

    return render_template("register_student.html")


@app.route("/register/company", methods=["GET", "POST"])
def register_company():
    if request.method == "POST":
        company_name = request.form.get("company_name")
        industry = request.form.get("industry")
        hr_contact = request.form.get("hr_contact")
        website = request.form.get("website")
        username = request.form.get("username")
        password = request.form.get("password")

        if User.query.filter_by(username=username).first():
            flash("That username is already taken. Please choose another.", "danger")
            return redirect(url_for("register_company"))

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="company",
        )
        db.session.add(user)
        db.session.commit()

        # Company starts as 'pending' — cannot log in until admin approves.
        company = Company(
            user_id=user.id,
            company_name=company_name,
            industry=industry,
            hr_contact=hr_contact,
            website=website,
            approval_status="pending",
        )
        db.session.add(company)
        db.session.commit()

        flash("Registration submitted. Await admin approval before logging in.", "info")
        return redirect(url_for("index"))

    return render_template("register_company.html")


# ---------------------------------------------------------------------------
# Dashboard stubs (fleshed out in later slices)
# ---------------------------------------------------------------------------
@app.route("/admin/dashboard")
def admin_dashboard():
    blocked = require_role("admin")
    if blocked:
        return blocked

    query = request.args.get("q", "").strip()

    # Approvals are a worklist - always show all pending, never filtered.
    pending_companies = Company.query.filter_by(approval_status="pending").all()
    pending_drives = Drive.query.filter_by(approval_status="pending").all()

    # The list sections get filtered when a search query is present.
    if query:
        like = f"%{query}%"

        # Companies match on name OR industry.
        companies = Company.query.filter(
            db.or_(Company.company_name.like(like), Company.industry.like(like))
        ).all()

        # Students match on name OR contact.
        students = Student.query.filter(
            db.or_(Student.name.like(like), Student.contact.like(like))
        ).all()

        # Drives match on drive name OR company name.
        drives = Drive.query.join(Company).filter(
            db.or_(Drive.drive_name.like(like), Company.company_name.like(like))
        ).all()

        # Applications match on student name OR company name.
        applications = Application.query.join(Student).join(Drive).join(Company).filter(
            db.or_(Student.name.like(like), Company.company_name.like(like))
        ).all()
    else:
        companies = Company.query.all()
        students = Student.query.all()
        drives = Drive.query.all()
        applications = Application.query.all()

    return render_template(
        "admin/admin_dashboard.html",
        query=query,
        pending_companies=pending_companies,
        pending_drives=pending_drives,
        companies=companies,
        students=students,
        drives=drives,
        applications=applications,
    )


@app.route("/admin/drive/<int:drive_id>")
def admin_drive_card(drive_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    drive = Drive.query.get(drive_id)
    if drive is None:
        flash("Drive not found.", "danger")
        return redirect(url_for("admin_dashboard"))
    return render_template("admin/admin_drive_card.html", drive=drive)


@app.route("/admin/application/<int:application_id>")
def admin_student_card(application_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    application = Application.query.get(application_id)
    if application is None:
        flash("Application not found.", "danger")
        return redirect(url_for("admin_dashboard"))
    return render_template("admin/admin_student_card.html", application=application)


@app.route("/admin/company/<int:company_id>/approve", methods=["POST"])
def admin_approve_company(company_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    company = Company.query.get(company_id)
    if company:
        company.approval_status = "approved"
        db.session.commit()
        flash(f"{company.company_name} has been approved.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/drive/<int:drive_id>/approve", methods=["POST"])
def admin_approve_drive(drive_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    drive = Drive.query.get(drive_id)
    if drive:
        drive.approval_status = "approved"
        db.session.commit()
        flash(f"Drive '{drive.drive_name}' has been approved.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/company/<int:company_id>/reject", methods=["POST"])
def admin_reject_company(company_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    company = Company.query.get(company_id)
    if company:
        company.approval_status = "rejected"
        db.session.commit()
        flash(f"{company.company_name} has been rejected.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/drive/<int:drive_id>/reject", methods=["POST"])
def admin_reject_drive(drive_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    drive = Drive.query.get(drive_id)
    if drive:
        drive.approval_status = "rejected"
        db.session.commit()
        flash(f"Drive '{drive.drive_name}' has been rejected.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/company/<int:company_id>/blacklist", methods=["POST"])
def admin_blacklist_company(company_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    company = Company.query.get(company_id)
    if company:
        company.is_blacklisted = True
        # Blacklisting a company cancels all its drives.
        for drive in company.drives:
            drive.drive_status = "closed"
        db.session.commit()
        flash(f"{company.company_name} has been blacklisted and its drives closed.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/student/<int:student_id>/blacklist", methods=["POST"])
def admin_blacklist_student(student_id):
    blocked = require_role("admin")
    if blocked:
        return blocked

    student = Student.query.get(student_id)
    if student:
        student.is_blacklisted = True
        db.session.commit()
        flash(f"{student.name} has been blacklisted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/company/dashboard")
def company_dashboard():
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    ongoing_drives = [d for d in company.drives if d.drive_status == "ongoing"]
    closed_drives = [d for d in company.drives if d.drive_status == "closed"]

    return render_template(
        "company/company_dashboard.html",
        company=company,
        ongoing_drives=ongoing_drives,
        closed_drives=closed_drives,
    )


@app.route("/company/drive/create", methods=["GET", "POST"])
def company_create_drive():
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()

    # Only approved companies can create drives.
    if company.approval_status != "approved":
        flash("Your account must be approved before creating drives.", "warning")
        return redirect(url_for("company_dashboard"))

    if request.method == "POST":
        deadline_str = request.form.get("application_deadline")
        deadline = None
        if deadline_str:
            deadline = datetime.strptime(deadline_str, "%Y-%m-%d")

        drive = Drive(
            company_id=company.company_id,
            drive_name=request.form.get("drive_name"),
            job_title=request.form.get("job_title"),
            job_description=request.form.get("job_description"),
            eligibility_criteria=request.form.get("eligibility_criteria"),
            application_deadline=deadline,
            approval_status="pending",   # admin must approve
            drive_status="ongoing",
        )
        db.session.add(drive)
        db.session.commit()
        flash("Drive created. Awaiting admin approval.", "success")
        return redirect(url_for("company_dashboard"))

    return render_template("company/company_create_drive.html")


@app.route("/company/drive/<int:drive_id>/complete", methods=["POST"])
def company_mark_complete(drive_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    drive = Drive.query.get(drive_id)
    # Make sure the drive belongs to this company.
    if drive and drive.company_id == company.company_id:
        drive.drive_status = "closed"
        db.session.commit()
        flash("Drive marked as complete.", "success")
    return redirect(url_for("company_dashboard"))


@app.route("/company/profile", methods=["GET", "POST"])
def company_profile():
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()

    if request.method == "POST":
        company.company_name = request.form.get("company_name")
        company.industry = request.form.get("industry")
        company.hr_contact = request.form.get("hr_contact")
        company.website = request.form.get("website")
        company.description = request.form.get("description")
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("company_dashboard"))

    return render_template("company/company_profile.html", company=company)


@app.route("/company/drive/<int:drive_id>/edit", methods=["GET", "POST"])
def company_edit_drive(drive_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    drive = Drive.query.get(drive_id)

    # A company may only edit its own drives.
    if drive is None or drive.company_id != company.company_id:
        flash("Drive not found.", "danger")
        return redirect(url_for("company_dashboard"))

    if request.method == "POST":
        drive.drive_name = request.form.get("drive_name")
        drive.job_title = request.form.get("job_title")
        drive.job_description = request.form.get("job_description")
        drive.eligibility_criteria = request.form.get("eligibility_criteria")

        deadline_str = request.form.get("application_deadline")
        if deadline_str:
            drive.application_deadline = datetime.strptime(deadline_str, "%Y-%m-%d")

        db.session.commit()
        flash("Drive updated.", "success")
        return redirect(url_for("company_dashboard"))

    return render_template("company/company_edit_drive.html", drive=drive)


@app.route("/company/drive/<int:drive_id>/remove", methods=["POST"])
def company_remove_drive(drive_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    drive = Drive.query.get(drive_id)

    if drive is None or drive.company_id != company.company_id:
        flash("Drive not found.", "danger")
        return redirect(url_for("company_dashboard"))

    # A drive with applications cannot be removed - it would destroy student history.
    if len(drive.applications) > 0:
        flash("Cannot remove a drive that has applications. Mark it as complete instead.", "warning")
        return redirect(url_for("company_dashboard"))

    db.session.delete(drive)
    db.session.commit()
    flash("Drive removed.", "success")
    return redirect(url_for("company_dashboard"))


@app.route("/company/drive/<int:drive_id>/applications")
def company_drive_applications(drive_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    drive = Drive.query.get(drive_id)

    if drive is None or drive.company_id != company.company_id:
        flash("Drive not found.", "danger")
        return redirect(url_for("company_dashboard"))

    applications = Application.query.filter_by(drive_id=drive.drive_id).all()

    return render_template(
        "company/company_drive_applications.html",
        drive=drive,
        applications=applications,
    )


@app.route("/company/application/<int:application_id>")
def company_review_application(application_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    application = Application.query.get(application_id)

    # A company may only review applications to its own drives.
    if application is None or application.drive.company_id != company.company_id:
        flash("Application not found.", "danger")
        return redirect(url_for("company_dashboard"))

    return render_template("company/company_review_application.html", application=application)


@app.route("/company/application/<int:application_id>/status", methods=["POST"])
def company_update_status(application_id):
    blocked = require_role("company")
    if blocked:
        return blocked

    company = Company.query.filter_by(user_id=session.get("user_id")).first()
    application = Application.query.get(application_id)

    if application is None or application.drive.company_id != company.company_id:
        flash("Application not found.", "danger")
        return redirect(url_for("company_dashboard"))

    application.status = request.form.get("status")
    application.remark = request.form.get("remark")
    db.session.commit()
    flash("Application status updated.", "success")
    return redirect(url_for("company_drive_applications", drive_id=application.drive_id))


@app.route("/student/dashboard")
def student_dashboard():
    blocked = require_role("student")
    if blocked:
        return blocked

    student = Student.query.filter_by(user_id=session.get("user_id")).first()

    # Students only see companies that are approved and not blacklisted.
    approved_companies = Company.query.filter_by(
        approval_status="approved", is_blacklisted=False
    ).all()

    # Of those, only show companies that actually have a drive to apply to
    # (a drive that is approved and still ongoing).
    companies = []
    for c in approved_companies:
        has_open_drive = False
        for d in c.drives:
            if d.approval_status == "approved" and d.drive_status == "ongoing":
                has_open_drive = True
        if has_open_drive:
            companies.append(c)

    applications = Application.query.filter_by(student_id=student.student_id).all()

    # "Recent Updates" = applications a company has acted on
    # (anything no longer at the default 'applied' status).
    updates = []
    for a in applications:
        if a.status != "applied":
            updates.append(a)

    return render_template(
        "student/student_dashboard.html",
        student=student,
        companies=companies,
        applications=applications,
        updates=updates,
    )


@app.route("/student/company/<int:company_id>")
def student_company_card(company_id):
    blocked = require_role("student")
    if blocked:
        return blocked

    company = Company.query.get(company_id)
    if company is None:
        flash("Company not found.", "danger")
        return redirect(url_for("student_dashboard"))

    # Only show drives that are approved and still ongoing.
    drives = [
        d for d in company.drives
        if d.approval_status == "approved" and d.drive_status == "ongoing"
    ]

    return render_template(
        "student/student_company_card.html",
        company=company,
        drives=drives,
    )


@app.route("/student/drive/<int:drive_id>")
def student_drive_card(drive_id):
    blocked = require_role("student")
    if blocked:
        return blocked

    student = Student.query.filter_by(user_id=session.get("user_id")).first()

    drive = Drive.query.get(drive_id)
    if drive is None:
        flash("Drive not found.", "danger")
        return redirect(url_for("student_dashboard"))

    # Has this student already applied to this drive?
    existing_application = Application.query.filter_by(
        student_id=student.student_id, drive_id=drive.drive_id
    ).first()

    return render_template(
        "student/student_drive_card.html",
        drive=drive,
        existing_application=existing_application,
    )


@app.route("/student/drive/<int:drive_id>/apply", methods=["POST"])
def student_apply(drive_id):
    blocked = require_role("student")
    if blocked:
        return blocked

    student = Student.query.filter_by(user_id=session.get("user_id")).first()
    drive = Drive.query.get(drive_id)

    if drive is None:
        flash("Drive not found.", "danger")
        return redirect(url_for("student_dashboard"))

    # Only approved, ongoing drives can be applied to.
    if drive.approval_status != "approved" or drive.drive_status != "ongoing":
        flash("This drive is not open for applications.", "warning")
        return redirect(url_for("student_dashboard"))

    # Prevent duplicate applications to the same drive.
    already = Application.query.filter_by(
        student_id=student.student_id, drive_id=drive.drive_id
    ).first()
    if already:
        flash("You have already applied to this drive.", "warning")
        return redirect(url_for("student_drive_card", drive_id=drive.drive_id))

    application = Application(
        student_id=student.student_id,
        drive_id=drive.drive_id,
        status="applied",
    )
    db.session.add(application)
    db.session.commit()
    flash("Application submitted.", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/student/profile", methods=["GET", "POST"])
def student_profile():
    blocked = require_role("student")
    if blocked:
        return blocked

    student = Student.query.filter_by(user_id=session.get("user_id")).first()

    if request.method == "POST":
        student.name = request.form.get("name")
        student.department = request.form.get("department")
        student.contact = request.form.get("contact")

        # Handle the resume upload (optional - only if a new file was chosen).
        resume_path = save_resume(request.files.get("resume"), student.student_id)
        if resume_path:
            student.resume_path = resume_path

        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("student_dashboard"))

    return render_template("student/student_profile.html", student=student)


@app.route("/student/history")
def student_history():
    blocked = require_role("student")
    if blocked:
        return blocked

    student = Student.query.filter_by(user_id=session.get("user_id")).first()
    applications = Application.query.filter_by(student_id=student.student_id).all()

    return render_template(
        "student/student_history.html",
        student=student,
        applications=applications,
    )



# Run
if __name__ == "__main__":
    with app.app_context():
        setup_database()
    app.run(debug=True)