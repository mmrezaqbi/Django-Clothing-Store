from django.urls import path
from .views import about_page, article_detail, article_list, homePage, search_results, search_suggest, site_page, support_page, return_policy_page, terms_page, privacy_page, faq_page, contact_page

urlpatterns = [
    path('' , homePage , name="home"),
    path('about/', about_page, name="about"),
    path('support/', support_page, name="support"),
    path('return-policy/', return_policy_page, name="return_policy"),
    path('terms/', terms_page, name="terms"),
    path('privacy/', privacy_page, name="privacy"),
    path('faq/', faq_page, name="faq"),
    path('contact/', contact_page, name="contact"),
    path('search/', search_results, name="search"),
    path('search/suggest/', search_suggest, name="search_suggest"),
    # str (not slug): article / page slugs may be Persian / Arabic (allow_unicode)
    path('articles/', article_list, name="article_list"),
    path('article/<str:slug>/', article_detail, name="article_detail"),
    path('p/<str:slug>/', site_page, name="site_page"),
]
