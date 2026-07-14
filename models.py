from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String, unique=True, nullable=False)
    password_hash = db.Column(db.String, nullable=False)
    role = db.Column(db.String, nullable=False)  # 'admin' / 'company' / 'student'

    student_profile = db.relationship(
        'Student', back_populates='user', uselist=False, cascade='all, delete-orphan'
    )
    company_profile = db.relationship(
        'Company', back_populates='user', uselist=False, cascade='all, delete-orphan'
    )


class Student(db.Model):
    __tablename__ = 'students'
    student_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    name = db.Column(db.String, nullable=False)
    department = db.Column(db.String, nullable=True)
    contact = db.Column(db.String, nullable=True)
    resume_path = db.Column(db.String, nullable=True)
    is_blacklisted = db.Column(db.Boolean, default=False, nullable=False)

    user = db.relationship('User', back_populates='student_profile')
    applications = db.relationship(
        'Application', back_populates='student', cascade='all, delete-orphan'
    )


class Company(db.Model):
    __tablename__ = 'companies'
    company_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    company_name = db.Column(db.String, nullable=False)
    hr_contact = db.Column(db.String, nullable=True)
    website = db.Column(db.String, nullable=True)
    description = db.Column(db.String, nullable=True)
    approval_status = db.Column(db.String, default='pending', nullable=False)  # pending / approved / rejected
    is_blacklisted = db.Column(db.Boolean, default=False, nullable=False)

    user = db.relationship('User', back_populates='company_profile')
    drives = db.relationship('Drive', back_populates='company', cascade='all, delete-orphan')


class Drive(db.Model):
    __tablename__ = 'drives'
    drive_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.company_id'), nullable=False)
    drive_name = db.Column(db.String, nullable=False)
    job_title = db.Column(db.String, nullable=False)
    job_description = db.Column(db.String, nullable=True)
    eligibility_criteria = db.Column(db.String, nullable=True)
    application_deadline = db.Column(db.DateTime, nullable=True)
    approval_status = db.Column(db.String, default='pending', nullable=False)  # pending / approved / rejected
    drive_status = db.Column(db.String, default='ongoing', nullable=False)     # ongoing / closed

    company = db.relationship('Company', back_populates='drives')
    applications = db.relationship(
        'Application', back_populates='drive', cascade='all, delete-orphan'
    )


class Application(db.Model):
    __tablename__ = 'applications'
    application_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.student_id'), nullable=False)
    drive_id = db.Column(db.Integer, db.ForeignKey('drives.drive_id'), nullable=False)
    application_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    status = db.Column(db.String, default='applied', nullable=False)  # applied/shortlisted/waiting/selected/rejected
    remark = db.Column(db.String, nullable=True)

    student = db.relationship('Student', back_populates='applications')
    drive = db.relationship('Drive', back_populates='applications')

    __table_args__ = (
        db.UniqueConstraint('student_id', 'drive_id', name='unique_application_per_drive'),
    )