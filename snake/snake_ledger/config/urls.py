from django.contrib import admin
from django.urls import path
from ledger import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.index_view, name="index"),
    path("api/state/", views.api_state, name="api_state"),
    path("api/settings/", views.api_save_settings, name="api_save_settings"),
    path("api/debts/", views.api_create_debt, name="api_create_debt"),
    path("api/debts/<int:debt_id>/add-more/", views.api_add_more_debt, name="api_add_more_debt"),
    path("api/debts/<int:debt_id>/update/", views.api_update_debt, name="api_update_debt"),
    path("api/debts/<int:debt_id>/pay/", views.api_add_payment, name="api_add_payment"),
    path("api/debts/<int:debt_id>/delete/", views.api_delete_debt, name="api_delete_debt"),
    path("api/payments/<int:payment_id>/delete/", views.api_delete_payment, name="api_delete_payment"),
    path("api/clear-records/", views.api_clear_records, name="api_clear_records"),
]