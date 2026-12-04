from django.urls import path

from pfm.goals.api import views as v

# Fixed paths come before /goals/<goalId> so they are never read as an id.
urlpatterns = [
    path("goals", v.GoalListView.as_view()),
    path("goals/overview", v.OverviewView.as_view()),
    path("goals/reorder", v.ReorderView.as_view()),
    path("goals/prompts", v.PromptsView.as_view()),
    path("goals/prompts/<uuid:prompt_id>/resolve", v.PromptResolveView.as_view()),
    path("goals/rate-assumptions", v.RateAssumptionsView.as_view()),
    path("goals/<uuid:goal_id>", v.GoalDetailView.as_view()),
    path("goals/<uuid:goal_id>/progress", v.ProgressView.as_view()),
    path("goals/<uuid:goal_id>/projection", v.ProjectionView.as_view()),
    path("goals/<uuid:goal_id>/contributions", v.ContributionsView.as_view()),
    path("goals/<uuid:goal_id>/sources", v.SourcesView.as_view()),
    path("goals/<uuid:goal_id>/sources/<uuid:source_id>/unlink", v.UnlinkView.as_view()),
    path("goals/<uuid:goal_id>/earmarks", v.EarmarksView.as_view()),
    path("goals/<uuid:goal_id>/earmarks/<uuid:earmark_id>/changes", v.EarmarkChangeView.as_view()),
    path(
        "financial-accounts/<uuid:account_id>/earmark-summary",
        v.AccountEarmarkSummaryView.as_view(),
    ),
    path("goals/<uuid:goal_id>/emergency-fund", v.EmergencyFundView.as_view()),
    path("goals/<uuid:goal_id>/emergency-fund/snapshots", v.SnapshotsView.as_view()),
    path("goals/<uuid:goal_id>/return-overrides", v.ReturnOverridesView.as_view()),
    path("goals/<uuid:goal_id>/spent", v.SpentView.as_view()),
    path("goals/<uuid:goal_id>/abandon", v.AbandonView.as_view()),
    path("goals/<uuid:goal_id>/outcome", v.OutcomeView.as_view()),
]
