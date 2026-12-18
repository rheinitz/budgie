from django.contrib.auth.decorators import login_not_required
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

from apps.api import views

app_name = "api"

urlpatterns = [
    path("", views.api_root, name="root"),
    path("types/", views.TypeListView.as_view(), name="type-list"),
    path("types/<int:pk>/", views.TypeDetailView.as_view(), name="type-detail"),
    path("tags/", views.TagListView.as_view(), name="tag-list"),
    path("tags/<int:pk>/", views.TagDetailView.as_view(), name="tag-detail"),
    path("transactions/", views.TransactionListCreateView.as_view(), name="transaction-list"),
    path(
        "transactions/<int:pk>/", views.TransactionDetailView.as_view(),
        name="transaction-detail",
    ),
    path("summary/<int:year>/<int:month>/", views.MonthSummaryView.as_view(), name="summary"),
    path("exports/", views.ExportListCreateView.as_view(), name="export-list"),
    path("exports/<uuid:pk>/", views.ExportDetailView.as_view(), name="export-detail"),
    path(
        "exports/<uuid:pk>/download/", views.ExportDownloadView.as_view(),
        name="export-download",
    ),
    path("auth/token/", views.AuthTokenView.as_view(), name="token"),
    path(
        "schema/",
        login_not_required(SpectacularAPIView.as_view(permission_classes=[AllowAny])),
        name="schema",
    ),
    path(
        "docs/",
        login_not_required(SpectacularSwaggerView.as_view(
            url_name="api:schema", permission_classes=[AllowAny]
        )),
        name="docs",
    ),
]
