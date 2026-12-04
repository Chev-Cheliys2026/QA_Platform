from django.urls import path

from contexts.jobs.api import employer_tasks
from contexts.jobs.api.access import JobAccessMemberView, JobAccessView
from contexts.jobs.api.applications import (
    ApplicationStatusView,
    ApplyView,
    CandidateApplicationsView,
    EmployerApplicationsView,
)
from contexts.jobs.api.candidates import JobCandidatesView, MatchingJobListView
from contexts.jobs.api.contacts import ApplicationContactView
from contexts.jobs.api.opportunities import OpportunitiesView
from contexts.jobs.api.views import (
    JobActionView,
    JobCreateView,
    JobHistoryView,
    JobOrganizationListView,
    OwnJobListView,
    OwnJobView,
    PublicJobListView,
    PublicJobView,
    StaffJobListView,
)

urlpatterns = [
    path(
        "me/employer-assignments/<uuid:assignment_id>",
        employer_tasks.AssignmentDetailView.as_view(),
    ),
    path("me/employer-tasks/manage", employer_tasks.ManageTasksView.as_view()),
    path(
        "me/employer-tasks/<uuid:task_id>/assignments", employer_tasks.TaskAssignmentsView.as_view()
    ),
    path("me/employer-assignments", employer_tasks.MyAssignmentsView.as_view()),
    path(
        "me/employer-assignments/<uuid:assignment_id>/submit",
        employer_tasks.SubmitTaskView.as_view(),
    ),
    path(
        "me/employer-assignments/<uuid:assignment_id>/review",
        employer_tasks.ReviewTaskView.as_view(),
    ),
    path(
        "me/employer-assignments/<uuid:assignment_id>/offers",
        employer_tasks.OfferSkillView.as_view(),
    ),
    path(
        "me/employer-assignments/<uuid:assignment_id>/offers/<uuid:offer_id>/decide",
        employer_tasks.DecideOfferView.as_view(),
    ),
    path(
        "me/employer-assignments/<uuid:assignment_id>/offers/<uuid:offer_id>/withdraw",
        employer_tasks.WithdrawOfferView.as_view(),
    ),
    path("me/candidate-matching/jobs", MatchingJobListView.as_view(), name="matching-jobs"),
    path("me/jobs/<uuid:job_id>/candidates", JobCandidatesView.as_view(), name="job-candidates"),
    path("me/jobs/<uuid:job_id>/access", JobAccessView.as_view(), name="job-access"),
    path(
        "me/jobs/<uuid:job_id>/access/<uuid:user_id>",
        JobAccessMemberView.as_view(),
        name="job-access-member",
    ),
    path("me/opportunities", OpportunitiesView.as_view(), name="opportunities"),
    path(
        "applications/<uuid:application_id>/contact",
        ApplicationContactView.as_view(),
        name="application-contact",
    ),
    path("jobs/<uuid:job_id>/apply", ApplyView.as_view(), name="job-apply"),
    path("me/applications", CandidateApplicationsView.as_view(), name="candidate-applications"),
    path(
        "me/company-applications", EmployerApplicationsView.as_view(), name="company-applications"
    ),
    path(
        "applications/<uuid:application_id>/status",
        ApplicationStatusView.as_view(),
        name="application-status",
    ),
    path("me/job-organizations", JobOrganizationListView.as_view(), name="job-organizations"),
    path("me/jobs", OwnJobListView.as_view(), name="own-jobs"),
    path("orgs/<uuid:organization_id>/jobs", JobCreateView.as_view(), name="job-create"),
    path("me/jobs/<uuid:job_id>", OwnJobView.as_view(), name="job-edit"),
    path("jobs/<uuid:job_id>/actions", JobActionView.as_view(), name="job-action"),
    path("jobs/<uuid:job_id>/history", JobHistoryView.as_view(), name="job-history"),
    path("admin/jobs", StaffJobListView.as_view(), name="admin-jobs"),
    path("jobs", PublicJobListView.as_view(), name="public-jobs"),
    path("jobs/<uuid:job_id>", PublicJobView.as_view(), name="public-job"),
]
