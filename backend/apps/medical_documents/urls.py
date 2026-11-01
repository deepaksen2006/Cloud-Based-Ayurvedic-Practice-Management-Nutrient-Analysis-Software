from django.urls import path
from . import views

urlpatterns = [
    path('', views.DocumentListUploadView.as_view(), name='medical-document-list-upload'),
    path('uploads/<uuid:key>/', views.UploadResolutionView.as_view(), name='medical-document-upload-resolution'),
    path('<uuid:pk>/', views.DocumentDetailView.as_view(), name='medical-document-detail'),
    path('<uuid:pk>/content/', views.DocumentContentView.as_view(), name='medical-document-content'),
    path('<uuid:pk>/retry/', views.DocumentRetryView.as_view(), name='medical-document-retry'),
]
