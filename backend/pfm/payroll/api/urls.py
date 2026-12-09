from django.urls import URLPattern, path

from pfm.payroll.api import views as v

urlpatterns: list[URLPattern] = [
    path("payroll/payslips", v.PayslipsView.as_view()),
    path("payroll/payslips/rematch", v.RematchView.as_view()),
    path("payroll/payslips/<uuid:payslip_id>", v.PayslipDetailView.as_view()),
]
