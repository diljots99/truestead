from django.urls import path

from pfm.identity.api import people

urlpatterns = [
    path("people", people.PeopleView.as_view(), name="people"),
    path("people/<uuid:person_id>", people.PersonView.as_view(), name="person"),
]
