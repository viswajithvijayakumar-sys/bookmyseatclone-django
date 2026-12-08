
from django.urls import path
from . import views

urlpatterns = [
    # Movie pages
    path('', views.movie_list, name='movie_list'),
    path('<int:movie_id>/', views.movie_detail, name='movie_detail'),

    # Theater and show pages
    path(
        '<int:movie_id>/theaters/',
        views.theater_list,
        name='theater_list'
    ),

    # Seat selection
    path(
        'show/<int:show_id>/seats/',
        views.book_seats,
        name='book_seats'
    ),

    # Reviews
    path(
        '<int:movie_id>/review/',
        views.submit_review,
        name='submit_review'
    ),
    path(
        'review/<int:review_id>/report/',
        views.report_review,
        name='report_review'
    ),

    # YouTube trailer management
    path(
        'admin/trailer-search/',
        views.trailer_search,
        name='trailer_search'
    ),
    path(
        'admin/trailer-save/<int:movie_id>/',
        views.save_trailer,
        name='save_trailer'
    ),
    path('show/<int:show_id>/checkout/', views.checkout, name='checkout'),
    path('payment/<int:payment_id>/', views.payment_page, name='payment_page'),
    path('payment/<int:payment_id>/process/', views.process_simulated_payment, name='process_simulated_payment'),
    path('payment/<int:payment_id>/result/', views.payment_result, name='payment_result'),
    path('admin/dashboard/',views.admin_dashboard,name='admin_dashboard'),
    path('tickets/', views.ticket_history, name='ticket_history'),

    path(
        'ticket/<int:booking_id>/download/',
        views.download_ticket,
        name='download_ticket'
    ),

    path(
        'ticket/verify/<int:booking_id>/<str:token>/',
        views.verify_ticket,
        name='verify_ticket'
    ),

    path(
        'ticket/<int:booking_id>/retry-email/',
        views.retry_ticket_email,
        name='retry_ticket_email'
    ),
]
