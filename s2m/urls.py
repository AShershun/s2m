from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import path, include
from app import views

urlpatterns = (
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
    path('', views.MainPage.as_view()),
    path('scientists/', views.ScientistsPage.as_view(), name="scientists"),
    path('scientists/search', views.Search.as_view(), name="search"),
    path('profile/<str:profile_id>', views.ProfilePage.as_view(), name="profile"),
    path('information/', views.information, name="information"),
    path('report/', login_required(views.report), name="report"),
    path('report/export_xlsx/', login_required(views.export_xlsx), name="export_xlsx"),
    path('report/export5_xlsx/', login_required(views.export5_xlsx), name="export5_xlsx"),
    path('report/naukometria_xlsx/', login_required(views.naukometria_xlsx), name="naukometria_xlsx"),
    path('scientists/update/', views.update_dashboard, name="update_dashboard"),
    path('scientists/update/start', views.update_start, name="update_start"),
    path('scientists/update/stop/<int:job_id>', views.update_stop, name="update_stop"),
    path('scientists/update/status', views.update_status, name="update_status"),
    path('scientists/update/probe', views.update_probe, name="update_probe"),
    path('scientists/issue/<int:issue_id>', views.issue_resolve, name="issue_resolve"),
    path('scientists/issue/add', views.issue_add, name="issue_add"),
    path('scientists/issue/recheck', views.issue_recheck, name="issue_recheck"),
    # стара адреса: веде на сторінку запусків, щоб збережені посилання не ламались
    path('scientists/update_scientists_records', views.update_scientists_records, name="update_scientists_records"),
)