from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import SpeedReading, Trip


def clean_trip_title(value):
    """Shared rule for the trip name: 3-80 visible characters, surrounding spaces removed."""
    title = " ".join(value.split())  # also collapses runs of spaces/tabs/newlines
    if len(title) < 3:
        raise forms.ValidationError("Trip name must be at least 3 characters.")
    return title


class StartTripForm(forms.ModelForm):
    """Shown before a ride. The speed limit is copied from the rider's profile, not typed here."""

    class Meta:
        model = Trip
        fields = ["title", "source"]
        labels = {"title": "Trip name", "source": "Location source"}
        widgets = {"source": forms.RadioSelect}

    def __init__(self, *args, rider, gps_allowed=True, **kwargs):
        self.rider = rider
        self.gps_allowed = gps_allowed
        super().__init__(*args, **kwargs)
        self.fields["title"].initial = f"Ride on {timezone.localtime():%b %d, %Y}"

    def clean_title(self):
        return clean_trip_title(self.cleaned_data["title"])

    def clean(self):
        cleaned = super().clean()
        # Business rule: only one trip in progress per rider (also enforced by a DB constraint).
        if Trip.objects.filter(rider=self.rider, status=Trip.Status.ACTIVE).exists():
            raise forms.ValidationError("You already have a trip in progress. End it before starting a new one.")
        # Browsers only give GPS to pages opened over HTTPS or on localhost (PD2 issue ISS-01).
        if cleaned.get("source") == Trip.Source.GPS and not self.gps_allowed:
            self.add_error("source", "Device GPS only works when Vigil is opened over HTTPS or on localhost. "
                                     "Choose Demo, or open the site over HTTPS.")
        return cleaned

    def save(self, commit=True):
        trip = super().save(commit=False)
        trip.rider = self.rider
        trip.speed_limit = self.rider.speed_limit
        if commit:
            trip.save()
        return trip


class ReadingForm(forms.ModelForm):
    """
    Validates ONE GPS reading sent by the browser as JSON.
    Using a Django form means the same server-side validation rules apply
    as for normal HTML forms (ranges come from the model validators).
    """

    class Meta:
        model = SpeedReading
        fields = ["recorded_at", "latitude", "longitude", "speed_kmh", "accuracy_m"]

    def __init__(self, *args, trip, **kwargs):
        self.trip = trip
        super().__init__(*args, **kwargs)

    def clean_recorded_at(self):
        recorded_at = self.cleaned_data["recorded_at"]
        if recorded_at < self.trip.started_at - timedelta(seconds=5):
            raise forms.ValidationError("Reading is from before the trip started.")
        if recorded_at > timezone.now() + timedelta(minutes=1):
            raise forms.ValidationError("Reading time is in the future.")
        return recorded_at

    def clean_accuracy_m(self):
        accuracy = self.cleaned_data.get("accuracy_m")
        if accuracy is not None and accuracy < 0:
            raise forms.ValidationError("Accuracy cannot be negative.")
        return accuracy


class TripEditForm(forms.ModelForm):
    """Update: a rider can rename a trip and add notes. GPS data and stats can't be edited."""

    class Meta:
        model = Trip
        fields = ["title", "notes"]
        labels = {"title": "Trip name"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 4, "maxlength": 500})}

    def clean_notes(self):
        return self.cleaned_data["notes"].strip()

    def clean_title(self):
        return clean_trip_title(self.cleaned_data["title"])
