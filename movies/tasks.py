
from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from django.core import signing

from .models import Booking, Payment, TicketEmail
from .ticket_utils import generate_ticket_pdf


@shared_task(bind=True, max_retries=3)
def send_ticket_email(self, booking_id):

    booking = Booking.objects.select_related(
        'user',
        'show__movie',
        'show__screen__theater'
    ).filter(
        id=booking_id,
        status=Booking.Status.CONFIRMED,
        payments__status=Payment.Status.SUCCESS
    ).first()

    if not booking:
        return 'Booking is not confirmed or payment is unsuccessful.'

    email_record, _ = TicketEmail.objects.get_or_create(
        booking=booking
    )

    if not booking.user.email:
        email_record.status = TicketEmail.Status.FAILED
        email_record.last_error = 'User has no email address.'
        email_record.save()
        return 'User email address is missing.'

    try:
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

        base_url = getattr(
            settings,
            'SITE_BASE_URL',
            'http://127.0.0.1:8000'
        )

        verification_url = base_url.rstrip('/') + verify_path

        pdf_data = generate_ticket_pdf(
            booking,
            verification_url
        )

        email = EmailMessage(
            subject=f"Your Movie Ticket - {booking.show.movie.name}",
            body=(
                f"Hello {booking.user.username},\n\n"
                "Your payment was successful and your booking is confirmed.\n"
                "Your movie ticket is attached as a PDF.\n\n"
                f"Booking ID: {booking.id}\n"
                "Thank you for booking with us!"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[booking.user.email]
        )

        email.attach(
            f"ticket_{booking.id}.pdf",
            pdf_data,
            'application/pdf'
        )

        sent = email.send(fail_silently=False)

        if sent != 1:
            raise Exception('Email backend did not send the message.')

        email_record.status = TicketEmail.Status.SENT
        email_record.attempts += 1
        email_record.last_error = ''
        email_record.sent_at = timezone.now()
        email_record.save()

        return 'Ticket email sent successfully.'

    except Exception as exc:
        email_record.attempts += 1
        email_record.last_error = str(exc)

        if self.request.retries >= self.max_retries:
            email_record.status = TicketEmail.Status.FAILED
            email_record.save()
            raise

        email_record.status = TicketEmail.Status.PENDING
        email_record.save()

        raise self.retry(exc=exc, countdown=60)
