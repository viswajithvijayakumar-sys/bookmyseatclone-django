
from io import BytesIO

import qrcode

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def generate_ticket_pdf(booking, verification_url):
    buffer = BytesIO()

    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    show = booking.show
    movie = show.movie
    theater = show.screen.theater

    payment = booking.payments.filter(
        status='SUCCESS'
    ).order_by('-verified_at').first()

    seats = booking.booking_seats.select_related(
        'show_seat__seat'
    )

    seat_numbers = ', '.join(
        item.show_seat.seat.seat_number for item in seats
    )

    # Ticket heading
    pdf.setTitle(f"Ticket - Booking {booking.id}")

    pdf.setFillColor(colors.HexColor('#172554'))
    pdf.rect(0, height - 125, width, 125, fill=1, stroke=0)

    pdf.setFillColor(colors.white)
    pdf.setFont('Helvetica-Bold', 24)
    pdf.drawString(45, height - 55, 'BOOK MY SEAT')

    pdf.setFont('Helvetica', 12)
    pdf.drawString(45, height - 82, 'MOVIE TICKET')

    # Movie details
    y = height - 175

    pdf.setFillColor(colors.black)
    pdf.setFont('Helvetica-Bold', 20)
    pdf.drawString(45, y, movie.name)

    y -= 40

    details = [
        ('Booking ID', str(booking.id)),
        ('Theater', theater.name),
        ('City', theater.city),
        ('Screen', show.screen.name),
        ('Show Date', show.start_time.strftime('%d %B %Y')),
        ('Show Time', show.start_time.strftime('%I:%M %p')),
        ('Seats', seat_numbers),
        ('Amount Paid', f'Rs. {booking.total_amount}'),
        ('Payment Status', 'SUCCESS'),
        (
            'Transaction ID',
            payment.transaction_id if payment else 'N/A'
        ),
    ]

    for label, value in details:
        pdf.setFont('Helvetica-Bold', 11)
        pdf.drawString(45, y, f'{label}:')

        pdf.setFont('Helvetica', 11)
        pdf.drawString(165, y, value[:65])

        y -= 28

    # QR code
    qr = qrcode.make(verification_url)
    qr_buffer = BytesIO()
    qr.save(qr_buffer, format='PNG')
    qr_buffer.seek(0)

    from reportlab.lib.utils import ImageReader

    pdf.drawImage(
        ImageReader(qr_buffer),
        width - 175,
        90,
        width=120,
        height=120
    )

    pdf.setFont('Helvetica-Bold', 10)
    pdf.drawString(45, 120, 'Thank you for booking with us!')

    pdf.setFont('Helvetica', 9)
    pdf.drawString(45, 102, 'Scan the QR code to verify this ticket.')

    pdf.showPage()
    pdf.save()

    buffer.seek(0)
    return buffer.getvalue()
