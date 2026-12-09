
from datetime import timedelta,date,time

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction, IntegrityError
from django.db.models import Avg, Q,DecimalField
from django.utils import timezone
import re
from urllib.parse import urlparse, parse_qs

from .models import (
    Movie, Genre, Language, MoviePoster, CastMember,
    Theater, Screen, Seat, MovieShow, ShowSeat,
    Booking, BookingSeat, Payment, Review, ReviewReport
)
from .youtube_service import search_youtube_trailers
import uuid

from django.conf import settings
from django.http import HttpResponseForbidden
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db.models.functions import Coalesce
from django.core import signing
from django.http import HttpResponse
from django.views.decorators.http import require_POST
from django.db.models import Prefetch

from .models import TicketEmail
from .ticket_utils import generate_ticket_pdf
from django.urls import reverse
from django.db.models import Avg, Count, Min, Q, DecimalField, F,Max


# -------------------------
# MOVIE LIST AND DETAILS
# -------------------------



def movie_list(request):
    search_query = request.GET.get('search', '').strip()
    now = timezone.now()

    movies = Movie.objects.annotate(
        average_rating=Avg('reviews__rating'),
        display_rating=Coalesce(
            Avg('reviews__rating'),
            'rating',
            output_field=DecimalField(max_digits=3, decimal_places=1)
        ),
        popularity_count=Count(
            'shows__bookings',
            filter=Q(
                shows__bookings__status=Booking.Status.CONFIRMED
            ),
            distinct=True
        ),
        lowest_ticket_price=Min(
            'shows__ticket_price',
            filter=Q(
                shows__is_active=True,
                shows__start_time__gte=now
            )
        ),
        highest_ticket_price=Max(
            'shows__ticket_price',
            filter=Q(
                shows__is_active=True,
                shows__start_time__gte=now
            )
        )
    ).prefetch_related(
        'genre', 'language'
    ).distinct()

    # Search
    if search_query:
        movies = movies.filter(
            Q(name__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(cast__icontains=search_query)
        )

    # Genre and language
    genre_id = request.GET.get('genre')
    language_id = request.GET.get('language')

    if genre_id and genre_id.isdigit():
        movies = movies.filter(genre__id=genre_id)

    if language_id and language_id.isdigit():
        movies = movies.filter(language__id=language_id)

    # City and theater
    city = request.GET.get('city', '').strip()
    theater_id = request.GET.get('theater')

    if city:
        movies = movies.filter(
            shows__screen__theater__city__iexact=city,
            shows__is_active=True
        )

    if theater_id and theater_id.isdigit():
        movies = movies.filter(
            shows__screen__theater_id=theater_id,
            shows__is_active=True
        )

    # Release date range
    release_from = request.GET.get('release_from')
    release_to = request.GET.get('release_to')

    try:
        if release_from:
            movies = movies.filter(
                release_date__gte=date.fromisoformat(release_from)
            )
    except ValueError:
        release_from = ''

    try:
        if release_to:
            movies = movies.filter(
                release_date__lte=date.fromisoformat(release_to)
            )
    except ValueError:
        release_to = ''

    # Minimum rating
    min_rating = request.GET.get('min_rating')

    if min_rating:
        try:
            rating_value = Decimal(min_rating)

            if Decimal('0') <= rating_value <= Decimal('5'):
                movies = movies.filter(
                    display_rating__gte=rating_value
                )
        except InvalidOperation:
            min_rating = ''

    # Show date
    show_date = request.GET.get('show_date')

    try:
        if show_date:
            selected_date = date.fromisoformat(show_date)

            movies = movies.filter(
                shows__start_time__date=selected_date,
                shows__is_active=True,
                shows__start_time__gte=now
            )
    except ValueError:
        show_date = ''

    # Show time
    show_time = request.GET.get('show_time')

    time_ranges = {
        'morning': (time(6, 0), time(12, 0)),
        'afternoon': (time(12, 0), time(17, 0)),
        'evening': (time(17, 0), time(21, 0)),
        'night': (time(21, 0), time(23, 59, 59)),
    }

    if show_time in time_ranges:
        start, end = time_ranges[show_time]

        movies = movies.filter(
            shows__start_time__time__gte=start,
            shows__start_time__time__lte=end,
            shows__start_time__gte=now,
            shows__is_active=True
        )

    # Sorting
    sort_by = request.GET.get('sort', 'name')

    sorting_options = {
        'name': 'name',
        'rating': '-display_rating',
        'release_new': '-release_date',
        'release_old': 'release_date',
        'popular': '-popularity_count',
        'price_low': F('lowest_ticket_price').asc(nulls_last=True),
        'price_high': F('highest_ticket_price').desc(nulls_last=True),
    }

    movies = movies.order_by(
        sorting_options.get(sort_by, 'name')
    )

    # Dynamic result count
    total_movies = movies.count()

    # Pagination
    paginator = Paginator(movies, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Preserve filters during pagination
    query_params = request.GET.copy()
    query_params.pop('page', None)

    # Personalized recommendations from confirmed bookings
    recommendations = Movie.objects.none()

    if request.user.is_authenticated:
        booked_movie_ids = list(
            Booking.objects.filter(
                user=request.user,
                status=Booking.Status.CONFIRMED,
                show__isnull=False
            ).values_list(
                'show__movie_id', flat=True
            ).distinct()
        )

        if booked_movie_ids:
            booked_movies = Movie.objects.filter(
                id__in=booked_movie_ids
            )

            genre_ids = booked_movies.values_list(
                'genre__id', flat=True
            ).distinct()

            language_ids = booked_movies.values_list(
                'language__id', flat=True
            ).distinct()

            recommendations = Movie.objects.filter(
                Q(genre__id__in=genre_ids) |
                Q(language__id__in=language_ids)
            ).exclude(
                id__in=booked_movie_ids
            ).prefetch_related(
                'genre', 'language'
            ).distinct().order_by('-release_date')[:4]

    # Recently viewed movies (session-based)
    recent_movie_ids = request.session.get(
        'recently_viewed_movies', []
    )

    recently_viewed = list(
        Movie.objects.filter(
            id__in=recent_movie_ids
        ).prefetch_related(
            'genre', 'language'
        )
    )

    # Preserve most recently viewed order
    recent_order = {
        movie_id: index
        for index, movie_id in enumerate(recent_movie_ids)
    }

    recently_viewed.sort(
        key=lambda movie: recent_order.get(movie.id, 999)
    )

    context = {
        'movies': page_obj,
        'page_obj': page_obj,
        'total_movies': total_movies,
        'search_query': search_query,
        'genres': Genre.objects.all(),
        'languages': Language.objects.all(),
        'theaters': Theater.objects.all(),
        'cities': Theater.objects.exclude(
            city=''
        ).values_list('city', flat=True).distinct(),
        'recommendations': recommendations,
        'recently_viewed': recently_viewed,
        'query_string': query_params.urlencode(),
        'selected_genre': genre_id or '',
        'selected_language': language_id or '',
        'selected_city': city,
        'selected_theater': theater_id or '',
        'selected_sort': sort_by,
        'selected_rating': min_rating or '',
        'selected_show_date': show_date or '',
        'selected_show_time': show_time or '',
        'release_from': release_from or '',
        'release_to': release_to or '',
    }

    return render(
        request,
        'movies/movie_list.html',
        context
    )


def get_youtube_embed_url(url):
    if not url:
        return None

    parsed = urlparse(url)
    host = (parsed.hostname or '').lower()
    video_id = None

    if host in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
        if parsed.path == '/watch':
            video_id = parse_qs(parsed.query).get('v', [None])[0]
        elif parsed.path.startswith('/embed/'):
            video_id = parsed.path.split('/')[2]

    elif host == 'youtu.be':
        video_id = parsed.path.strip('/')

    if video_id and re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        return f'https://www.youtube-nocookie.com/embed/{video_id}'

    return None


def movie_detail(request, movie_id):
    movie = get_object_or_404(
        Movie.objects.annotate(
            average_rating=Avg('reviews__rating')
        ).prefetch_related(
            'genre',
            'language',
            'posters',
            'cast_members',
            'reviews'
        ),
        id=movie_id
    )

    # Track recently viewed movies
    recent_movie_ids = request.session.get(
        'recently_viewed_movies', []
    )

    if movie.id in recent_movie_ids:
        recent_movie_ids.remove(movie.id)

    recent_movie_ids.insert(0, movie.id)

    request.session['recently_viewed_movies'] = recent_movie_ids[:5]
    request.session.modified = True

    reviews = movie.reviews.select_related(
        'user'
    ).order_by('-created_at')

    can_review = False
    existing_review = None

    if request.user.is_authenticated:
        existing_review = Review.objects.filter(
            movie=movie,
            user=request.user
        ).first()

        completed_bookings = Booking.objects.filter(
            user=request.user,
            show__movie=movie,
            status=Booking.Status.CONFIRMED
        ).select_related('show__movie')

        can_review = any(
            booking.show.end_time is not None
            and booking.show.end_time <= timezone.now()
            for booking in completed_bookings
        )

    return render(
        request,
        'movies/movie_detail.html',
        {
            'movie': movie,
            'reviews': reviews,
            'can_review': can_review,
            'existing_review': existing_review,
            'trailer_embed_url': get_youtube_embed_url(
                movie.trailer_url
            ),
        }
    )



# -------------------------
# THEATER AND SHOW LIST
# -------------------------

def theater_list(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    shows = MovieShow.objects.filter(
        movie=movie,
        is_active=True,
        start_time__gte=timezone.now()
    ).select_related(
        'screen',
        'screen__theater'
    ).order_by('start_time')

    return render(request, 'movies/theater_list.html', {
        'movie': movie,
        'shows': shows,
    })


# -------------------------
# SEAT SELECTION AND HOLD
# -------------------------

@login_required(login_url='/login/')
def book_seats(request, show_id):
    show = get_object_or_404(
        MovieShow.objects.select_related(
            'movie', 'screen', 'screen__theater'
        ),
        id=show_id,
        is_active=True
    )

    if show.start_time <= timezone.now():
        messages.error(request, 'This show has already started.')
        return redirect('theater_list', movie_id=show.movie_id)

    # Get all physical seats for this screen.
    screen_seats = Seat.objects.filter(
        screen=show.screen
    ).order_by('seat_number')

    # Create availability records if they do not exist.
    with transaction.atomic():
        ShowSeat.objects.bulk_create(
            [
                ShowSeat(show=show, seat=seat)
                for seat in screen_seats
            ],
            ignore_conflicts=True
        )

    # Release expired holds whenever the page is opened.
    now = timezone.now()

    ShowSeat.objects.filter(
        show=show,
        status=ShowSeat.Status.HELD,
        hold_expires_at__lte=now
    ).update(
        status=ShowSeat.Status.AVAILABLE,
        held_by=None,
        hold_expires_at=None
    )

    # Process submitted seat selection.
    if request.method == 'POST':
        selected_ids = request.POST.getlist('seats')
        now = timezone.now()

        with transaction.atomic():

            # Release expired holds before processing.
            ShowSeat.objects.filter(
                show=show,
                status=ShowSeat.Status.HELD,
                hold_expires_at__lte=now
            ).update(
                status=ShowSeat.Status.AVAILABLE,
                held_by=None,
                hold_expires_at=None
            )

            # Find this user's existing active holds.
            existing_holds = ShowSeat.objects.filter(
                show=show,
                status=ShowSeat.Status.HELD,
                held_by=request.user,
                hold_expires_at__gt=now
            )

            existing_expiry = existing_holds.order_by(
                'hold_expires_at'
            ).values_list(
                'hold_expires_at', flat=True
            ).first()

            if not selected_ids:
                existing_holds.update(
                    status=ShowSeat.Status.AVAILABLE,
                    held_by=None,
                    hold_expires_at=None
                )

                messages.error(
                    request,
                    'Please select at least one seat.'
                )

            else:
                selected_show_seats = list(
                    ShowSeat.objects.filter(
                        show=show,
                        id__in=selected_ids
                    ).select_related('seat')
                )

                if len(selected_show_seats) != len(set(selected_ids)):
                    messages.error(
                        request,
                        'Invalid seat selection.'
                    )

                else:
                    unavailable = [
                        item for item in selected_show_seats
                        if item.status == ShowSeat.Status.BOOKED
                        or (
                            item.status == ShowSeat.Status.HELD
                            and item.held_by_id != request.user.id
                        )
                    ]

                    if unavailable:
                        messages.error(
                            request,
                            'One or more selected seats are no longer available.'
                        )

                    else:
                        # Keep original expiry when editing selection.
                        expiry = existing_expiry or (
                            now + timedelta(minutes=2)
                        )

                        selected_set = {
                            item.id for item in selected_show_seats
                        }

                        # Release seats removed from selection.
                        existing_holds.exclude(
                            id__in=selected_set
                        ).update(
                            status=ShowSeat.Status.AVAILABLE,
                            held_by=None,
                            hold_expires_at=None
                        )

                        # Hold the selected seats.
                        for item in selected_show_seats:
                            item.status = ShowSeat.Status.HELD
                            item.held_by = request.user
                            item.hold_expires_at = expiry
                            item.save(
                                update_fields=[
                                    'status',
                                    'held_by',
                                    'hold_expires_at'
                                ]
                            )

                        messages.success(
                            request,
                            'Your seats are temporarily reserved. '
                            'Complete payment before the timer expires.'
                        )

    # Always fetch seats, for both GET and POST.
    # Prevent form resubmission when the page is refreshed.
    if request.method == 'POST':
        return redirect('book_seats', show_id=show.id)
    show_seats = ShowSeat.objects.filter(
        show=show
    ).select_related(
        'seat', 'held_by'
    ).order_by('seat__seat_number')

    user_hold = show_seats.filter(
        status=ShowSeat.Status.HELD,
        held_by=request.user,
        hold_expires_at__gt=timezone.now()
    ).order_by('hold_expires_at').first()

    return render(request, 'movies/seat_selection.html', {
        'show': show,
        'theaters': show,
        'seats': show_seats,
        'user_hold': user_hold,
    })


# -------------------------
# BOOKING AND SIMULATED PAYMENT
# -------------------------

@login_required(login_url='/login/')
def checkout(request, show_id):
    if request.method != 'POST':
        return redirect('book_seats', show_id=show_id)

    now = timezone.now()

    with transaction.atomic():
        show = get_object_or_404(
            MovieShow.objects.select_related('movie'),
            id=show_id,
            is_active=True
        )

        if show.start_time <= now:
            messages.error(request, 'This show has already started.')
            return redirect('theater_list', movie_id=show.movie_id)

        # Release expired holds.
        ShowSeat.objects.filter(
            show=show,
            status=ShowSeat.Status.HELD,
            hold_expires_at__lte=now
        ).update(
            status=ShowSeat.Status.AVAILABLE,
            held_by=None,
            hold_expires_at=None
        )

        held_seats = list(
            ShowSeat.objects.filter(
                show=show,
                status=ShowSeat.Status.HELD,
                held_by=request.user,
                hold_expires_at__gt=now
            ).select_related('seat').order_by('id')
        )

        if not held_seats:
            messages.error(
                request,
                'Your seat reservation has expired. Please select seats again.'
            )
            return redirect('book_seats', show_id=show.id)

        # Reuse an existing pending checkout for the same seats.
        pending_bookings = Booking.objects.filter(
            user=request.user,
            show=show,
            status=Booking.Status.PENDING_PAYMENT,
            expires_at__gt=now
        ).prefetch_related('booking_seats__show_seat')

        held_ids = {seat.id for seat in held_seats}

        for old_booking in pending_bookings:
            old_ids = set(
                old_booking.booking_seats.values_list(
                    'show_seat_id', flat=True
                )
            )
            if old_ids == held_ids:
                pending_payment = old_booking.payments.filter(
                    status=Payment.Status.PENDING
                ).first()

                if pending_payment:
                    return redirect(
                        'payment_page', payment_id=pending_payment.id
                    )

        expiry = min(seat.hold_expires_at for seat in held_seats)

        total = show.ticket_price * len(held_seats)

        booking = Booking.objects.create(
            user=request.user,
            show=show,
            status=Booking.Status.PENDING_PAYMENT,
            total_amount=total,
            expires_at=expiry
        )

        BookingSeat.objects.bulk_create([
            BookingSeat(booking=booking, show_seat=seat)
            for seat in held_seats
        ])

        payment_reference = uuid.uuid4().hex

        payment = Payment.objects.create(
            booking=booking,
            amount=total,
            gateway='SIMULATED',
            gateway_order_id=f'SIM-{payment_reference}',
            idempotency_key=payment_reference,
            status=Payment.Status.PENDING
        )

    return redirect('payment_page', payment_id=payment.id)


@login_required(login_url='/login/')
def payment_page(request, payment_id):
    payment = get_object_or_404(
        Payment.objects.select_related(
            'booking', 'booking__show', 'booking__show__movie',
            'booking__show__screen', 'booking__show__screen__theater'
        ),
        id=payment_id,
        booking__user=request.user
    )

    if payment.status == Payment.Status.SUCCESS:
        return redirect('payment_result', payment_id=payment.id)

    if payment.status != Payment.Status.PENDING:
        messages.error(request, 'This payment is no longer pending.')
        return redirect('book_seats', show_id=payment.booking.show_id)

    if payment.booking.expires_at <= timezone.now():
        expire_booking(payment.booking)
        messages.error(request, 'Your reservation expired. Please select seats again.')
        return redirect('book_seats', show_id=payment.booking.show_id)

    return render(request, 'movies/payment.html', {
        'payment': payment,
        'booking': payment.booking,
    })


def expire_booking(booking):
    """Release seats and expire a pending booking."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)

        if booking.status != Booking.Status.PENDING_PAYMENT:
            return

        seat_ids = booking.booking_seats.values_list(
            'show_seat_id', flat=True
        )

        ShowSeat.objects.filter(
            id__in=seat_ids,
            status=ShowSeat.Status.HELD,
            held_by=booking.user
        ).update(
            status=ShowSeat.Status.AVAILABLE,
            held_by=None,
            hold_expires_at=None
        )

        booking.status = Booking.Status.EXPIRED
        booking.save(update_fields=['status'])

        booking.payments.filter(
            status=Payment.Status.PENDING
        ).update(status=Payment.Status.CANCELLED)


@login_required(login_url='/login/')
def process_simulated_payment(request, payment_id):
    if request.method != 'POST':
        return redirect('payment_page', payment_id=payment_id)

    # This payment simulator is for local development only.
    if not settings.DEBUG:
        return HttpResponseForbidden(
            'Simulated payments are disabled outside DEBUG mode.'
        )

    decision = request.POST.get('decision')

    if decision not in ('success', 'failure', 'cancel'):
        messages.error(request, 'Invalid payment action.')
        return redirect('payment_page', payment_id=payment_id)

    with transaction.atomic():
        payment = get_object_or_404(
            Payment.objects.select_for_update().select_related('booking'),
            id=payment_id,
            booking__user=request.user
        )

        booking = Booking.objects.select_for_update().get(
            pk=payment.booking_id
        )

        # Idempotency: never process an already completed payment again.
        if payment.status == Payment.Status.SUCCESS:
            return redirect('payment_result', payment_id=payment.id)

        if payment.status != Payment.Status.PENDING:
            messages.error(request, 'This payment has already been processed.')
            return redirect('book_seats', show_id=booking.show_id)

        now = timezone.now()

        seat_ids = list(
            booking.booking_seats.values_list('show_seat_id', flat=True)
        )

        valid_seats = ShowSeat.objects.filter(
            id__in=seat_ids,
            show=booking.show,
            status=ShowSeat.Status.HELD,
            held_by=request.user,
            hold_expires_at__gt=now
        )

        if (
            booking.status != Booking.Status.PENDING_PAYMENT
            or not booking.expires_at
            or booking.expires_at <= now
            or not seat_ids
            or valid_seats.count() != len(seat_ids)
        ):
            payment.status = Payment.Status.CANCELLED
            payment.failure_reason = 'Reservation expired or seats unavailable.'
            payment.save(update_fields=[
                'status', 'failure_reason', 'updated_at'
            ])

            booking.status = Booking.Status.EXPIRED
            booking.save(update_fields=['status'])

            ShowSeat.objects.filter(
                id__in=seat_ids,
                status=ShowSeat.Status.HELD,
                held_by=request.user
            ).update(
                status=ShowSeat.Status.AVAILABLE,
                held_by=None,
                hold_expires_at=None
            )

            messages.error(request, 'Your reservation expired. Please book again.')
            return redirect('book_seats', show_id=booking.show_id)

        if decision == 'success':
            # Simulated server-side confirmation.
            ShowSeat.objects.filter(
                id__in=seat_ids,
                status=ShowSeat.Status.HELD,
                held_by=request.user
            ).update(
                status=ShowSeat.Status.BOOKED,
                held_by=None,
                hold_expires_at=None
            )

            payment.status = Payment.Status.SUCCESS
            payment.transaction_id = f'TEST-{uuid.uuid4().hex[:16].upper()}'
            payment.verified_at = now
            payment.failure_reason = ''
            payment.save(update_fields=[
                'status', 'transaction_id', 'verified_at',
                'failure_reason', 'updated_at'
            ])

            booking.status = Booking.Status.CONFIRMED
            booking.save(update_fields=['status'])

        else:
            # Failure and cancellation release the seats.
            ShowSeat.objects.filter(
                id__in=seat_ids,
                status=ShowSeat.Status.HELD,
                held_by=request.user
            ).update(
                status=ShowSeat.Status.AVAILABLE,
                held_by=None,
                hold_expires_at=None
            )

            payment.status = (
                Payment.Status.FAILED
                if decision == 'failure'
                else Payment.Status.CANCELLED
            )
            payment.failure_reason = (
                'Simulated payment failure.'
                if decision == 'failure'
                else 'Payment cancelled by user.'
            )
            payment.save(update_fields=[
                'status', 'failure_reason', 'updated_at'
            ])

            booking.status = Booking.Status.CANCELLED
            booking.save(update_fields=['status'])


        if decision == 'success':
            email_record, _ = TicketEmail.objects.get_or_create(
                booking=booking
            )

            booking_id = booking.id

            def enqueue_ticket_email():
                from .tasks import send_ticket_email

                try:
                    send_ticket_email.delay(booking_id)
                except Exception as exc:
                    TicketEmail.objects.filter(
                        booking_id=booking_id
                    ).update(
                        status=TicketEmail.Status.FAILED,
                        last_error=str(exc)
                    )

            transaction.on_commit(enqueue_ticket_email)

            messages.success(
                request,
                'Payment successful! Your booking is confirmed.'
            )
            return redirect('payment_result', payment_id=payment.id)

        messages.error(
            request,
            'Payment was not completed. Your seats have been released. Please book again.'
        )
        return redirect('book_seats', show_id=booking.show_id)



@login_required(login_url='/login/')
def payment_result(request, payment_id):
    payment = get_object_or_404(
        Payment.objects.select_related(
            'booking', 'booking__show', 'booking__show__movie',
            'booking__show__screen', 'booking__show__screen__theater'
        ).prefetch_related('booking__booking_seats__show_seat__seat'),
        id=payment_id,
        booking__user=request.user
    )

    return render(request, 'movies/payment_result.html', {
        'payment': payment,
        'booking': payment.booking,
    })

# -------------------------
# REVIEWS AND RATINGS
# -------------------------

@login_required(login_url='/login/')
def submit_review(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    if request.method != 'POST':
        return redirect('movie_detail', movie_id=movie.id)

    completed_bookings = Booking.objects.filter(
        user=request.user,
        show__movie=movie,
        status=Booking.Status.CONFIRMED
    ).select_related('show__movie')

    has_watched = any(
        booking.show.end_time is not None
        and booking.show.end_time <= timezone.now()
        for booking in completed_bookings
    )

    if not has_watched:
        messages.error(
            request,
            'You can review this movie only after watching a confirmed show.'
        )
        return redirect('movie_detail', movie_id=movie.id)

    try:
        rating = int(request.POST.get('rating', 0))
    except (TypeError, ValueError):
        rating = 0

    comment = request.POST.get('comment', '').strip()

    if rating not in range(1, 6) or not comment:
        messages.error(request, 'Please provide a rating and review.')
        return redirect('movie_detail', movie_id=movie.id)

    Review.objects.update_or_create(
        movie=movie,
        user=request.user,
        defaults={
            'rating': rating,
            'comment': comment,
            'is_verified': True,
        }
    )

    messages.success(request, 'Your review has been saved.')
    return redirect('movie_detail', movie_id=movie.id)


@login_required(login_url='/login/')
def report_review(request, review_id):
    review = get_object_or_404(Review, id=review_id)

    if request.method == 'POST':
        if review.user_id == request.user.id:
            messages.error(request, 'You cannot report your own review.')
        else:
            try:
                ReviewReport.objects.create(
                    review=review,
                    reported_by=request.user,
                    reason=request.POST.get(
                        'reason', 'Inappropriate review'
                    ).strip() or 'Inappropriate review'
                )
                review.is_reported = True
                review.save(update_fields=['is_reported'])
                messages.success(request, 'Review reported successfully.')
            except IntegrityError:
                messages.info(
                    request,
                    'You have already reported this review.'
                )

    return redirect('movie_detail', movie_id=review.movie_id)


# -------------------------
# YOUTUBE TRAILER SEARCH
# -------------------------

@staff_member_required
def trailer_search(request):
    movies = Movie.objects.all().order_by('name')
    selected_movie = None
    trailers = []
    batch_results = []

    missing_movies = Movie.objects.filter(
        Q(trailer_url__isnull=True) | Q(trailer_url='')
    ).order_by('name')

    movie_id = request.GET.get('movie')

    if request.GET.get('find_missing') == '1':
        for movie in missing_movies[:5]:
            results = search_youtube_trailers(movie.name)
            batch_results.append({
                'movie': movie,
                'trailers': results
            })

    elif movie_id:
        selected_movie = get_object_or_404(Movie, id=movie_id)

        if not selected_movie.trailer_url:
            trailers = search_youtube_trailers(selected_movie.name)

    return render(request, 'movies/trailer_search.html', {
        'movies': movies,
        'selected_movie': selected_movie,
        'trailers': trailers,
        'batch_results': batch_results,
        'missing_trailers_count': missing_movies.count(),
    })


@staff_member_required
def save_trailer(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    if request.method == 'POST':
        trailer_url = request.POST.get('trailer_url', '').strip()

        if (
            trailer_url.startswith('https://www.youtube.com/watch?v=')
            or trailer_url.startswith('https://youtu.be/')
        ):
            movie.trailer_url = trailer_url
            movie.save(update_fields=['trailer_url'])
            messages.success(request, 'Trailer saved successfully.')
        else:
            messages.error(request, 'Please provide a valid YouTube URL.')

    return redirect('trailer_search')


# =========================
# ADMIN ANALYTICS DASHBOARD
# =========================


@staff_member_required
def admin_dashboard(request):
    import csv
    from datetime import date, datetime, time, timedelta

    from django.http import HttpResponse
    from django.db.models import Sum, Count, Q
    from django.db.models.functions import (
        TruncDay, TruncWeek, TruncMonth, TruncYear, ExtractHour
    )
    from django.utils import timezone
    from django.contrib.auth.models import User

    today = timezone.localdate()

    # --------------------------------
    # DATE FILTERS
    # --------------------------------

    try:
        start_date = date.fromisoformat(
            request.GET.get('start_date', '')
        )
    except (ValueError, TypeError):
        start_date = today.replace(day=1)

    try:
        end_date = date.fromisoformat(
            request.GET.get('end_date', '')
        )
    except (ValueError, TypeError):
        end_date = today

    if end_date < start_date:
        start_date, end_date = end_date, start_date

    start_dt = timezone.make_aware(
        datetime.combine(start_date, time.min)
    )

    end_dt = timezone.make_aware(
        datetime.combine(end_date + timedelta(days=1), time.min)
    )

    # --------------------------------
    # ANALYTICS PERIOD
    # --------------------------------

    period = request.GET.get('period', 'daily')

    trunc_functions = {
        'daily': TruncDay,
        'weekly': TruncWeek,
        'monthly': TruncMonth,
        'yearly': TruncYear,
    }

    trunc_function = trunc_functions.get(period, TruncDay)

    # --------------------------------
    # BASE QUERYSETS
    # --------------------------------

    bookings = Booking.objects.filter(
        booked_at__gte=start_dt,
        booked_at__lt=end_dt
    )

    payments = Payment.objects.filter(
        created_at__gte=start_dt,
        created_at__lt=end_dt
    )

    successful_payments = payments.filter(
        status=Payment.Status.SUCCESS
    )

    refunded_payments = payments.filter(
        status=Payment.Status.REFUNDED
    )

    confirmed_bookings = bookings.filter(
        status=Booking.Status.CONFIRMED
    )

    # --------------------------------
    # MAIN STATISTICS
    # --------------------------------

    revenue = successful_payments.aggregate(
        total=Sum('amount')
    )['total'] or 0

    refunded_amount = refunded_payments.aggregate(
        total=Sum('amount')
    )['total'] or 0

    total_bookings = bookings.count()

    confirmed_count = confirmed_bookings.count()

    cancelled_count = bookings.filter(
        status=Booking.Status.CANCELLED
    ).count()

    expired_count = bookings.filter(
        status=Booking.Status.EXPIRED
    ).count()

    refunded_count = refunded_payments.count()

    new_users = User.objects.filter(
        date_joined__gte=start_dt,
        date_joined__lt=end_dt
    ).count()

    # --------------------------------
    # REVENUE TREND
    # --------------------------------

    revenue_trend = list(
        successful_payments
        .annotate(
            period_date=trunc_function('created_at')
        )
        .values('period_date')
        .annotate(total=Sum('amount'))
        .order_by('period_date')
    )

    max_revenue = max(
        (float(item['total']) for item in revenue_trend),
        default=0
    )

    for item in revenue_trend:
        item['label'] = timezone.localtime(
            item['period_date']
        ).strftime('%d %b %Y')

        item['bar_width'] = (
            float(item['total']) / max_revenue * 100
            if max_revenue else 0
        )

    # --------------------------------
    # BOOKING TREND
    # --------------------------------

    booking_trend = list(
        bookings
        .annotate(
            bucket=trunc_function('booked_at')
        )
        .values('bucket')
        .annotate(total=Count('id'))
        .order_by('bucket')
    )

    for item in booking_trend:
        item['label'] = timezone.localtime(
            item['bucket']
        ).strftime('%d %b %Y')

    # --------------------------------
    # MOST BOOKED MOVIES
    # --------------------------------

    popular_movies = list(
        confirmed_bookings
        .values('show__movie__name')
        .annotate(total=Count('id'))
        .order_by('-total')[:10]
    )

    # --------------------------------
    # TOP THEATERS
    # --------------------------------

    top_theaters = list(
        confirmed_bookings
        .values('show__screen__theater__name')
        .annotate(total=Count('id'))
        .order_by('-total')[:10]
    )

    # --------------------------------
    # THEATER OCCUPANCY
    # --------------------------------

    occupancy_data = ShowSeat.objects.filter(
        show__start_time__gte=start_dt,
        show__start_time__lt=end_dt
    ).values(
        'show__screen__theater__name'
    ).annotate(
        total_seats=Count('id'),
        booked_seats=Count(
            'id',
            filter=Q(status=ShowSeat.Status.BOOKED)
        )
    ).order_by('-booked_seats')

    occupancy = []

    for item in occupancy_data:
        total = item['total_seats']
        booked = item['booked_seats']

        item['percentage'] = round(
            booked / total * 100, 1
        ) if total else 0

        occupancy.append(item)

    # --------------------------------
    # PEAK BOOKING HOURS
    # --------------------------------

    peak_hours = list(
        confirmed_bookings
        .annotate(
            hour=ExtractHour('booked_at')
        )
        .values('hour')
        .annotate(total=Count('id'))
        .order_by('-total')[:10]
    )

    # --------------------------------
    # CSV EXPORT
    # --------------------------------

    if request.GET.get('export') == 'csv':

        response = HttpResponse(
            content_type='text/csv'
        )

        response['Content-Disposition'] = (
            'attachment; filename="booking_report.csv"'
        )

        writer = csv.writer(response)

        writer.writerow([
            'Payment ID',
            'Booking ID',
            'Customer',
            'Movie',
            'Theater',
            'Screen',
            'Show Time',
            'Amount',
            'Payment Status',
            'Transaction ID'
        ])

        export_payments = successful_payments.select_related(
            'booking__user',
            'booking__show__movie',
            'booking__show__screen__theater'
        ).order_by('-created_at')

        for payment in export_payments.iterator(chunk_size=2000):

            booking = payment.booking
            show = booking.show

            writer.writerow([
                payment.id,
                booking.id,
                booking.user.username,
                show.movie.name if show else '',
                show.screen.theater.name if show else '',
                show.screen.name if show else '',
                show.start_time if show else '',
                payment.amount,
                payment.status,
                payment.transaction_id
            ])

        return response

    # --------------------------------
    # TEMPLATE CONTEXT
    # --------------------------------

    context = {
        'start_date': start_date,
        'end_date': end_date,
        'period': period,

        # Statistics
        'revenue': revenue,
        'refunded_amount': refunded_amount,
        'total_bookings': total_bookings,
        'confirmed_count': confirmed_count,
        'cancelled_count': cancelled_count,
        'expired_count': expired_count,
        'refunded_count': refunded_count,
        'new_users': new_users,

        # Trends
        'revenue_trend': revenue_trend,
        'booking_trend': booking_trend,

        # Analytics
        'popular_movies': popular_movies,
        'top_theaters': top_theaters,
        'occupancy': occupancy,
        'peak_hours': peak_hours,
    }

    return render(
        request,
        'movies/admin_dashboard.html',
        context
    )


@login_required(login_url='/login/')
def ticket_history(request):
    bookings = Booking.objects.filter(
        user=request.user,
        status=Booking.Status.CONFIRMED,
        payments__status=Payment.Status.SUCCESS
    ).select_related(
        'show__movie',
        'show__screen__theater'
    ).prefetch_related(
        'booking_seats__show_seat__seat',
        'payments',
    ).order_by('-booked_at').distinct()

    return render(request, 'movies/ticket_history.html', {
        'bookings': bookings
    })


@login_required(login_url='/login/')
def download_ticket(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related(
            'show__movie',
            'show__screen__theater'
        ),
        id=booking_id,
        user=request.user,
        status=Booking.Status.CONFIRMED,
        payments__status=Payment.Status.SUCCESS
    )

    token = signing.dumps(
        {'booking_id': booking.id},
        salt='ticket-verification'
    )

    verify_path = reverse(
        'verify_ticket',
        kwargs={
            'booking_id': booking.id,
            'token': token
        }
    )

    verification_url = request.build_absolute_uri(verify_path)

    pdf_data = generate_ticket_pdf(
        booking,
        verification_url
    )

    response = HttpResponse(
        pdf_data,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="ticket_{booking.id}.pdf"'
    )

    return response


def verify_ticket(request, booking_id, token):
    try:
        data = signing.loads(
            token,
            salt='ticket-verification'
        )

        if data.get('booking_id') != booking_id:
            raise signing.BadSignature('Booking mismatch')

    except signing.BadSignature:
        return HttpResponse(
            'Invalid ticket QR code.',
            status=400
        )

    booking = Booking.objects.filter(
        id=booking_id,
        status=Booking.Status.CONFIRMED,
        payments__status=Payment.Status.SUCCESS
    ).select_related(
        'show__movie',
        'show__screen__theater'
    ).distinct().first()

    if not booking:
        return HttpResponse(
            'This ticket is not valid or payment is not confirmed.',
            status=404
        )

    return render(request, 'movies/ticket_verified.html', {
        'booking': booking
    })


@login_required(login_url='/login/')
@require_POST
def retry_ticket_email(request, booking_id):
    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user,
        status=Booking.Status.CONFIRMED,
        payments__status=Payment.Status.SUCCESS
    )

    email_record = get_object_or_404(
        TicketEmail,
        booking=booking
    )

    if email_record.status != TicketEmail.Status.FAILED:
        messages.info(
            request,
            'Only failed ticket emails can be retried.'
        )
        return redirect('ticket_history')

    email_record.status = TicketEmail.Status.PENDING
    email_record.last_error = ''
    email_record.save()

    from .tasks import send_ticket_email

    try:
        send_ticket_email.delay(booking.id)
        messages.success(
            request,
            'Ticket email retry has been queued.'
        )
    except Exception as exc:
        email_record.status = TicketEmail.Status.FAILED
        email_record.last_error = str(exc)
        email_record.save()

        messages.error(
            request,
            'Could not queue the email. Please try again later.'
        )

    return redirect('ticket_history')
