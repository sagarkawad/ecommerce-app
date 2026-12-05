from django.urls import path

from . import views

urlpatterns = [
    path("", views.address_list),
    path("<int:pk>/", views.address_detail),
    path("<int:pk>/set-default/", views.set_default),
]
