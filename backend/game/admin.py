from django.contrib import admin, messages
from django.contrib.gis.admin import GISModelAdmin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse, Http404
from django.urls import path, reverse
from django.utils.html import format_html

from .api import photo_path
from .models import City, ImportRun, Photo


@admin.register(City)
class CityAdmin(GISModelAdmin):
    list_display = ("name", "country", "geoname", "radius", "enabled", "scheduled")
    list_editable = ("scheduled",)
    search_fields = ("name",)
    list_filter = ("country", "enabled", "scheduled")


@admin.register(Photo)
class PhotoAdmin(GISModelAdmin):
    list_display = ("title", "city", "author", "provider", "status", "available")
    list_filter = ("status", "available", "provider", "panorama", "city")
    search_fields = ("title", "external_id", "author")
    readonly_fields = (
        "preview",
        "panorama",
        "digest",
        "provider",
        "external_id",
        "remote_url",
        "source",
        "license_name",
        "license_url",
        "author",
        "title",
    )
    actions = ("approve", "reject", "remove")

    def get_urls(self):
        return [
            path("<int:pk>/preview/", self.admin_site.admin_view(self.image), name="preview")
        ] + super().get_urls()

    def image(self, request, pk):
        obj = self.get_object(request, pk)
        if not obj or not self.has_view_permission(request, obj) or not photo_path(obj).exists():
            raise Http404
        return FileResponse(photo_path(obj).open("rb"), content_type="image/jpeg")

    def preview(self, obj):
        return format_html(
            '<img width="520" src="{}" alt="Photo for moderation">',
            reverse("admin:preview", args=[obj.pk]),
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Approve reviewed photographs", permissions=["change"])
    def approve(self, request, queryset):
        for photo in queryset:
            with transaction.atomic():
                City.objects.select_for_update().get(pk=photo.city_id)
                photo.status = Photo.Status.APPROVED
                try:
                    photo.full_clean()
                    photo.save(update_fields=["status"])
                except ValidationError as exc:
                    self.message_user(request, str(exc), messages.ERROR)

    @admin.action(description="Reject photographs", permissions=["change"])
    def reject(self, request, queryset):
        queryset.update(status=Photo.Status.REJECTED)

    @admin.action(description="Remove from play (retain moderation record)", permissions=["change"])
    def remove(self, request, queryset):
        queryset.update(status=Photo.Status.REMOVED)


@admin.register(ImportRun)
class ImportAdmin(admin.ModelAdmin):
    list_display = ("city", "started", "finished", "added")
    list_filter = ("city",)
    readonly_fields = ("city", "started", "finished", "added", "notes")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
