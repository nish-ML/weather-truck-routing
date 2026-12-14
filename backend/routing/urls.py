from django.urls import path
from .views import plan_routes

urlpatterns = [
    path("routes/plan/", plan_routes, name="plan_routes"),
]