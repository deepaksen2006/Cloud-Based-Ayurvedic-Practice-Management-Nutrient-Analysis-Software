from django.urls import path

from apps.authentication.views import PatientLoginView, PatientRegisterView
from .views import SessionRefreshView,SessionLogoutView,SessionLogoutAllView,SessionListView,SessionRevokeView,PasswordChangeView


urlpatterns = [
    path("register/", PatientRegisterView.as_view(), name="patient-register"),
    path("login/", PatientLoginView.as_view(), name="patient-login"),
    path("token/refresh/", SessionRefreshView.as_view(), name="patient-token-refresh"),
    path('logout/',SessionLogoutView.as_view()),
    path('logout-all/',SessionLogoutAllView.as_view()),
    path('sessions/',SessionListView.as_view()),
    path('sessions/<uuid:pk>/revoke/',SessionRevokeView.as_view()),
    path('password/change/',PasswordChangeView.as_view()),
]
