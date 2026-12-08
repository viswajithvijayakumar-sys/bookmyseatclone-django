
from django.contrib import admin
from .models import (
    Movie, Genre, Language, MoviePoster, CastMember,
    Theater, Screen, Seat, MovieShow, ShowSeat,
    Booking, BookingSeat, Payment, Review, ReviewReport
)


# MOVIE MANAGEMENT

class MoviePosterInline(admin.TabularInline):
    model = MoviePoster
    extra = 1


class CastMemberInline(admin.TabularInline):
    model = CastMember
    extra = 1


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'rating', 'duration',
        'age_certification', 'release_date'
    )
    search_fields = ('name', 'description')
    list_filter = ('genre', 'language', 'age_certification')
    filter_horizontal = ('genre', 'language')
    inlines = [MoviePosterInline, CastMemberInline]


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


# THEATER MANAGEMENT

@admin.register(Theater)
class TheaterAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'address')
    search_fields = ('name', 'city', 'address')


@admin.register(Screen)
class ScreenAdmin(admin.ModelAdmin):
    list_display = ('name', 'theater')
    list_filter = ('theater',)
    search_fields = ('name', 'theater__name')


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ('seat_number', 'screen')
    list_filter = ('screen__theater', 'screen')
    search_fields = ('seat_number',)


# SHOW MANAGEMENT

@admin.register(MovieShow)
class MovieShowAdmin(admin.ModelAdmin):
    list_display = (
        'movie', 'screen', 'start_time',
        'ticket_price', 'is_active'
    )
    list_filter = ('is_active', 'screen__theater', 'start_time')
    search_fields = ('movie__name', 'screen__name')


@admin.register(ShowSeat)
class ShowSeatAdmin(admin.ModelAdmin):
    list_display = (
        'show', 'seat', 'status', 'held_by', 'hold_expires_at'
    )
    list_filter = ('status', 'show__screen__theater')
    search_fields = ('seat__seat_number', 'show__movie__name')


# BOOKING MANAGEMENT

class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'show', 'status',
        'total_amount', 'booked_at'
    )
    list_filter = ('status', 'booked_at')
    search_fields = (
        'user__username', 'user__email',
        'show__movie__name'
    )
    inlines = [BookingSeatInline]


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ('booking', 'show_seat')
    search_fields = (
        'booking__user__username',
        'show_seat__seat__seat_number'
    )


# PAYMENT MANAGEMENT

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'booking', 'amount', 'gateway',
        'status', 'created_at'
    )
    list_filter = ('status', 'gateway')
    search_fields = ('transaction_id', 'gateway_order_id')


# REVIEWS AND REPORTS

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = (
        'movie', 'user', 'rating',
        'is_verified', 'is_reported'
    )
    list_filter = ('rating', 'is_verified', 'is_reported')
    search_fields = ('movie__name', 'user__username')


@admin.register(ReviewReport)
class ReviewReportAdmin(admin.ModelAdmin):
    list_display = ('review', 'reported_by', 'created_at')
    list_filter = ('created_at',)
    search_fields = (
        'review__movie__name',
        'reported_by__username'
    )
