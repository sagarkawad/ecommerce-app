from django.urls import path

from . import views

urlpatterns = [
    path("", views.order_list),
    path("<uuid:pk>/", views.order_detail),
]
