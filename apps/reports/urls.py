from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("exports/", views.ExportListView.as_view(), name="export_list"),
    path("exports/new/", views.ExportCreateView.as_view(), name="export_create"),
    path("exports/<uuid:pk>/", views.ExportDetailView.as_view(), name="export_detail"),
    path("exports/<uuid:pk>/status/", views.export_status, name="export_status"),
    path(
        "exports/<uuid:pk>/download/",
        views.ExportDownloadView.as_view(),
        name="export_download",
    ),
]
