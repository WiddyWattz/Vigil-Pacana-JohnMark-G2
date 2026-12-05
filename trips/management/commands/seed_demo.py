"""
python manage.py seed_demo

Adds sample trips so the deployed site has data to demonstrate the core feature:
completed rides for the rider test account, plus a second sample rider so the
Administrator's "All Trips" page shows more than one rider.

Safe to run more than once: trips that already exist (same rider and name) are skipped.
Test accounts are not created here; their passwords are set by hand (see README).
"""

import math
import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from trips.models import SpeedAlert, SpeedReading, Trip

START = (10.3299, 123.9056)  # Cebu IT Park

# (name, days ago, start hour, source, speed profile in km/h, notes)
RIDES = [
    ("Morning commute to IT Park", 1, 7, Trip.Source.GPS, [0, 15, 30, 42, 48, 52, 58, 63, 66, 61, 55, 48, 40, 35, 44, 50, 46, 30, 12, 0], "Heavy traffic near the flyover."),
    ("Evening ride home", 1, 18, Trip.Source.GPS, [0, 12, 25, 38, 45, 50, 54, 57, 55, 49, 42, 36, 28, 15, 0], ""),
    ("Weekend coastal ride", 3, 9, Trip.Source.GPS, [0, 20, 40, 55, 62, 68, 72, 70, 65, 60, 58, 64, 71, 74, 69, 60, 50, 40, 25, 0], "Windy along the coast road."),
    ("Errands in Lahug", 5, 14, Trip.Source.SIMULATED, [0, 10, 22, 30, 34, 38, 35, 28, 20, 26, 33, 37, 30, 18, 0], ""),
    ("Trip to Talamban", 8, 16, Trip.Source.GPS, [0, 18, 32, 45, 53, 59, 64, 61, 57, 52, 47, 40, 32, 20, 0], "Rain on the way back."),
]
OTHER_RIDER_RIDES = [
    ("Delivery run", 2, 10, Trip.Source.GPS, [0, 20, 35, 48, 57, 62, 67, 64, 58, 50, 41, 30, 15, 0], ""),
    ("Ride to school", 6, 7, Trip.Source.GPS, [0, 14, 26, 37, 44, 48, 51, 47, 40, 31, 20, 0], ""),
]
READING_EVERY_S = 3
STEPS_PER_SEGMENT = 10  # readings between two profile points


class Command(BaseCommand):
    help = "Add sample trips for the demo (rider test account + a second sample rider)."

    def add_arguments(self, parser):
        parser.add_argument("--rider", default="rider_test", help="Rider account to add sample trips to.")

    @transaction.atomic
    def handle(self, *args, rider, **options):
        try:
            main = User.objects.get(username=rider, role=User.Role.RIDER)
        except User.DoesNotExist:
            raise CommandError(f'No Rider account named "{rider}". Create it first (see README).')
        other, created = User.objects.get_or_create(
            username="sample_rider",
            defaults={"email": "sample_rider@vigil.test", "first_name": "Ana", "last_name": "Reyes",
                      "role": User.Role.RIDER, "speed_limit": 60},
        )
        if created:
            other.set_unusable_password()  # display data only: nobody can log in as this account
            other.save()
        rng = random.Random(42)
        added = sum(self.add_ride(main, ride, rng) for ride in RIDES)
        added += sum(self.add_ride(other, ride, rng) for ride in OTHER_RIDER_RIDES)
        self.stdout.write(self.style.SUCCESS(f"Added {added} sample trip(s)."))

    def add_ride(self, rider, ride, rng):
        title, days_ago, hour, source, profile, notes = ride
        if Trip.objects.filter(rider=rider, title=title).exists():
            return 0
        start = (timezone.localtime() - timedelta(days=days_ago)).replace(hour=hour, minute=rng.randint(0, 50), second=0, microsecond=0)
        trip = Trip.objects.create(rider=rider, title=title, notes=notes, source=source,
                                   speed_limit=rider.speed_limit, started_at=start)
        lat, lon = START
        heading = rng.uniform(0, 360)
        t = start
        last_alert = None
        speeds = []
        for a, b in zip(profile, profile[1:]):
            for i in range(STEPS_PER_SEGMENT):
                speeds.append(max(0.0, a + (b - a) * i / STEPS_PER_SEGMENT + rng.uniform(-1.5, 1.5)))
        for speed in speeds:
            t += timedelta(seconds=READING_EVERY_S)
            metres = speed / 3.6 * READING_EVERY_S
            heading += rng.uniform(-12, 12)
            lat += metres * math.cos(math.radians(heading)) / 111_320
            lon += metres * math.sin(math.radians(heading)) / (111_320 * math.cos(math.radians(lat)))
            reading = SpeedReading.objects.create(trip=trip, recorded_at=t, latitude=round(lat, 6), longitude=round(lon, 6),
                                                  speed_kmh=round(speed, 1), accuracy_m=round(rng.uniform(3, 12), 1))
            if speed > trip.speed_limit and (last_alert is None or (t - last_alert).total_seconds() >= SpeedAlert.COOLDOWN_SECONDS):
                SpeedAlert.objects.create(trip=trip, reading=reading, triggered_at=t, speed_kmh=reading.speed_kmh,
                                          speed_limit=trip.speed_limit)
                last_alert = t
        trip.finish()
        # finish() uses "now" as the end time; a sample ride ends at its last reading instead.
        trip.ended_at = t + timedelta(seconds=5)
        trip.duration_seconds = int((trip.ended_at - trip.started_at).total_seconds())
        trip.save(update_fields=["ended_at", "duration_seconds"])
        return 1
