from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.views import media_file

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboards:home", permanent=False)),
    path("accounts/", include("accounts.urls")),
    path("dashboard/", include("dashboards.urls")),
    path("trips/", include("trips.urls")),
    path("django-admin/", admin.site.urls),  # Django's built-in admin site
    # Uploaded profile photos, stored in the database (accounts/storage.py)
    path("media/<path:name>", media_file, name="media"),
]
