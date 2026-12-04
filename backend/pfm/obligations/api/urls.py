from __future__ import annotations

from django.urls import path

from pfm.obligations.api import views as v

urlpatterns = [
    path("upcoming", v.UpcomingView.as_view()),
    path("upcoming/calendar", v.CalendarView.as_view()),
    path("obligations", v.ObligationsView.as_view()),
    path("obligations/<uuid:obligation_id>", v.ObligationView.as_view()),
    path("obligations/<uuid:obligation_id>/end", v.ObligationEndView.as_view()),
    path("obligations/<uuid:obligation_id>/occurrences", v.ObligationOccurrencesView.as_view()),
    path("obligations/<uuid:obligation_id>/duplicates", v.ObligationDuplicatesView.as_view()),
    path("duplicate-candidates/<uuid:candidate_id>/merge", v.DuplicateMergeView.as_view()),
    path("duplicate-candidates/<uuid:candidate_id>/dismiss", v.DuplicateDismissView.as_view()),
    path("occurrences/<uuid:occurrence_id>", v.OccurrenceView.as_view()),
    path("occurrences/<uuid:occurrence_id>/bill", v.OccurrenceBillView.as_view()),
    path("occurrences/<uuid:occurrence_id>/skip", v.OccurrenceSkipView.as_view()),
    path("occurrences/<uuid:occurrence_id>/waive", v.OccurrenceWaiveView.as_view()),
    path("occurrences/<uuid:occurrence_id>/restore", v.OccurrenceRestoreView.as_view()),
    path("occurrences/<uuid:occurrence_id>/matches", v.OccurrenceMatchesView.as_view()),
    path("matches/<uuid:match_id>", v.MatchView.as_view()),
    path("match-proposals", v.MatchProposalsView.as_view()),
    path("match-proposals/<uuid:proposal_id>/accept", v.ProposalAcceptView.as_view()),
    path("match-proposals/<uuid:proposal_id>/reject", v.ProposalRejectView.as_view()),
    path("payment-credits", v.CreditsView.as_view()),
    path("payment-credits/<uuid:credit_id>/assign", v.CreditAssignView.as_view()),
    path("obligations/<uuid:obligation_id>/advance-coverage", v.CoverageCreateView.as_view()),
    path("advance-coverage/<uuid:coverage_id>", v.CoverageView.as_view()),
    path("obligations/<uuid:obligation_id>/mandates", v.MandatesView.as_view()),
    path("mandates/<uuid:mandate_id>", v.MandateView.as_view()),
    path("autopay-checks", v.AutopayChecksView.as_view()),
    path("subscriptions", v.SubscriptionsView.as_view()),
    path("subscriptions/<uuid:subscription_id>", v.SubscriptionView.as_view()),
    path("subscription-alerts/<uuid:alert_id>/answer", v.SubscriptionAlertAnswerView.as_view()),
    path("settings/obligations", v.SettingsView.as_view()),
    path("reminder-rules", v.ReminderRulesView.as_view()),
    path("connector/pending-changes", v.PendingChangesView.as_view()),
    path("connector/pending-changes/<uuid:change_id>/confirm", v.PendingConfirmView.as_view()),
    path("connector/pending-changes/<uuid:change_id>/reject", v.PendingRejectView.as_view()),
]
