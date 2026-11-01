from django.urls import path
from . import views

urlpatterns = [
    path("manifest/", views.ManifestView.as_view(), name="voice-manifest"),
    path("translations/hi/", views.HindiTranslationsView.as_view(), name="voice-hindi-translations"),
    path("contexts/", views.ContextView.as_view(), name="voice-context"),
    path("capabilities/", views.CapabilitiesView.as_view(), name="voice-capabilities"),
    path("transcribe/", views.TranscribeView.as_view(), name="voice-transcribe"),
    path("synthesize/", views.SynthesizeView.as_view(), name="voice-synthesize"),
    path("interpret-answer/", views.InterpretView.as_view(), name="voice-interpret"),
]
