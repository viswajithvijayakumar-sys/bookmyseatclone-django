
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from movies.models import (
    Movie,
    Theater,
    Screen,
    Seat,
    MovieShow,
)


class Command(BaseCommand):
    help = "Create demo cinema, screens, seats and a sample show"

    def handle(self, *args, **options):

        # 1. Create or reuse the demo theater
        theater, created = Theater.objects.get_or_create(
            name="Demo Cinema",
            city="Palakkad",
            defaults={
                "address": "Demo Cinema, Palakkad"
            }
        )

        self.stdout.write(
            f"Theater: {theater.name} ({'created' if created else 'already exists'})"
        )

        # 2. Create two screens
        for screen_number in range(1, 3):

            screen, created = Screen.objects.get_or_create(
                theater=theater,
                name=f"Screen {screen_number}"
            )

            self.stdout.write(f"Screen: {screen.name}")

            # 3. Generate 40 seats per screen
            for row in ["A", "B", "C", "D"]:
                for number in range(1, 11):
                    Seat.objects.get_or_create(
                        screen=screen,
                        seat_number=f"{row}{number}"
                    )

        # 4. Select an existing movie
        movie = Movie.objects.order_by("id").first()

        if not movie:
            self.stdout.write(
                self.style.ERROR("No movies found. Add a movie first.")
            )
            return

        # 5. Create one sample show for tomorrow at 6 PM
        tomorrow = timezone.localdate() + timedelta(days=1)

        show_time = timezone.make_aware(
            datetime.combine(tomorrow, time(18, 0))
        )

        screen = Screen.objects.get(
            theater=theater,
            name="Screen 1"
        )

        show, created = MovieShow.objects.get_or_create(
            movie=movie,
            screen=screen,
            start_time=show_time,
            defaults={
                "ticket_price": "150.00",
                "is_active": True,
            }
        )

        self.stdout.write(
            f"Sample show: {movie.name} - {show.start_time}"
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Demo cinema setup completed successfully!"
            )
        )
