from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),  # This will make myapp/ show the home view
]