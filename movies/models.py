
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from datetime import timedelta


# -------------------------
# MOVIE MANAGEMENT
# -------------------------

class Genre(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Language(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Movie(models.Model):
    name = models.CharField(max_length=255)
    image = models.ImageField(upload_to="movies/")
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    cast = models.TextField()
    description = models.TextField(blank=True, null=True)

    genre = models.ManyToManyField(
        Genre, related_name='movies', blank=True
    )
    language = models.ManyToManyField(
        Language, related_name='movies', blank=True
    )

    duration = models.PositiveIntegerField(
        null=True, blank=True, help_text="Duration in minutes"
    )

    age_certification = models.CharField(
        max_length=10,
        choices=[
            ('U', 'U'),
            ('UA7+', 'UA 7+'),
            ('UA13+', 'UA 13+'),
            ('UA16+', 'UA 16+'),
            ('A', 'A'),
        ],
        default='U'
    )

    release_date = models.DateField(null=True, blank=True)
    trailer_url = models.URLField(blank=True, null=True)

    def __str__(self):
        return self.name


class MoviePoster(models.Model):
    movie = models.ForeignKey(
        Movie, on_delete=models.CASCADE, related_name='posters'
    )
    image = models.ImageField(upload_to='movie_posters/')

    def __str__(self):
        return f"{self.movie.name} - Poster"


class CastMember(models.Model):
    movie = models.ForeignKey(
        Movie, on_delete=models.CASCADE, related_name='cast_members'
    )
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=150, blank=True)
    photo = models.ImageField(upload_to='cast/', blank=True, null=True)

    def __str__(self):
        return f"{self.name} - {self.movie.name}"


# -------------------------
# THEATER AND SCREEN
# -------------------------

class Theater(models.Model):
    name = models.CharField(max_length=255)
    city = models.CharField(max_length=100, default='')
    address = models.TextField(blank=True)

    def __str__(self):
        return f"{self.name} - {self.city}"


class Screen(models.Model):
    theater = models.ForeignKey(
        Theater, on_delete=models.CASCADE, related_name='screens'
    )
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['theater', 'name'],
                name='unique_screen_per_theater'
            )
        ]

    def __str__(self):
        return f"{self.theater.name} - {self.name}"


class Seat(models.Model):
    screen = models.ForeignKey(
        Screen, on_delete=models.CASCADE, related_name='seats',
        null=True, blank=True
    )
    seat_number = models.CharField(max_length=10)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['screen', 'seat_number'],
                name='unique_seat_per_screen'
            )
        ]

    def __str__(self):
        return f"{self.seat_number}"


# -------------------------
# MOVIE SHOWS
# -------------------------

class MovieShow(models.Model):
    movie = models.ForeignKey(
        Movie, on_delete=models.CASCADE, related_name='shows'
    )
    screen = models.ForeignKey(
        Screen, on_delete=models.CASCADE, related_name='shows'
    )
    start_time = models.DateTimeField()
    ticket_price = models.DecimalField(
        max_digits=8, decimal_places=2,
        validators=[MinValueValidator(0)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [
            models.Index(
                fields=['start_time'],
                name='show_start_time_idx'
            ),
        ]

    @property
    def end_time(self):
        if self.movie.duration:
            return self.start_time + timedelta(
                minutes=self.movie.duration
            )
        return None

    def __str__(self):
        return f"{self.movie.name} - {self.screen} - {self.start_time}"


# -------------------------
# SHOW-SPECIFIC SEAT STATUS
# -------------------------

class ShowSeat(models.Model):

    class Status(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        HELD = 'HELD', 'Temporarily Reserved'
        BOOKED = 'BOOKED', 'Booked'

    show = models.ForeignKey(
        MovieShow, on_delete=models.CASCADE, related_name='show_seats'
    )
    seat = models.ForeignKey(
        Seat, on_delete=models.CASCADE, related_name='show_seats'
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE
    )
    held_by = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='held_show_seats'
    )
    hold_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['show', 'seat'],
                name='unique_seat_per_show'
            )
        ]
        indexes = [
            models.Index(
                fields=['show', 'status'],
                name='show_seat_status_idx'
            ),
        ]

    def __str__(self):
        return f"{self.show} - {self.seat.seat_number} ({self.status})"


# -------------------------
# BOOKINGS
# -------------------------

class Booking(models.Model):

    class Status(models.TextChoices):
        PENDING_PAYMENT = 'PENDING_PAYMENT', 'Pending Payment'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        EXPIRED = 'EXPIRED', 'Expired'

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='bookings'
    )
    show = models.ForeignKey(
        MovieShow, on_delete=models.PROTECT, related_name='bookings',
        null=True, blank=True
    )
    booked_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT
    )
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=['booked_at', 'status'],
                name='booking_date_status_idx'
            ),
        ]

    def __str__(self):
        return f"Booking #{self.id} - {self.user.username}"


class BookingSeat(models.Model):
    booking = models.ForeignKey(
        Booking, on_delete=models.CASCADE, related_name='booking_seats'
    )
    show_seat = models.ForeignKey(
        ShowSeat, on_delete=models.PROTECT, related_name='booking_seats'
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['booking', 'show_seat'],
                name='unique_show_seat_per_booking'
            )
        ]

    def __str__(self):
        return f"Booking #{self.booking_id} - {self.show_seat.seat.seat_number}"


# -------------------------
# PAYMENT
# -------------------------

class Payment(models.Model):

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        SUCCESS = 'SUCCESS', 'Successful'
        FAILED = 'FAILED', 'Failed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        REFUNDED = 'REFUNDED', 'Refunded'

    booking = models.ForeignKey(
        Booking, on_delete=models.CASCADE, related_name='payments'
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    gateway = models.CharField(max_length=30, default='SIMULATED')
    gateway_order_id = models.CharField(max_length=255, blank=True)
    transaction_id = models.CharField(max_length=255, blank=True)
    idempotency_key = models.CharField(
        max_length=255, unique=True, null=True, blank=True
    )
    failure_reason = models.TextField(blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(
                fields=['created_at', 'status'],
                name='payment_date_status_idx'
            ),
        ]

    def __str__(self):
        return f"Payment for Booking #{self.booking_id} - {self.status}"


# -------------------------
# REVIEWS AND RATINGS
# -------------------------

class Review(models.Model):
    movie = models.ForeignKey(
        Movie, on_delete=models.CASCADE, related_name='reviews'
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='movie_reviews'
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_verified = models.BooleanField(default=False)
    is_reported = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} - {self.movie.name}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['movie', 'user'],
                name='unique_review_per_user_movie'
            )
        ]


class ReviewReport(models.Model):
    review = models.ForeignKey(
        Review, on_delete=models.CASCADE, related_name='reports'
    )
    reported_by = models.ForeignKey(
        User, on_delete=models.CASCADE
    )
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['review', 'reported_by'],
                name='unique_report_per_user_review'
            )
        ]

    def __str__(self):
        return f"Report for {self.review.movie.name}"


# -------------------------
# TICKET EMAIL
# -------------------------

class TicketEmail(models.Model):

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name='ticket_email'
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Ticket email - Booking #{self.booking_id} ({self.status})"
