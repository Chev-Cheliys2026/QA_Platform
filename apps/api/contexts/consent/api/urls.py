from django.urls import path

from contexts.consent.api.views import ConsentWithdrawView, LegalDocumentsView, MyConsentsView

urlpatterns = [
    path("legal/documents", LegalDocumentsView.as_view(), name="legal-documents"),
    path("me/consents", MyConsentsView.as_view(), name="my-consents"),
    path("me/consents/withdraw", ConsentWithdrawView.as_view(), name="consent-withdraw"),
]
