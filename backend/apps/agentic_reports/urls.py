from django.urls import path

from apps.agentic_reports import views
from apps.doctors.reports import DoctorReportsView, DoctorReportHistoryView


urlpatterns = [
    path("plans/<int:pk>/draft-pdf/", views.AgenticPlanDraftPdfView.as_view(), name="agentic-plan-draft-pdf"),
    path("generations/<uuid:generation_id>/", views.GenerationStatusView.as_view(), name="agentic-generation-status"),
    path("assessments/", views.AssessmentResultListCreateView.as_view(), name="agentic-assessment-list-create"),
    path("assessments/latest/", views.LatestAssessmentResultView.as_view(), name="agentic-assessment-latest"),
    path("doctor/assignments/", views.DoctorAssignmentListCreateView.as_view(), name="agentic-doctor-assignments"),
    path("plans/", views.AgenticPlanListCreateView.as_view(), name="agentic-plan-list-create"),
    path("plans/<int:pk>/", views.AgenticPlanDetailView.as_view(), name="agentic-plan-detail"),
    path("plans/<int:pk>/status/", views.AgenticPlanStatusView.as_view(), name="agentic-plan-status"),
    path("plans/<int:pk>/report/", views.AgenticPlanReportView.as_view(), name="agentic-plan-report"),
    path("doctor/review-queue/", views.DoctorReviewQueueView.as_view(), name="agentic-doctor-review-queue"),
    path('doctor/reports/', DoctorReportsView.as_view(), name='doctor-workspace-reports'),
    path('doctor/plans/<int:pk>/history/', DoctorReportHistoryView.as_view(), name='doctor-report-history'),
    path("doctor/plans/<int:pk>/", views.DoctorPlanDetailView.as_view(), name="agentic-doctor-plan-detail"),
    path("doctor/plans/<int:pk>/approve/", views.DoctorApprovePlanView.as_view(), name="agentic-doctor-approve"),
    path("doctor/plans/<int:pk>/request-changes/", views.DoctorRequestChangesView.as_view(), name="agentic-doctor-request-changes"),
    path("doctor/plans/<int:pk>/reject/", views.DoctorRejectPlanView.as_view(), name="agentic-doctor-reject"),
]
