from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import path
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from game import api


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT PostGIS_Version()")
    return JsonResponse({"status": "ok"})


turn = "api/v1/games/<uuid:game_id>/<int:number>/"
urlpatterns = [
    path("", TemplateView.as_view(template_name="index.html")),
    path("health/", health),
    path("admin/", admin.site.urls),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("api/v1/cities/", api.Cities.as_view()),
    path("api/v1/games/", api.Games.as_view()),
    path(turn + "hint/", api.Hint.as_view()),
    path(turn + "guess/", api.Submit.as_view()),
    path(turn + "next/", api.Next.as_view()),
    path(turn + "title/", api.CreditTitle.as_view()),
    path(turn + "image/", api.ImageView.as_view()),
]
