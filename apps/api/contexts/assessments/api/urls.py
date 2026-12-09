from django.urls import path

from contexts.assessments.api import views

urlpatterns = [
    path("me/submissions", views.MyReportsView.as_view()),
    path("lab-sessions/<uuid:session_id>/submissions", views.SessionReportsView.as_view()),
    path("submissions/<uuid:report_id>", views.SubmissionView.as_view()),
    path("submissions/<uuid:report_id>/versions", views.ReportVersionsView.as_view()),
    path("submissions/<uuid:report_id>/versions/<int:number>", views.ReportVersionView.as_view()),
    path("submissions/<uuid:report_id>/submit", views.SubmitView.as_view()),
    path("submissions/<uuid:report_id>/appeal", views.AppealView.as_view()),
    path("review/queue", views.QueueView.as_view()),
    path("review/<uuid:assignment_id>/scores", views.ScoreView.as_view()),
    path("review/<uuid:assignment_id>/finalize", views.FinalizeView.as_view()),
    path("admin/review/queue", views.AdminQueueView.as_view()),
    path("admin/submissions/<uuid:report_id>/assign", views.AssignView.as_view()),
]
