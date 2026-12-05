import json
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.views.defaults import server_error
from django.utils import timezone

from accounts.models import User

from .models import SpeedAlert, Trip, haversine_km


def reading(seconds, speed, lat=10.3300, lon=123.9050, start=None):
    t = (start or timezone.now()) + timedelta(seconds=seconds)
    return {"recorded_at": t.isoformat(), "latitude": lat, "longitude": lon, "speed_kmh": speed, "accuracy_m": 5}


class TripTestCase(TestCase):
    def setUp(self):
        self.rider = User.objects.create_user("rider", "rider@example.com", "Rider-Pass-123", speed_limit=60)
        self.other = User.objects.create_user("other", "other@example.com", "Other-Pass-123")
        self.admin = User.objects.create_user("boss", "boss@example.com", "Admin-Pass-123", role=User.Role.ADMIN)
        self.client.force_login(self.rider)

    def make_trip(self, rider=None, **kw):
        rider = rider or self.rider
        if kw.get("status") == Trip.Status.COMPLETED:
            kw.setdefault("ended_at", timezone.now())
        return Trip.objects.create(rider=rider, title="Test ride", speed_limit=rider.speed_limit,
                                   started_at=timezone.now() - timedelta(minutes=5), **kw)

    def post_readings(self, trip, readings):
        return self.client.post(reverse("trips:readings", args=[trip.pk]),
                                data=json.dumps({"readings": readings}), content_type="application/json")


class StartTripTests(TripTestCase):
    def test_start_trip_copies_speed_limit_and_redirects_to_tracking(self):
        resp = self.client.post(reverse("trips:start"), {"title": "Morning ride", "source": "GPS"}, secure=True)
        trip = Trip.objects.get()
        self.assertRedirects(resp, reverse("trips:track", args=[trip.pk]))
        self.assertEqual((trip.rider, trip.speed_limit, trip.status), (self.rider, 60, Trip.Status.ACTIVE))

    def test_title_validation(self):
        resp = self.client.post(reverse("trips:start"), {"title": "ab", "source": "GPS"})
        self.assertContains(resp, "at least 3 characters")
        resp = self.client.post(reverse("trips:start"), {"title": "", "source": "BOGUS"})
        self.assertContains(resp, "This field is required.")
        self.assertContains(resp, "Select a valid choice.")
        self.assertFalse(Trip.objects.exists())

    def test_only_one_active_trip(self):
        active = self.make_trip()
        resp = self.client.post(reverse("trips:start"), {"title": "Second ride", "source": "GPS"})
        self.assertContains(resp, "already have a trip in progress")
        self.assertEqual(Trip.objects.count(), 1)
        # Opening the start page while a trip is active goes back to that trip
        self.assertRedirects(self.client.get(reverse("trips:start")), reverse("trips:track", args=[active.pk]))

    def test_guests_and_admins_cannot_start_trips(self):
        self.client.logout()
        self.assertRedirects(self.client.get(reverse("trips:start")), f"{reverse('accounts:login')}?next={reverse('trips:start')}")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("trips:start")).status_code, 403)


class RecordReadingsTests(TripTestCase):
    def test_readings_saved_and_alert_created_over_limit(self):
        trip = self.make_trip()
        start = timezone.now() - timedelta(seconds=30)
        resp = self.post_readings(trip, [reading(0, 40, start=start), reading(1, 65, lat=10.3302, start=start)])
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["saved"], 2)
        self.assertEqual(len(data["new_alerts"]), 1)
        self.assertEqual(trip.readings.count(), 2)
        alert = SpeedAlert.objects.get()
        self.assertEqual((alert.speed_kmh, alert.speed_limit), (65, 60))
        self.assertEqual(data["stats"]["max_speed_kmh"], 65)

    def test_alert_cooldown(self):
        trip = self.make_trip()
        start = timezone.now() - timedelta(seconds=60)
        # Over the limit at 0s, 5s (within 10s cooldown) and 12s -> 2 alerts
        self.post_readings(trip, [reading(0, 70, start=start), reading(5, 72, start=start), reading(12, 75, start=start)])
        self.assertEqual(trip.alerts.count(), 2)

    def test_invalid_readings_rejected(self):
        trip = self.make_trip()
        bad = [
            reading(0, 400),                                   # speed out of range
            {**reading(0, 30), "latitude": 95},                # latitude out of range
            reading(-3600, 30, start=trip.started_at),         # before trip started
            reading(600, 30),                                  # in the future
            {"latitude": 10},                                  # missing fields
        ]
        for item in bad:
            resp = self.post_readings(trip, [item])
            self.assertEqual(resp.status_code, 400, item)
        self.assertEqual(self.client.post(reverse("trips:readings", args=[trip.pk]), "not json", content_type="application/json").status_code, 400)
        self.assertEqual(trip.readings.count(), 0)

    def test_cannot_post_to_someone_elses_or_ended_trip(self):
        other_trip = self.make_trip(rider=self.other)
        self.assertEqual(self.post_readings(other_trip, [reading(0, 30)]).status_code, 404)
        done = self.make_trip(status=Trip.Status.COMPLETED)
        self.assertEqual(self.post_readings(done, [reading(0, 30)]).status_code, 409)

    def test_csrf_is_enforced(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.rider)
        trip = self.make_trip()
        resp = client.post(reverse("trips:readings", args=[trip.pk]), json.dumps({"readings": [reading(0, 30)]}),
                           content_type="application/json")
        self.assertEqual(resp.status_code, 403)


class EndTripTests(TripTestCase):
    def test_end_trip_calculates_summary(self):
        trip = self.make_trip()
        start = timezone.now() - timedelta(minutes=2)
        # Two points ~1.11 km apart, 60 s apart -> ~66.7 km/h average
        self.post_readings(trip, [reading(0, 50, 10.3300, 123.9050, start), reading(60, 70, 10.3400, 123.9050, start)])
        resp = self.client.post(reverse("trips:end", args=[trip.pk]))
        self.assertEqual(resp.status_code, 302)
        trip.refresh_from_db()
        self.assertEqual(trip.status, Trip.Status.COMPLETED)
        self.assertAlmostEqual(float(trip.distance_km), haversine_km(10.33, 123.905, 10.34, 123.905), places=2)
        self.assertAlmostEqual(float(trip.avg_speed_kmh), 66.7, delta=0.2)
        self.assertEqual(float(trip.max_speed_kmh), 70.0)
        self.assertIsNotNone(trip.ended_at)

    def test_cannot_end_trip_without_readings(self):
        trip = self.make_trip()
        resp = self.client.post(reverse("trips:end", args=[trip.pk]), follow=True)
        self.assertContains(resp, "No GPS readings were recorded yet")
        trip.refresh_from_db()
        self.assertTrue(trip.is_active)

    def test_end_requires_post_and_ownership(self):
        trip = self.make_trip(rider=self.other)
        self.assertEqual(self.client.post(reverse("trips:end", args=[trip.pk])).status_code, 404)
        own = self.make_trip()
        self.assertEqual(self.client.get(reverse("trips:end", args=[own.pk])).status_code, 405)

    def test_haversine(self):
        # 1 degree of latitude is ~111.19 km
        self.assertAlmostEqual(haversine_km(0, 0, 1, 0), 111.19, places=1)


class TripHistoryTests(TripTestCase):
    def setUp(self):
        super().setUp()
        self.mine = self.make_trip(status=Trip.Status.COMPLETED, distance_km=5, max_speed_kmh=70)
        self.mine.title = "My commute"
        self.mine.save()
        self.theirs = self.make_trip(rider=self.other, status=Trip.Status.COMPLETED)
        self.theirs.title = "Other rider trip"
        self.theirs.save()

    def test_rider_lists_only_own_trips(self):
        resp = self.client.get(reverse("trips:list"))
        self.assertContains(resp, "My commute")
        self.assertNotContains(resp, "Other rider trip")

    def test_search_and_status_filter(self):
        self.assertNotContains(self.client.get(reverse("trips:list"), {"q": "nothing-matches"}), "My commute")
        self.assertNotContains(self.client.get(reverse("trips:list"), {"status": "ACTIVE"}), "My commute")
        self.assertContains(self.client.get(reverse("trips:list"), {"q": "commute"}), "My commute")

    def test_rider_cannot_view_edit_or_delete_others_trip(self):
        for name in ("trips:detail", "trips:edit", "trips:delete"):
            self.assertEqual(self.client.get(reverse(name, args=[self.theirs.pk])).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("trips:delete", args=[self.theirs.pk])).status_code, 404)
        self.assertTrue(Trip.objects.filter(pk=self.theirs.pk).exists())

    def test_detail_shows_alerts_and_chart(self):
        start = timezone.now() - timedelta(minutes=1)
        trip = self.make_trip()
        self.post_readings(trip, [reading(0, 50, start=start), reading(5, 75, lat=10.331, start=start)])
        trip.finish()
        resp = self.client.get(reverse("trips:detail", args=[trip.pk]))
        self.assertContains(resp, "Speed alerts (1)")
        self.assertContains(resp, 'class="speed-line"')

    def test_edit_own_trip_with_validation(self):
        url = reverse("trips:edit", args=[self.mine.pk])
        self.assertContains(self.client.post(url, {"title": "x", "notes": ""}), "at least 3 characters")
        self.assertContains(self.client.post(url, {"title": "Fine", "notes": "n" * 501}), "at most 500 characters")
        resp = self.client.post(url, {"title": "Sunday ride", "notes": "Light traffic"})
        self.assertRedirects(resp, reverse("trips:detail", args=[self.mine.pk]))
        self.mine.refresh_from_db()
        self.assertEqual((self.mine.title, self.mine.notes), ("Sunday ride", "Light traffic"))

    def test_edit_cannot_change_stats(self):
        self.client.post(reverse("trips:edit", args=[self.mine.pk]), {"title": "Sunday ride", "max_speed_kmh": 1, "rider": self.other.pk})
        self.mine.refresh_from_db()
        self.assertEqual((float(self.mine.max_speed_kmh), self.mine.rider), (70.0, self.rider))

    def test_delete_own_trip_removes_readings(self):
        start = timezone.now() - timedelta(minutes=1)
        trip = self.make_trip()
        self.post_readings(trip, [reading(0, 70, start=start)])
        self.assertContains(self.client.get(reverse("trips:delete", args=[trip.pk])), "1 GPS reading")
        resp = self.client.post(reverse("trips:delete", args=[trip.pk]))
        self.assertRedirects(resp, reverse("trips:list"))
        self.assertFalse(Trip.objects.filter(pk=trip.pk).exists())
        self.assertFalse(SpeedAlert.objects.exists())

    def test_admin_sees_all_trips_and_can_filter_by_rider(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("trips:list"))
        self.assertContains(resp, "My commute")
        self.assertContains(resp, "Other rider trip")
        resp = self.client.get(reverse("trips:list"), {"rider": self.other.pk})
        self.assertNotContains(resp, "My commute")
        self.assertEqual(self.client.get(reverse("trips:detail", args=[self.mine.pk])).status_code, 200)

    def test_admin_can_delete_but_not_edit_riders_trip(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("trips:edit", args=[self.mine.pk])).status_code, 403)
        resp = self.client.post(reverse("trips:delete", args=[self.mine.pk]), follow=True)
        self.assertContains(resp, "recorded by rider")
        self.assertFalse(Trip.objects.filter(pk=self.mine.pk).exists())

    def test_history_requires_login(self):
        self.client.logout()
        resp = self.client.get(reverse("trips:list"))
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={reverse('trips:list')}")

    def test_dashboards_show_trip_data(self):
        resp = self.client.get(reverse("dashboards:rider_dashboard"))
        self.assertContains(resp, "My commute")
        self.assertContains(resp, "Trip History")
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("dashboards:admin_dashboard"))
        self.assertContains(resp, "Latest rider trips")
        self.assertContains(resp, "Other rider trip")


class HardeningTests(TripTestCase):
    """PD3: the core feature handles wrong input, wrong users and repeated actions safely."""

    # --- Valid input ---------------------------------------------------------

    def test_valid_trip_edit_is_saved_and_redirects(self):
        trip = self.make_trip(status=Trip.Status.COMPLETED)
        resp = self.client.post(reverse("trips:edit", args=[trip.pk]),
                                {"title": "  Sunday   coast ride ", "notes": "  Windy.  "}, follow=True)
        self.assertRedirects(resp, reverse("trips:detail", args=[trip.pk]))
        self.assertContains(resp, "Trip details updated.")
        trip.refresh_from_db()
        self.assertEqual((trip.title, trip.notes), ("Sunday coast ride", "Windy."))

    def test_gps_trip_allowed_on_localhost(self):
        resp = self.client.post(reverse("trips:start"), {"title": "Local test", "source": "GPS"}, HTTP_HOST="localhost:8000")
        self.assertRedirects(resp, reverse("trips:track", args=[Trip.objects.get().pk]))

    # --- Invalid input -------------------------------------------------------

    def test_whitespace_only_trip_name_rejected(self):
        resp = self.client.post(reverse("trips:start"), {"title": "  a   ", "source": "SIMULATED"})
        self.assertContains(resp, "at least 3 characters")
        self.assertContains(resp, "Please correct the errors below.")
        self.assertFalse(Trip.objects.exists())

    @override_settings(ALLOWED_HOSTS=["192.168.1.5"])
    def test_gps_trip_blocked_over_plain_http_on_local_network(self):
        resp = self.client.post(reverse("trips:start"), {"title": "Phone test", "source": "GPS"}, HTTP_HOST="192.168.1.5:8000")
        self.assertContains(resp, "Device GPS only works when Vigil is opened over HTTPS or on localhost")
        self.assertFalse(Trip.objects.exists())

    def test_readings_api_rejects_non_object_json_without_crashing(self):
        trip = self.make_trip()
        url = reverse("trips:readings", args=[trip.pk])
        for body in ["[1, 2]", '"text"', "42", "null", '{"readings": "x"}', '{"readings": []}', b"\xff\xfe"]:
            resp = self.client.post(url, body, content_type="application/json")
            self.assertEqual(resp.status_code, 400, body)
            self.assertIn("error", resp.json())
        self.assertEqual(trip.readings.count(), 0)

    def test_too_many_readings_in_one_request_rejected(self):
        trip = self.make_trip()
        start = timezone.now() - timedelta(minutes=3)
        resp = self.post_readings(trip, [reading(i, 30, start=start) for i in range(61)])
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(trip.readings.count(), 0)

    def test_negative_accuracy_rejected(self):
        trip = self.make_trip()
        resp = self.post_readings(trip, [{**reading(0, 30), "accuracy_m": -1}])
        self.assertEqual(resp.status_code, 400)

    # --- Business rules ------------------------------------------------------

    def test_resent_readings_are_not_saved_twice(self):
        trip = self.make_trip()
        start = timezone.now() - timedelta(seconds=30)
        batch = [reading(0, 70, start=start), reading(1, 40, start=start)]
        self.post_readings(trip, batch)
        resp = self.post_readings(trip, batch)  # the tracker retries after a network error
        self.assertEqual((resp.json()["saved"], resp.json()["duplicates"]), (0, 2))
        self.assertEqual((trip.readings.count(), trip.alerts.count()), (2, 1))

    def test_low_accuracy_reading_never_creates_alert(self):
        trip = self.make_trip()
        resp = self.post_readings(trip, [{**reading(0, 90), "accuracy_m": SpeedAlert.MAX_ACCURACY_M + 50}])
        self.assertEqual(resp.json()["saved"], 1)
        self.assertEqual(trip.alerts.count(), 0)

    def test_ending_a_trip_twice_is_harmless(self):
        trip = self.make_trip()
        self.post_readings(trip, [reading(0, 30, start=timezone.now() - timedelta(seconds=20))])
        self.client.post(reverse("trips:end", args=[trip.pk]))
        trip.refresh_from_db()
        first_end = trip.ended_at
        resp = self.client.post(reverse("trips:end", args=[trip.pk]), follow=True)
        self.assertRedirects(resp, reverse("trips:detail", args=[trip.pk]))
        self.assertContains(resp, "That trip has already ended.")
        trip.refresh_from_db()
        self.assertEqual(trip.ended_at, first_end)

    def test_database_rejects_impossible_trip_data(self):
        for bad in [{"status": Trip.Status.COMPLETED, "ended_at": None},
                    {"ended_at": timezone.now() - timedelta(days=1)},
                    {"distance_km": -5}]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                Trip.objects.create(rider=self.other, title="Bad", speed_limit=60,
                                    started_at=timezone.now() - timedelta(minutes=5), **bad)

    # --- Login required ------------------------------------------------------

    def test_every_trip_page_requires_login(self):
        trip = self.make_trip()
        self.client.logout()
        login = reverse("accounts:login")
        for name, args in [("list", []), ("start", []), ("detail", [trip.pk]), ("edit", [trip.pk]),
                           ("delete", [trip.pk]), ("track", [trip.pk])]:
            url = reverse(f"trips:{name}", args=args)
            self.assertRedirects(self.client.get(url), f"{login}?next={url}", msg_prefix=name)
        self.assertEqual(self.post_readings(trip, [reading(0, 30)]).status_code, 302)
        self.assertEqual(trip.readings.count(), 0)

    # --- Blocked access to another user's record ----------------------------

    def test_rider_cannot_touch_another_riders_trip_by_changing_the_id(self):
        theirs = self.make_trip(rider=self.other)
        for name in ["detail", "edit", "delete", "track"]:
            self.assertEqual(self.client.get(reverse(f"trips:{name}", args=[theirs.pk])).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("trips:edit", args=[theirs.pk]), {"title": "Hacked"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("trips:delete", args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("trips:end", args=[theirs.pk])).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual((theirs.title, theirs.status), ("Test ride", Trip.Status.ACTIVE))

    def test_admin_cannot_edit_riders_trip(self):
        trip = self.make_trip(status=Trip.Status.COMPLETED)
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("trips:edit", args=[trip.pk]), {"title": "Changed by admin"})
        self.assertEqual(resp.status_code, 403)
        self.assertTemplateUsed(resp, "403.html")
        trip.refresh_from_db()
        self.assertEqual(trip.title, "Test ride")

    # --- Error pages and safe HTTP methods ----------------------------------

    def test_unknown_trip_id_shows_custom_404(self):
        resp = self.client.get(reverse("trips:detail", args=[999999]))
        self.assertEqual(resp.status_code, 404)
        self.assertTemplateUsed(resp, "404.html")
        self.assertEqual(self.client.get("/trips/not-a-number/").status_code, 404)

    def test_custom_500_page(self):
        resp = server_error(RequestFactory().get("/"))
        self.assertEqual(resp.status_code, 500)
        self.assertIn("500 · Something went wrong", resp.content.decode())

    def test_delete_needs_confirmation_and_post(self):
        trip = self.make_trip(status=Trip.Status.COMPLETED)
        resp = self.client.get(reverse("trips:delete", args=[trip.pk]))
        self.assertTemplateUsed(resp, "trips/trip_confirm_delete.html")
        self.assertTrue(Trip.objects.filter(pk=trip.pk).exists())  # GET only asks
        self.assertEqual(self.client.put(reverse("trips:delete", args=[trip.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("trips:detail", args=[trip.pk])).status_code, 405)



class SeedDemoTests(TripTestCase):
    def test_seed_demo_adds_sample_trips_once(self):
        from django.core.management import call_command
        from io import StringIO

        self.rider.username = "rider_test"
        self.rider.save()
        call_command("seed_demo", stdout=StringIO())
        mine = Trip.objects.filter(rider=self.rider)
        self.assertEqual(mine.count(), 5)
        self.assertTrue(all(t.status == Trip.Status.COMPLETED and t.ended_at > t.started_at for t in mine))
        self.assertTrue(SpeedAlert.objects.filter(trip__rider=self.rider).exists())
        sample = User.objects.get(username="sample_rider")
        self.assertFalse(sample.has_usable_password())
        total = Trip.objects.count()
        call_command("seed_demo", stdout=StringIO())  # running again adds nothing
        self.assertEqual(Trip.objects.count(), total)
