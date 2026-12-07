from django.urls import path

from pfm.tax.api import views as v

urlpatterns = [
    path("tax/years", v.YearsView.as_view()),
    path("tax/people/<uuid:person_id>/profile", v.ProfileView.as_view()),
    path("tax/people/<uuid:person_id>/owner-entries", v.OwnerEntriesView.as_view()),
    path("tax/people/<uuid:person_id>/estimate", v.EstimateView.as_view()),
    path(
        "tax/people/<uuid:person_id>/estimate/lines/<str:line_id>/sources", v.SourcesView.as_view()
    ),
    path("tax/people/<uuid:person_id>/snapshots", v.SnapshotsView.as_view()),
    path("tax/snapshots/<uuid:snapshot_id>", v.SnapshotView.as_view()),
    path("tax/snapshots/<uuid:snapshot_id>/refresh-preview", v.RefreshPreviewView.as_view()),
    path("tax/snapshots/<uuid:snapshot_id>/refresh", v.RefreshView.as_view()),
    path("tax/people/<uuid:person_id>/deductions", v.DeductionsView.as_view()),
    path("tax/people/<uuid:person_id>/deductions/classify", v.ClassifyView.as_view()),
    path("tax/people/<uuid:person_id>/paid", v.PaidView.as_view()),
    path("tax/people/<uuid:person_id>/payments", v.PaymentsView.as_view()),
    path("tax/people/<uuid:person_id>/advance-tax", v.AdvanceTaxView.as_view()),
    path("tax/people/<uuid:person_id>/ais-imports", v.AisImportsView.as_view()),
    path("tax/ais-imports/<uuid:import_id>/reconciliation", v.ReconciliationView.as_view()),
    path("tax/ais-items/<uuid:item_id>/note", v.AisNoteView.as_view()),
    path("tax/people/<uuid:person_id>/what-ifs", v.WhatIfView.as_view()),
    path("tax/people/<uuid:person_id>/packs", v.PacksView.as_view()),
    path("tax/packs/<uuid:pack_id>", v.PackView.as_view()),
    path("tax/rule-sets", v.RuleSetsView.as_view()),
    path("tax/rule-sets/<uuid:rule_set_id>", v.RuleSetView.as_view()),
    path("tax/rule-sets/<uuid:rule_set_id>/diff", v.RuleSetDiffView.as_view()),
    path("tax/rule-set-drafts", v.DraftsView.as_view()),
    path("tax/rule-set-drafts/<uuid:draft_id>/check", v.DraftCheckView.as_view()),
    path("tax/rule-set-drafts/<uuid:draft_id>/approve", v.DraftApproveView.as_view()),
    path("tax/rule-sets/<uuid:rule_set_id>/revoke-approval", v.RevokeView.as_view()),
    path("tax/rule-sets/<uuid:rule_set_id>/ca-verifications", v.CaVerificationView.as_view()),
    path("tax/people/<uuid:person_id>/planning-facts", v.PlanningFactsView.as_view()),
]
