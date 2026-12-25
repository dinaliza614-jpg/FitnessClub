from datetime import datetime
from flask_login import UserMixin
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.orm import relationship
from app import db


class Client(db.Model):
    __tablename__ = "clients"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False, unique=True)
    email = db.Column(db.String(254), unique=True)
    subscriptions = relationship("Subscription", back_populates="client")
    bookings = relationship("Booking", back_populates="client", overlaps="subscription")
    archive_record = relationship("ClientArchive", back_populates="client", uselist=False, cascade="all, delete-orphan")


class ClientArchive(db.Model):
    """Archive marker; client business records remain intact."""
    __tablename__ = "client_archives"
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    archived_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    archived_by = db.Column(db.String(120), nullable=False)
    client = relationship("Client", back_populates="archive_record")


class Employee(UserMixin, db.Model):
    __tablename__ = "employees"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, unique=True)
    email = db.Column(db.String(254), unique=True, nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    role = db.Column(db.String(20), nullable=False, default="visitor")
    client_id = db.Column(ForeignKey("clients.id"), unique=True, nullable=True)
    trainer_id = db.Column(ForeignKey("trainers.id"), unique=True, nullable=True)
    client = relationship("Client", foreign_keys=[client_id])
    trainer_profile = relationship("Trainer", foreign_keys=[trainer_id])


class Trainer(db.Model):
    __tablename__ = "trainers"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    specialization = db.Column(db.String(100))
    trainings = relationship("Training", back_populates="trainer")


class Subscription(db.Model):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_subscription_dates"),
        CheckConstraint("status IN ('active', 'frozen', 'expired', 'cancelled')", name="ck_subscription_status"),
        CheckConstraint("visit_limit IS NULL OR visit_limit > 0", name="ck_subscription_visit_limit"),
        CheckConstraint("visits_used >= 0", name="ck_subscription_visits_used"),
        UniqueConstraint("id", "client_id", name="uq_subscription_id_client"),
    )
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(ForeignKey("clients.id"), nullable=False)
    plan_name = db.Column(db.String(100), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    visit_limit = db.Column(db.Integer)
    visits_used = db.Column(db.Integer, nullable=False, default=0)
    client = relationship("Client", back_populates="subscriptions")
    bookings = relationship("Booking", back_populates="subscription", overlaps="bookings,client")
    freezes = relationship("SubscriptionFreeze", back_populates="subscription")


class SubscriptionFreeze(db.Model):
    __tablename__ = "subscription_freezes"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_freeze_dates"),
        CheckConstraint("status IN ('active', 'completed', 'cancelled')", name="ck_freeze_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    subscription_id = db.Column(ForeignKey("subscriptions.id"), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    subscription = relationship("Subscription", back_populates="freezes")


class Training(db.Model):
    __tablename__ = "trainings"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_training_capacity"),
        CheckConstraint("duration_minutes > 0", name="ck_training_duration"),
    )
    id = db.Column(db.Integer, primary_key=True)
    trainer_id = db.Column(ForeignKey("trainers.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    training_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    trainer = relationship("Trainer", back_populates="trainings")
    bookings = relationship("Booking", back_populates="training")


class Booking(db.Model):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'cancelled', 'attended', 'missed')", name="ck_booking_status"),
        ForeignKeyConstraint(["subscription_id", "client_id"], ["subscriptions.id", "subscriptions.client_id"], name="fk_booking_subscription_client"),
        UniqueConstraint("client_id", "training_id", name="uq_booking_client_training"),
    )
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(ForeignKey("clients.id"), nullable=False)
    subscription_id = db.Column(db.Integer, nullable=False)
    training_id = db.Column(ForeignKey("trainings.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    client = relationship("Client", back_populates="bookings", overlaps="bookings")
    subscription = relationship("Subscription", back_populates="bookings", overlaps="bookings,client")
    training = relationship("Training", back_populates="bookings")
    attendance = relationship("Attendance", back_populates="booking", uselist=False)


class IndividualSession(db.Model):
    """One-to-one appointment between a trainer and a client."""
    __tablename__ = "individual_sessions"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_individual_session_duration"),
        CheckConstraint("status IN ('planned', 'cancelled', 'completed')", name="ck_individual_session_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    trainer_id = db.Column(ForeignKey("trainers.id"), nullable=False, index=True)
    client_id = db.Column(ForeignKey("clients.id"), nullable=False, index=True)
    session_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    note = db.Column(db.String(500))
    status = db.Column(db.String(20), nullable=False, default="planned")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    trainer = relationship("Trainer")
    client = relationship("Client")


class Attendance(db.Model):
    __tablename__ = "attendance"
    __table_args__ = (CheckConstraint("status IN ('present', 'absent', 'late')", name="ck_attendance_status"),)
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(ForeignKey("bookings.id"), nullable=False, unique=True)
    status = db.Column(db.String(20), nullable=False)
    recorded_by = db.Column(ForeignKey("employees.id"), nullable=False)
    recorded_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    booking = relationship("Booking", back_populates="attendance")


class ActionLog(db.Model):
    __tablename__ = "action_logs"
    id = db.Column(db.Integer, primary_key=True)
    occurred_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(80), nullable=False, index=True)
    entity_id = db.Column(db.Integer, nullable=True, index=True)
    result = db.Column(db.String(20), nullable=False, default="success")
    actor = db.Column(db.String(120), nullable=False, default="Локальный пользователь")
    old_values = db.Column(db.Text)
    new_values = db.Column(db.Text)


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (CheckConstraint("event_type IN ('booking_created', 'booking_cancelled', 'training_assigned', 'role_changed', 'account_blocked', 'account_unblocked')", name="ck_notification_event_type"),)
    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = db.Column(db.String(40), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    recipient = relationship("Employee", backref="notifications")
