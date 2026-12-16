from django.urls import path

from pfm.categorisation.api import views as v

urlpatterns = [
    path("categorisation/rules", v.RuleListView.as_view()),
    path("categorisation/rules/order", v.RuleOrderView.as_view()),
    path("categorisation/rules/test", v.RuleTestView.as_view()),
    path("categorisation/rules/<uuid:rule_id>", v.RuleDetailView.as_view()),
    path("categorisation/rules/<uuid:rule_id>/apply-preview", v.ApplyPreviewView.as_view()),
    path("categorisation/rules/<uuid:rule_id>/apply", v.ApplyView.as_view()),
    path("categorisation/starter-rules", v.StarterRuleListView.as_view()),
    path("categorisation/starter-rules/<str:rule_key>", v.StarterRuleDetailView.as_view()),
    path("categorisation/settings", v.SettingsView.as_view()),
    path("categorisation/ai-provider", v.AiProviderView.as_view()),
    path("categorisation/rule-proposals", v.ProposalListView.as_view()),
    path("categorisation/rule-proposals/<uuid:proposal_id>/accept", v.ProposalAcceptView.as_view()),
    path(
        "categorisation/rule-proposals/<uuid:proposal_id>/dismiss", v.ProposalDismissView.as_view()
    ),
    path("entries/<uuid:entry_id>/categorisation", v.EntryCategorisationView.as_view()),
    path("triage/summary", v.TriageSummaryView.as_view()),
    path("triage/items", v.TriageItemsView.as_view()),
    path("triage/decisions", v.TriageDecisionsView.as_view()),
    path("triage/bulk-preview", v.BulkPreviewView.as_view()),
    path("triage/bulk-apply", v.BulkApplyView.as_view()),
    path("payees", v.PayeeListView.as_view()),
    path("payees/merges/<uuid:merge_id>/undo", v.PayeeUnmergeView.as_view()),
    path("payees/<uuid:payee_id>", v.PayeeDetailView.as_view()),
    path("payees/<uuid:payee_id>/merge", v.PayeeMergeView.as_view()),
    path("payees/seed", v.PayeeSeedView.as_view()),
    path("payees/<uuid:payee_id>/entries", v.PayeeEntriesView.as_view()),
    path("payees/<uuid:payee_id>/balance", v.PayeeBalanceView.as_view()),
    path("payees/<uuid:payee_id>/upi-ids", v.PayeeUpiIdsView.as_view()),
    path("upi-ids/<uuid:upi_id>", v.UpiIdDetailView.as_view()),
    path("upi-ids/<uuid:upi_id>/rescan", v.UpiIdRescanView.as_view()),
    path("entries/<uuid:entry_id>/payee", v.EntryPayeeView.as_view()),
    path("entries/<uuid:entry_id>/associations", v.EntryAssociationsView.as_view()),
    path("associations/<uuid:association_id>", v.AssociationDetailView.as_view()),
]
